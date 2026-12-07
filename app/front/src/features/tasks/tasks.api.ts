import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contratos de tarefas e projetos (backend: `features/tasks/dto/
 * models.py`). REQ-011: criação, priorização, prazos, categorias,
 * projetos, status e histórico.
 */

export const taskPrioritySchema = z.enum(["baixa", "media", "alta"]);
export const taskStatusSchema = z.enum([
  "ABERTA",
  "EM_ANDAMENTO",
  "CONCLUIDA",
  "CANCELADA",
]);

export const taskResponseSchema = z.object({
  id: z.string(),
  project_id: z.string().nullable(),
  project_name: z.string().nullable(),
  title: z.string(),
  description: z.string().nullable(),
  priority: taskPrioritySchema,
  category: z.string(),
  status: taskStatusSchema,
  due_date: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});

export type TaskResponse = z.infer<typeof taskResponseSchema>;

export const taskListResponseSchema = z.object({
  items: z.array(taskResponseSchema),
  total: z.number(),
});

export type TaskListResponse = z.infer<typeof taskListResponseSchema>;

export const projectResponseSchema = z.object({
  id: z.string(),
  name: z.string(),
  created_at: z.string(),
});

export type ProjectResponse = z.infer<typeof projectResponseSchema>;

export const projectListResponseSchema = z.object({
  items: z.array(projectResponseSchema),
});

export type ProjectListResponse = z.infer<typeof projectListResponseSchema>;

export const taskCreateRequestSchema = z.object({
  title: z.string().min(1).max(500),
  description: z.string().max(5000).nullish(),
  priority: taskPrioritySchema,
  category: z.string().max(200),
  due_date: z.string().nullish(),
  project_id: z.string().nullish(),
});

export type TaskCreateRequest = z.infer<typeof taskCreateRequestSchema>;

export const taskUpdateRequestSchema = z.object({
  title: z.string().min(1).max(500).optional(),
  description: z.string().max(5000).nullish(),
  priority: taskPrioritySchema.optional(),
  category: z.string().max(200).optional(),
  due_date: z.string().nullish(),
  project_id: z.string().nullish(),
  status: taskStatusSchema.optional(),
});

export const taskEventResponseSchema = z.object({
  id: z.string(),
  task_id: z.string(),
  event_type: z.string(),
  payload: z.record(z.string(), z.unknown()),
  created_at: z.string(),
});

export type TaskEventResponse = z.infer<typeof taskEventResponseSchema>;

export const taskHistoryResponseSchema = z.object({
  items: z.array(taskEventResponseSchema),
  total: z.number(),
});

export type TaskHistoryResponse = z.infer<typeof taskHistoryResponseSchema>;

const apiBaseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl: apiBaseUrl });

export function listTasks(): Promise<TaskListResponse> {
  return client.get("/tasks", taskListResponseSchema);
}

export function createTask(
  request: TaskCreateRequest,
): Promise<TaskResponse> {
  return client.post("/tasks", taskResponseSchema, request);
}

export function updateTask(
  taskId: string,
  request: z.input<typeof taskUpdateRequestSchema>,
): Promise<TaskResponse> {
  return client.patch(`/tasks/${taskId}`, taskResponseSchema, request);
}

export function deleteTask(taskId: string): Promise<void> {
  return client.delete(`/tasks/${taskId}`, z.void());
}

export function getTaskHistory(taskId: string): Promise<TaskHistoryResponse> {
  return client.get(`/tasks/${taskId}/history`, taskHistoryResponseSchema);
}

export function listProjects(): Promise<ProjectListResponse> {
  return client.get("/projects", projectListResponseSchema);
}

export function createProject(name: string): Promise<ProjectResponse> {
  return client.post("/projects", projectResponseSchema, { name });
}
