// Hand-written mirror of gateway/models.py. Replaced by `npm run gen:types`
// once the portal is running against a live gateway; committed so the build
// works without one.

export type BlueprintName =
  | "bug_fix"
  | "feature_delivery"
  | "dependency_upgrade"
  | "refactor";

export type TaskStatus =
  | "pending"
  | "running"
  | "awaiting_review"
  | "completed"
  | "escalated"
  | "failed"
  | "cancelled";

export const TERMINAL_STATUSES: TaskStatus[] = [
  "completed",
  "escalated",
  "failed",
  "cancelled",
];

export type DeliveryMode = "pr" | "local_folder";

export interface DeliveryConfig {
  mode: DeliveryMode;
  destination?: string | null;
  overwrite?: boolean;
}

export interface TaskCreateRequest {
  description: string;
  repo_path: string;
  branch: string;
  blueprint: BlueprintName;
  metadata: Record<string, unknown>;
  delivery?: DeliveryConfig;
}

export interface TaskCreateResponse {
  task_id: string;
  status: "pending";
  blueprint: BlueprintName;
  created_at: string;
  events_url: string;
}

export interface TaskStatusResponse {
  task_id: string;
  status: TaskStatus;
  blueprint: BlueprintName;
  current_node: string | null;
  events_count: number;
  started_at: string | null;
  completed_at: string | null;
  pr_url: string | null;
  delivery_mode: DeliveryMode;
  local_delivery_path: string | null;
  escalation_reason: string | null;
  token_usage: Record<string, number>;
}

export interface TaskListEntry {
  task_id: string;
  status: TaskStatus;
  blueprint: BlueprintName;
  created_at: string;
}

export interface TaskListResponse {
  tasks: TaskListEntry[];
}

export type EventKind = "action" | "observation";

export interface EventEnvelope {
  seq: number;
  kind: EventKind;
  type_name: string;
  timestamp: string;
  payload: Record<string, unknown>;
}

export interface EventsResponse {
  task_id: string;
  events: EventEnvelope[];
  next_seq: number;
}

export interface BlueprintInfo {
  name: string;
  description: string;
  nodes: string[];
}

export interface BlueprintsResponse {
  blueprints: BlueprintInfo[];
}

export interface AgentInfo {
  name: string;
  description: string;
  model: string;
}

export interface AgentsResponse {
  agents: AgentInfo[];
}

export interface ResumeRequest {
  note?: string;
}

export interface PRInfoResponse {
  task_id: string;
  pr_url: string | null;
  branch: string | null;
  draft: boolean;
}
