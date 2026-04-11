"""Shared helpers for blueprint graph nodes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agent_hub.base_agent import BaseAgent
from agent_hub.state import AgentState
from event_stream.actions import (
    Action,
    AgentDelegateAction,
    CreatePRAction,
    HumanInterventionAction,
    LocalDeliveryAction,
    TaskCompletedAction,
)
from event_stream.observations import DelegationObservation, ErrorObservation, Observation
from runtime.devbox import Devbox
from validation.tier1_static import Tier1StaticGate
from validation.tier2_tests import Tier2TestsGate


@dataclass
class BlueprintContext:
    """Everything a blueprint node needs at runtime."""

    state: AgentState
    devbox: Devbox
    agents: dict[str, BaseAgent]
    tier1: Tier1StaticGate = field(default_factory=Tier1StaticGate)
    tier2: Tier2TestsGate = field(default_factory=Tier2TestsGate)
    scratch: dict[str, Any] = field(default_factory=dict)


_LOOP_WINDOW = 3  # identical consecutive non-terminal actions ⇒ stuck


def run_agent_turn(ctx: BlueprintContext, agent_name: str, *, max_iters: int = 8) -> Action:
    """Drive an agent's step loop until it emits a terminal Action.

    Terminal actions are: CreatePRAction, HumanInterventionAction,
    TaskCompletedAction, or AgentDelegateAction (the orchestrator handles
    delegation outside this loop). Returns the last Action the agent emitted.

    Loop detection: if the agent emits the same action ``_LOOP_WINDOW`` times
    in a row we treat it as stuck and return a HumanInterventionAction rather
    than burning the rest of ``max_iters`` on noise.

    CreatePRAction is still executed by the devbox before returning so that a
    CreatePRObservation lands in the stream — the task runner's finalize step
    reads that observation to surface the PR URL.
    """
    agent = ctx.agents[agent_name]
    state = ctx.state
    state.current_node = agent_name
    last: Action | None = None
    recent_fingerprints: list[str] = []
    for _ in range(max_iters):
        action = agent.step(state)
        state.events.append(action)

        if isinstance(
            action,
            (
                CreatePRAction,
                LocalDeliveryAction,
                HumanInterventionAction,
                TaskCompletedAction,
                AgentDelegateAction,
            ),
        ):
            last = action
            if isinstance(action, AgentDelegateAction):
                obs = _handle_delegation(ctx, action)
                state.events.append(obs)
                recent_fingerprints.clear()
                continue
            if isinstance(action, (CreatePRAction, LocalDeliveryAction)):
                # Terminal delivery action — execute so the observation lands
                # in the stream for the task runner's finalize step.
                delivery_obs = ctx.devbox.execute(action)
                state.events.append(delivery_obs)
            return action

        observation: Observation = ctx.devbox.execute(action)
        state.events.append(observation)
        last = action

        # Permission gate refusals become tier-3 escalations immediately —
        # looping on the same action until the loop detector trips wastes
        # turns and obscures the real reason in the audit trail.
        if isinstance(observation, ErrorObservation) and observation.error_type in {
            "PermissionRequired",
            "PermissionDenied",
        }:
            stuck = HumanInterventionAction(
                reason=observation.message,
                source=agent_name,
                context={"fingerprint": observation.message.split("[")[-1].rstrip("]")},
            )
            state.events.append(stuck)
            return stuck

        fp = _action_fingerprint(action)
        recent_fingerprints.append(fp)
        if len(recent_fingerprints) >= _LOOP_WINDOW and len(set(recent_fingerprints[-_LOOP_WINDOW:])) == 1:
            stuck = HumanInterventionAction(
                reason=(
                    f"agent {agent_name!r} repeated the same action "
                    f"{_LOOP_WINDOW} times in a row: {fp}"
                ),
                source=agent_name,
            )
            state.events.append(stuck)
            return stuck
    if last is None:
        raise RuntimeError(f"Agent {agent_name!r} produced no action")
    return last


def _action_fingerprint(action: Action) -> str:
    """Small stable key for loop detection. Keeps the signal coarse on purpose."""
    from event_stream.actions import BashAction, ReadFileAction, WriteFileAction

    if isinstance(action, BashAction):
        return f"bash:{action.command.strip()}"
    if isinstance(action, WriteFileAction):
        return f"write:{action.path}:{hash(action.content)}"
    if isinstance(action, ReadFileAction):
        return f"read:{action.path}"
    return action.type_name


def _handle_delegation(ctx: BlueprintContext, action: AgentDelegateAction) -> DelegationObservation:
    target_name = action.target
    if target_name not in ctx.agents:
        return DelegationObservation(
            target=target_name,
            result={"error": f"Unknown delegate target {target_name!r}"},
        )
    # Drive the delegated agent to its own terminal action (bounded) so the
    # subtask actually gets done. Previously we ran exactly one step(), which
    # meant the sub-agent usually just peeked at the filesystem and returned.
    prior_node = ctx.state.current_node
    try:
        sub_action = run_agent_turn(ctx, target_name, max_iters=8)
    finally:
        ctx.state.current_node = prior_node
    return DelegationObservation(
        target=target_name,
        result={"last_action": sub_action.type_name},
        events_count=len(ctx.state.events),
    )


def verify_files_exist(ctx: BlueprintContext) -> bool:
    """Deterministic gate: every path referenced by recent write_file actions exists."""
    from event_stream.actions import WriteFileAction

    seen_paths: set[str] = set()
    for evt in ctx.state.events.events():
        if isinstance(evt, WriteFileAction):
            seen_paths.add(evt.path)
    workspace = ctx.devbox.workspace_path
    if not seen_paths:
        return True
    from pathlib import Path

    for rel in seen_paths:
        p = Path(workspace) / rel
        if not p.exists():
            return False
    return True
