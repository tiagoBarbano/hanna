import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contratos de atividades e auditoria (backend:
 * `features/activities/dto/models.py`).
 */

export const activityResponseSchema = z.object({
  id: z.string(),
  kind: z.string(),
  status: z.enum(["EM_ANDAMENTO", "CONCLUIDA", "FALHOU", "CANCELADA"]),
  summary: z.string(),
  payload: z.record(z.string(), z.unknown()),
  created_at: z.string(),
  updated_at: z.string().nullable(),
});

export type ActivityResponse = z.infer<typeof activityResponseSchema>;

export const activityEventResponseSchema = z.object({
  id: z.string(),
  activity_id: z.string(),
  event_type: z.string(),
  payload: z.record(z.string(), z.unknown()),
  created_at: z.string(),
});

export type ActivityEventResponse = z.infer<typeof activityEventResponseSchema>;

export const activityDetailResponseSchema = activityResponseSchema.extend({
  events: z.array(activityEventResponseSchema),
});

export type ActivityDetailResponse = z.infer<typeof activityDetailResponseSchema>;

export const activityListResponseSchema = z.object({
  items: z.array(activityResponseSchema),
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
});

export type ActivityListResponse = z.infer<typeof activityListResponseSchema>;

const apiBaseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl: apiBaseUrl });

export interface ActivityFilters {
  kind?: string;
  status?: ActivityResponse["status"];
  limit?: number;
  offset?: number;
}

export function listActivities(
  filters: ActivityFilters = {},
): Promise<ActivityListResponse> {
  const params = new URLSearchParams();
  if (filters.kind) params.set("kind", filters.kind);
  if (filters.status) params.set("status", filters.status);
  params.set("limit", String(filters.limit ?? 50));
  params.set("offset", String(filters.offset ?? 0));
  return client.get(`/activities?${params.toString()}`, activityListResponseSchema);
}

export function getActivity(activityId: string): Promise<ActivityDetailResponse> {
  return client.get(`/activities/${activityId}`, activityDetailResponseSchema);
}
