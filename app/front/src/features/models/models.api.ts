import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contratos do registry de modelos (backend: `features/models/dto/
 * models.py`). Cadastro/listagem/edição/remoção, presets, marcação de
 * padrão, uso por conversas e teste de conexão (REQ-072/073/078/079,
 * QO-002). **Nenhum campo de segredo** trafega na resposta — chave e
 * token GitHub são exibidos mascarados/ausentes (RNF-017/019).
 */

// SDD: REQ-072, REQ-073, REQ-078, REQ-079, RNF-017, RNF-019, AC-086, AC-093, AC-094, AC-096
export const modelResponseSchema = z.object({
  id: z.string(),
  name: z.string(),
  display_name: z.string(),
  protocol: z.string(),
  provider: z.string(),
  base_url: z.string(),
  is_default: z.boolean(),
  has_api_key: z.boolean(),
  has_github_token: z.boolean(),
  github_token_expires_at: z.string().nullable(),
  conversation_count: z.number(),
  created_at: z.string(),
  updated_at: z.string().nullable(),
});

export type ModelResponse = z.infer<typeof modelResponseSchema>;

export const modelListResponseSchema = z.object({
  items: z.array(modelResponseSchema),
  total: z.number(),
});

export type ModelListResponse = z.infer<typeof modelListResponseSchema>;

export const modelPresetResponseSchema = z.object({
  key: z.string(),
  label: z.string(),
  protocol: z.string(),
  provider: z.string(),
  base_url: z.string(),
  requires_key: z.boolean(),
  description: z.string(),
});

export type ModelPresetResponse = z.infer<typeof modelPresetResponseSchema>;

export const modelPresetListResponseSchema = z.object({
  items: z.array(modelPresetResponseSchema),
  total: z.number(),
});

export type ModelPresetListResponse = z.infer<typeof modelPresetListResponseSchema>;

/** Corpo de criação: preset OU genérico (protocol/provider/base_url). */
export const modelCreateRequestSchema = z.object({
  name: z.string().min(1).max(200),
  display_name: z.string().max(200).optional(),
  preset: z.string().max(50).optional(),
  protocol: z.enum(["openai_compatible", "anthropic"]).optional(),
  provider: z
    .enum(["generic", "chatgpt", "claude", "copilot", "qwen_cloud", "qwen_local"])
    .optional(),
  base_url: z.string().max(2000).optional(),
  api_key: z.string().max(500).optional(),
  is_default: z.boolean().optional(),
});

export type ModelCreateRequest = z.infer<typeof modelCreateRequestSchema>;

/** Corpo de atualização parcial (nome é imutável). */
export const modelUpdateRequestSchema = z.object({
  display_name: z.string().max(200).optional(),
  base_url: z.string().max(2000).optional(),
  api_key: z.string().max(500).optional(),
  is_default: z.boolean().optional(),
});

export type ModelUpdateRequest = z.infer<typeof modelUpdateRequestSchema>;

export const affectedConversationSchema = z.object({
  conversation_id: z.string(),
  title: z.string(),
});

export const modelUsageResponseSchema = z.object({
  model_id: z.string(),
  total: z.number(),
  items: z.array(affectedConversationSchema),
});

export type ModelUsageResponse = z.infer<typeof modelUsageResponseSchema>;

export const modelTestResponseSchema = z.object({
  ok: z.boolean(),
  detail: z.string(),
  latency_ms: z.number().nullable(),
});

export type ModelTestResponse = z.infer<typeof modelTestResponseSchema>;

/** Device flow GitHub do preset Copilot (REQ-080 — Marco 10). */
export const copilotConnectResponseSchema = z.object({
  model_id: z.string(),
  user_code: z.string(),
  verification_uri: z.string(),
  interval: z.number(),
  expires_in: z.number(),
});

export type CopilotConnectResponse = z.infer<typeof copilotConnectResponseSchema>;

export const copilotConnectionResponseSchema = z.object({
  state: z.enum(["pending", "authorized", "expired", "error"]),
  model_id: z.string().nullable(),
  user_code: z.string().nullable(),
  verification_uri: z.string().nullable(),
  interval: z.number().nullable(),
  expires_in: z.number().nullable(),
  detail: z.string().nullable(),
  github_token_expires_at: z.string().nullable(),
});

export type CopilotConnectionResponse = z.infer<typeof copilotConnectionResponseSchema>;

const apiBaseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl: apiBaseUrl });

export function listModels(): Promise<ModelListResponse> {
  return client.get("/models", modelListResponseSchema);
}

export function listModelPresets(): Promise<ModelPresetListResponse> {
  return client.get("/models/presets", modelPresetListResponseSchema);
}

export function createModel(request: ModelCreateRequest): Promise<ModelResponse> {
  return client.post("/models", modelResponseSchema, request);
}

export function updateModel(
  modelId: string,
  request: ModelUpdateRequest,
): Promise<ModelResponse> {
  return client.patch(`/models/${modelId}`, modelResponseSchema, request);
}

export async function deleteModel(modelId: string): Promise<void> {
  await client.delete(`/models/${modelId}`, z.void());
}

export function getModelUsage(modelId: string): Promise<ModelUsageResponse> {
  return client.get(`/models/${modelId}/usage`, modelUsageResponseSchema);
}

export function testModelConnection(modelId: string): Promise<ModelTestResponse> {
  return client.post(`/models/${modelId}/test`, modelTestResponseSchema);
}

// SDD: REQ-080, RNF-019, AC-097, QA-002, QA-003
/** Inicia a conexão GitHub de um modelo Copilot (device flow). */
export function copilotConnect(modelId: string): Promise<CopilotConnectResponse> {
  return client.post("/models/copilot/connect", copilotConnectResponseSchema, {
    model_id: modelId,
  });
}

/** Um poll do grant do device flow (a UI faz o polling periódico). */
export function copilotConnection(): Promise<CopilotConnectionResponse> {
  return client.get("/models/copilot/connection", copilotConnectionResponseSchema);
}
