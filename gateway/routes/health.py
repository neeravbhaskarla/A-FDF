"""Health + readiness routes."""

from __future__ import annotations

import os
import shutil
from typing import Literal

from fastapi import APIRouter

from gateway.models import HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Liveness probe")
def health() -> HealthResponse:
    return HealthResponse()


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Readiness — checks Anthropic key + validation toolchain",
)
def ready() -> ReadinessResponse:
    checks = {
        "anthropic_api_key": bool(os.environ.get("ANTHROPIC_API_KEY")),
        "ruff_installed": shutil.which("ruff") is not None,
        "mypy_installed": shutil.which("mypy") is not None,
        "pytest_installed": shutil.which("pytest") is not None or shutil.which("py.test") is not None,
        "git_installed": shutil.which("git") is not None,
    }
    details = {
        k: ("present" if v else "missing")
        for k, v in checks.items()
    }
    status: Literal["ready", "degraded"] = "ready" if all(checks.values()) else "degraded"
    return ReadinessResponse(status=status, checks=checks, details=details)
