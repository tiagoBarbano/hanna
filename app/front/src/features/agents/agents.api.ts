import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contratos de agentes e execuções (backend: `features/agents/dto/
 * models.py`). REQ-007/REQ-008: cadastro reutilizável com especialidade,
 * instruções e configurações; execuções individuais.
 */

export const agentResponseSchema = z.object({
  id: z.string(),
  name: z.string(),
  specialty: z.string(),
  instructions: z.string(),
  settings: z.record(z.string(), z.unknown()),
  created_at: z.string(),
  updated_at: z.string().nullable(),
});

export type AgentResponse = z.infer<typeof agentResponseSchema>;

export const agentListResponseSchema = z.object({
  items: z.array(agentResponseSchema),
  total: z.number(),
});

export type AgentListResponse = z.infer<typeof agentListResponseSchema>;

export const agentCreateRequestSchema = z.object({
  name: z.string().min(1).max(200),
  specialty: z.string().max(2000),
  instructions: z.string().max(10_000),
  settings: z.record(z.string(), z.unknown()),
});

export type AgentCreateRequest = z.infer<typeof agentCreateRequestSchema>;

export const runStatusSchema = z.enum([
  "QUEUED",
  "RUNNING",
  "SUCCEEDED",
  "FAILED",
  "CANCELLED",
]);

export const agentRunResponseSchema = z.object({
  id: z.string(),
  agent_id: z.string(),
  status: runStatusSchema,
  input: z.record(z.string(), z.unknown()),
  result: z.record(z.string(), z.unknown()).nullable(),
  error: z.string().nullable(),
  created_at: z.string(),
  started_at: z.string().nullable(),
  finished_at: z.string().nullable(),
});

export type AgentRunResponse = z.infer<typeof agentRunResponseSchema>;

const apiBaseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl: apiBaseUrl });

export function listAgents(): Promise<AgentListResponse> {
  return client.get("/agents", agentListResponseSchema);
}

export function createAgent(request: AgentCreateRequest): Promise<AgentResponse> {
  return client.post("/agents", agentResponseSchema, request);
}

export function startAgentRun(
  agentId: string,
  input: Record<string, string> = {},
): Promise<AgentRunResponse> {
  return client.post(`/agents/${agentId}/runs`, agentRunResponseSchema, {
    input,
  });
}

/** Obtém o estado atual de uma execução (acompanhamento — REQ-008). */
export function getAgentRun(runId: string): Promise<AgentRunResponse> {
  return client.get(`/agent-runs/${runId}`, agentRunResponseSchema);
}

export function cancelAgentRun(runId: string): Promise<AgentRunResponse> {
  return client.post(`/agent-runs/${runId}/cancel`, agentRunResponseSchema);
}

/** Revoga um agente (execuções caem em cascata — REQ-007). */
export async function deleteAgent(agentId: string): Promise<void> {
  await client.delete(`/agents/${agentId}`, z.void());
}
