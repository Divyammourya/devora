/** Typed client for the Devora backend. */

import type {
  Project,
  ProjectIndex,
  RunResult,
  TaskDetail,
} from "./types";

export const API_BASE =
  (import.meta.env.VITE_API_BASE as string | undefined) ?? "http://127.0.0.1:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      /* non-JSON error body: keep the status line */
    }
    throw new Error(detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  health: () => request<{ status: string; version: string }>("/api/health"),

  listProjects: () => request<Project[]>("/api/projects"),

  createProject: (name: string) =>
    request<Project>("/api/projects", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),

  indexProject: (projectId: number) =>
    request<ProjectIndex>(`/api/projects/${projectId}/index`),

  readFile: (projectId: number, path: string) =>
    request<{ path: string; content: string }>(
      `/api/projects/${projectId}/files?path=${encodeURIComponent(path)}`,
    ),

  writeFile: (projectId: number, path: string, content: string) =>
    request<{ path: string; content: string }>(`/api/projects/${projectId}/files`, {
      method: "PUT",
      body: JSON.stringify({ path, content }),
    }),

  createTask: (projectId: number, goal: string) =>
    request<TaskDetail>(`/api/tasks`, {
      method: "POST",
      body: JSON.stringify({ project_id: projectId, goal }),
    }),

  getTask: (taskId: number) => request<TaskDetail>(`/api/tasks/${taskId}`),

  decideApproval: (taskId: number, approvalId: number, approve: boolean) =>
    request<{ id: number; status: string }>(
      `/api/tasks/${taskId}/approvals/${approvalId}?approve=${approve}`,
      { method: "POST" },
    ),

  runTask: (taskId: number) =>
    request<RunResult>(`/api/tasks/${taskId}/run`, { method: "POST" }),
};

export const taskSocketUrl = (taskId: number): string =>
  `${API_BASE.replace(/^http/, "ws")}/ws/tasks/${taskId}`;
