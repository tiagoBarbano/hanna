import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contratos de notificações in-app (backend:
 * `features/notifications/dto/models.py`). RN-007: canal exclusivamente
 * in-app — o front consome apenas a API local.
 */

export const notificationResponseSchema = z.object({
  id: z.string(),
  kind: z.string(),
  message: z.string(),
  read: z.boolean(),
  created_at: z.string(),
});

export type NotificationResponse = z.infer<typeof notificationResponseSchema>;

export const notificationListResponseSchema = z.object({
  items: z.array(notificationResponseSchema),
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
});

export type NotificationListResponse = z.infer<
  typeof notificationListResponseSchema
>;

const apiBaseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl: apiBaseUrl });

export interface NotificationFilters {
  kind?: string;
  unreadOnly?: boolean;
  limit?: number;
  offset?: number;
}

export function listNotifications(
  filters: NotificationFilters = {},
): Promise<NotificationListResponse> {
  const params = new URLSearchParams();
  if (filters.kind) params.set("kind", filters.kind);
  if (filters.unreadOnly) params.set("unread_only", "true");
  params.set("limit", String(filters.limit ?? 50));
  params.set("offset", String(filters.offset ?? 0));
  return client.get(
    `/notifications?${params.toString()}`,
    notificationListResponseSchema,
  );
}

export function markNotificationRead(
  notificationId: string,
): Promise<NotificationResponse> {
  return client.post(
    `/notifications/${notificationId}/read`,
    notificationResponseSchema,
  );
}
