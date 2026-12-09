import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contratos de agendamentos de tarefas (backend: `features/schedules/dto/
 * models.py`). REQ-016..021: criação autenticada, cron com timezone,
 * estados ATIVO/PAUSADO/CANCELADO, execuções rastreáveis e acesso externo
 * opt-in por agendamento.
 *
 * SDD: REQ-025, REQ-026 (provider "site" — sites-permitidos, V012).
 */

export const scheduleTaskKindSchema = z.enum(["analise_local", "comando_local"]);
export const scheduleStatusSchema = z.enum(["ATIVO", "PAUSADO", "CANCELADO"]);
export const scheduleRunStatusSchema = z.enum([
  "PENDENTE",
  "EM_ANDAMENTO",
  "CONCLUIDA",
  "FALHOU",
  "CANCELADA",
]);

/** Provedores externos declaráveis (registro fechado — V-03).
 *  "site" adicionado pela V012 (REQ-025 — R-06: coordenado com dto Python + CHECK). */
export const externalProviderSchema = z.enum(["coingecko", "site"]);

export const scheduleResponseSchema = z.object({
  id: z.string(),
  title: z.string(),
  instructions: z.string(),
  task_kind: scheduleTaskKindSchema,
  cron_expression: z.string(),
  timezone: z.string(),
  external_provider: externalProviderSchema.nullable(),
  external_config: z.record(z.string(), z.unknown()),
  status: scheduleStatusSchema,
  next_run_at: z.string().nullable(),
  last_run_at: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string().nullable(),
});

export type ScheduleResponse = z.infer<typeof scheduleResponseSchema>;

export const scheduleListResponseSchema = z.object({
  items: z.array(scheduleResponseSchema),
  total: z.number(),
});

export type ScheduleListResponse = z.infer<typeof scheduleListResponseSchema>;

export const scheduleCreateRequestSchema = z.object({
  title: z.string().min(1).max(500),
  instructions: z.string().max(5000).default(""),
  task_kind: scheduleTaskKindSchema.default("analise_local"),
  cron_expression: z.string().min(1).max(120),
  timezone: z.string().max(64).nullish(),
  external_provider: externalProviderSchema.nullable(),
  external_config: z.record(z.string(), z.unknown()).nullish(),
});

export type ScheduleCreateRequest = z.infer<typeof scheduleCreateRequestSchema>;

export const scheduleUpdateRequestSchema = z.object({
  title: z.string().min(1).max(500).optional(),
  instructions: z.string().max(5000).optional(),
  task_kind: scheduleTaskKindSchema.optional(),
  cron_expression: z.string().min(1).max(120).optional(),
  timezone: z.string().max(64).nullable().optional(),
  external_provider: externalProviderSchema.nullable().optional(),
  external_config: z.record(z.string(), z.unknown()).nullable().optional(),
});

export const scheduleRunResponseSchema = z.object({
  id: z.string(),
  schedule_id: z.string(),
  scheduled_at: z.string(),
  status: scheduleRunStatusSchema,
  result: z.record(z.string(), z.unknown()).nullable(),
  error: z.string().nullable(),
  activity_id: z.string().nullable(),
  job_id: z.string().nullable(),
  started_at: z.string().nullable(),
  finished_at: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string().nullable(),
});

export type ScheduleRunResponse = z.infer<typeof scheduleRunResponseSchema>;

export const scheduleRunListResponseSchema = z.object({
  items: z.array(scheduleRunResponseSchema),
  total: z.number(),
});

export type ScheduleRunListResponse = z.infer<
  typeof scheduleRunListResponseSchema
>;

const apiBaseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl: apiBaseUrl });

function queryString<P extends object>(params: P): string {
  const search = new URLSearchParams();
  const entries = Object.entries(params) as [string, string | number | undefined][];
  for (const [key, value] of entries) {
    if (value !== undefined) {
      search.set(key, String(value));
    }
  }
  const encoded = search.toString();
  return encoded === "" ? "" : `?${encoded}`;
}

export interface ScheduleListQuery {
  status?: ScheduleResponse["status"];
  limit?: number;
  offset?: number;
}

export function listSchedules(
  query: ScheduleListQuery = {},
): Promise<ScheduleListResponse> {
  return client.get(`/schedules${queryString(query)}`, scheduleListResponseSchema);
}

export function createSchedule(
  request: ScheduleCreateRequest,
): Promise<ScheduleResponse> {
  return client.post("/schedules", scheduleResponseSchema, request);
}

export function getSchedule(scheduleId: string): Promise<ScheduleResponse> {
  return client.get(`/schedules/${scheduleId}`, scheduleResponseSchema);
}

export function updateSchedule(
  scheduleId: string,
  request: z.input<typeof scheduleUpdateRequestSchema>,
): Promise<ScheduleResponse> {
  return client.patch(`/schedules/${scheduleId}`, scheduleResponseSchema, request);
}

export function pauseSchedule(scheduleId: string): Promise<ScheduleResponse> {
  return client.post(
    `/schedules/${scheduleId}/pause`,
    scheduleResponseSchema,
  );
}

export function cancelSchedule(scheduleId: string): Promise<ScheduleResponse> {
  return client.post(
    `/schedules/${scheduleId}/cancel`,
    scheduleResponseSchema,
  );
}

export function listScheduleRuns(
  scheduleId: string,
  query: { limit?: number; offset?: number } = {},
): Promise<ScheduleRunListResponse> {
  return client.get(
    `/schedules/${scheduleId}/runs${queryString(query)}`,
    scheduleRunListResponseSchema,
  );
}

export function getScheduleRun(runId: string): Promise<ScheduleRunResponse> {
  return client.get(`/schedule-runs/${runId}`, scheduleRunResponseSchema);
}

export function cancelScheduleRun(runId: string): Promise<ScheduleRunResponse> {
  return client.post(`/schedule-runs/${runId}/cancel`, scheduleRunResponseSchema);
}
