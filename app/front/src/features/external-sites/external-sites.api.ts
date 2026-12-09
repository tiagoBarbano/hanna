import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contratos de sites permitidos (backend: `features/external_sites/dto/
 * models.py`). REQ-022..027: allowlist do usuário (nome + URL completa
 * https://), desativar/reativar, remoção física e sessão obrigatória.
 *
 * SDD: REQ-022, REQ-023, REQ-024, RN-018, AC-035, AC-036, AC-040
 */

export const externalSiteResponseSchema = z.object({
  id: z.string(),
  name: z.string(),
  url: z.string(),
  enabled: z.boolean(),
  created_at: z.string(),
  updated_at: z.string().nullable(),
});

export type ExternalSiteResponse = z.infer<typeof externalSiteResponseSchema>;

export const externalSiteListResponseSchema = z.object({
  items: z.array(externalSiteResponseSchema),
  total: z.number(),
});

export type ExternalSiteListResponse = z.infer<typeof externalSiteListResponseSchema>;

export const externalSiteCreateRequestSchema = z.object({
  name: z.string().min(1).max(100),
  url: z.string().min(1),
});

export type ExternalSiteCreateRequest = z.infer<typeof externalSiteCreateRequestSchema>;

export const externalSiteUpdateRequestSchema = z.object({
  name: z.string().min(1).max(100).optional(),
  url: z.string().min(1).optional(),
  enabled: z.boolean().optional(),
});

export type ExternalSiteUpdateRequest = z.infer<typeof externalSiteUpdateRequestSchema>;

const apiBaseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl: apiBaseUrl });

function queryString(params: { limit?: number; offset?: number }): string {
  const search = new URLSearchParams();
  const entries = Object.entries(params) as [string, number | undefined][];
  for (const [key, value] of entries) {
    if (value !== undefined) {
      search.set(key, String(value));
    }
  }
  const encoded = search.toString();
  return encoded === "" ? "" : `?${encoded}`;
}

export function listExternalSites(
  query: { limit?: number; offset?: number } = {},
): Promise<ExternalSiteListResponse> {
  return client.get(
    `/external-sites${queryString(query)}`,
    externalSiteListResponseSchema,
  );
}

export function createExternalSite(
  request: ExternalSiteCreateRequest,
): Promise<ExternalSiteResponse> {
  return client.post("/external-sites", externalSiteResponseSchema, request);
}

export function updateExternalSite(
  siteId: string,
  request: ExternalSiteUpdateRequest,
): Promise<ExternalSiteResponse> {
  return client.patch(`/external-sites/${siteId}`, externalSiteResponseSchema, request);
}

export function deleteExternalSite(siteId: string): Promise<void> {
  return client.delete(`/external-sites/${siteId}`, z.void());
}
