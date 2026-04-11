import { apiFetch } from "./client";
import type {
  PRInfoResponse,
  ResumeRequest,
  TaskCreateRequest,
  TaskCreateResponse,
  TaskListResponse,
  TaskStatus,
  TaskStatusResponse,
} from "./types";

export function listTasks(statusFilter?: TaskStatus): Promise<TaskListResponse> {
  return apiFetch<TaskListResponse>("/tasks", {
    query: { status_filter: statusFilter },
  });
}

export function getTask(taskId: string): Promise<TaskStatusResponse> {
  return apiFetch<TaskStatusResponse>(`/tasks/${taskId}`);
}

export function createTask(body: TaskCreateRequest): Promise<TaskCreateResponse> {
  return apiFetch<TaskCreateResponse>("/tasks", { method: "POST", body });
}

export function cancelTask(taskId: string): Promise<{ task_id: string; status: string }> {
  return apiFetch(`/tasks/${taskId}`, { method: "DELETE" });
}

export function resumeTask(
  taskId: string,
  body: ResumeRequest = {},
): Promise<{ task_id: string; status: string; note: string }> {
  return apiFetch(`/tasks/${taskId}/resume`, { method: "POST", body });
}

export function getTaskPr(taskId: string): Promise<PRInfoResponse> {
  return apiFetch<PRInfoResponse>(`/tasks/${taskId}/pr`);
}
