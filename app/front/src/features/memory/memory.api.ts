import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contratos de memória persistente (backend: `features/memory/dto/
 * models.py`). REQ-005/REQ-006: visualização, busca, edição e exclusão
 * disponíveis desde o MVP.
 */

export const memoryKindSchema = z.enum(["fato", "preferencia", "episodio"]);

export const memoryResponseSchema = z.object({
  id: z.string(),
  kind: memoryKindSchema,
  content: z.string(),
  created_at: z.string(),
  updated_at: z.string().nullable(),
});

export type MemoryResponse = z.infer<typeof memoryResponseSchema>;

export const memoryListResponseSchema = z.object({
  items: z.array(memoryResponseSchema),
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
});

export type MemoryListResponse = z.infer<typeof memoryListResponseSchema>;

export const memorySearchItemSchema = z.object({
  memory: memoryResponseSchema,
  distance: z.number(),
});

export const memorySearchResponseSchema = z.object({
  items: z.array(memorySearchItemSchema),
});

export type MemorySearchResponse = z.infer<typeof memorySearchResponseSchema>;

const apiBaseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl: apiBaseUrl });

export function listMemories(): Promise<MemoryListResponse> {
  return client.get("/memories?limit=200", memoryListResponseSchema);
}

export function createMemory(
  kind: z.infer<typeof memoryKindSchema>,
  content: string,
): Promise<MemoryResponse> {
  return client.post("/memories", memoryResponseSchema, { kind, content });
}

export function updateMemory(
  memoryId: string,
  content: string,
): Promise<MemoryResponse> {
  return client.patch(`/memories/${memoryId}`, memoryResponseSchema, {
    content,
  });
}

export function deleteMemory(memoryId: string): Promise<void> {
  return client.delete(`/memories/${memoryId}`, z.void());
}

export function searchMemories(
  query: string,
  limit = 5,
): Promise<MemorySearchResponse> {
  return client.post(
    "/memories/search",
    memorySearchResponseSchema,
    { query, limit },
  );
}
