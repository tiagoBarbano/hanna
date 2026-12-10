import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contratos de aprovações (backend: `features/approvals/dto/models.py`).
 * REQ-010/RN-002..004: solicitações PENDENTE→APROVADA|REJEITADA|EXPIRADA
 * com prazo de expiração (RN-003).
 */

export const approvalStatusSchema = z.enum([
  "PENDENTE",
  "APROVADA",
  "REJEITADA",
  "EXPIRADA",
]);

export const approvalRequestResponseSchema = z.object({
  id: z.string(),
  operation: z.string(),
  status: approvalStatusSchema,
  payload: z.record(z.string(), z.unknown()),
  created_at: z.string(),
  expires_at: z.string(),
  decided_at: z.string().nullable(),
});

export type ApprovalRequestResponse = z.infer<
  typeof approvalRequestResponseSchema
>;

export const approvalRequestListResponseSchema = z.object({
  items: z.array(approvalRequestResponseSchema),
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
});

export type ApprovalRequestListResponse = z.infer<
  typeof approvalRequestListResponseSchema
>;

const apiBaseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl: apiBaseUrl });

export function listApprovalRequests(
  limit = 100,
  offset = 0,
): Promise<ApprovalRequestListResponse> {
  return client.get(
    `/approval-requests?limit=${limit}&offset=${offset}`,
    approvalRequestListResponseSchema,
  );
}

export function approveApprovalRequest(
  requestId: string,
  reason?: string,
  remember?: boolean,
): Promise<ApprovalRequestResponse> {
  // ``remember`` só surte efeito para propostas ``consultar_site``
  // (D-3 — consulta-web-agente); o backend ignora em outras operações.
  const body: Record<string, unknown> = {};
  if (reason !== undefined) {
    body["reason"] = reason;
  }
  if (remember !== undefined) {
    body["remember"] = remember;
  }
  return client.post(
    `/approval-requests/${requestId}/approve`,
    approvalRequestResponseSchema,
    Object.keys(body).length === 0 ? undefined : body,
  );
}

export function denyApprovalRequest(
  requestId: string,
  reason?: string,
): Promise<ApprovalRequestResponse> {
  return client.post(
    `/approval-requests/${requestId}/deny`,
    approvalRequestResponseSchema,
    reason === undefined ? undefined : { reason },
  );
}
