/** Contracts mirrored from the backend Pydantic schemas. */

export type TaskStatus = "pending" | "running" | "completed" | "incomplete" | "failed";

export interface Project {
  id: number;
  name: string;
  slug: string;
  root_path: string;
  created_at: string;
}

export interface FileNode {
  path: string;
  name: string;
  is_dir: boolean;
  size: number;
  children: FileNode[];
}

export interface StackInfo {
  languages: Record<string, number>;
  frameworks: string[];
  manifests: string[];
  file_count: number;
}

export interface ProjectIndex {
  project_id: number;
  root_path: string;
  tree: FileNode[];
  stack: StackInfo;
}

export interface PlanStep {
  id: number;
  title: string;
  detail: string;
  status: string;
}

export interface ToolCall {
  id: number;
  tool_name: string;
  arguments: string;
  status: string;
  summary: string;
  duration_ms: number;
}

export interface Message {
  id: number;
  role: string;
  content: string;
  created_at: string;
}

export interface TaskDetail {
  id: number;
  project_id: number;
  goal: string;
  status: TaskStatus;
  plan: PlanStep[];
  report: string | null;
  created_at: string;
  updated_at: string;
  messages: Message[];
  tool_calls: ToolCall[];
}

export interface AgentEvent {
  task_id: number;
  phase: string;
  type: string;
  detail: string;
  payload: Record<string, unknown>;
}

export interface RunResult {
  task_id: number;
  status: TaskStatus;
  plan: PlanStep[];
  report: string;
  steps_used: number;
  events: AgentEvent[];
}
