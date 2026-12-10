import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contratos do dashboard (backend: `features/dashboard/dto/models.py`).
 * REQ-013/AC-014: cinco elementos — saudação contextual, atividades em
 * andamento, tarefas prioritárias, notificações e agentes ativos.
 */

export const dashboardActivitySchema = z.object({
  id: z.string(),
  kind: z.string(),
  summary: z.string(),
  status: z.string(),
  created_at: z.string(),
});

export const dashboardTaskSchema = z.object({
  id: z.string(),
  title: z.string(),
  priority: z.string(),
  status: z.string(),
  due_date: z.string().nullable(),
  created_at: z.string(),
});

export const dashboardNotificationSchema = z.object({
  id: z.string(),
  kind: z.string(),
  message: z.string(),
  created_at: z.string(),
});

export const dashboardAgentSchema = z.object({
  id: z.string(),
  name: z.string(),
  run_id: z.string(),
  run_status: z.string(),
});

/** Última execução de agendamento (REQ-028; status/error via REQ-035). */
export const dashboardScheduleRunSchema = z.object({
  id: z.string(),
  schedule_id: z.string(),
  schedule_title: z.string(),
  scheduled_at: z.string(),
  finished_at: z.string(),
  summary: z.string(),
  status: z.string(),
  error: z.string().nullable(),
});

/** Digest do dia (digest-diario-mural — REQ-051/AC-065). */
export const dashboardDigestSchema = z.object({
  status: z.string(),
  content: z.string().nullable(),
  generated_at: z.string(),
});

export const dashboardResponseSchema = z.object({
  greeting: z.string(),
  activities_in_progress: z.array(dashboardActivitySchema),
  priority_tasks: z.array(dashboardTaskSchema),
  notifications: z.array(dashboardNotificationSchema),
  active_agents: z.array(dashboardAgentSchema),
  // Campo aditivo (REQ-028): tolerante a back sem o campo.
  recent_schedule_runs: z.array(dashboardScheduleRunSchema).default([]),
  // Campo aditivo (REQ-051): tolerante a back sem o campo; null = sem post-it.
  digest: dashboardDigestSchema.nullable().default(null),
});

export type DashboardResponse = z.infer<typeof dashboardResponseSchema>;

const apiBaseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl: apiBaseUrl });

export function getDashboard(): Promise<DashboardResponse> {
  return client.get("/dashboard", dashboardResponseSchema);
}
