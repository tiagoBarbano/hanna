import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contratos do admin MCP (backend: `features/mcp/dto/models.py` e
 * `features/permissions/dto/models.py`). Cobre o servidor MCP (toggle +
 * tokens — REQ-061..064) e os conectores externos (REQ-065/066/068/070),
 * incluindo a revogação/ajuste de grants via endpoints vigentes de
 * permissão (V-09).
 *
 * SDD: REQ-061, REQ-062, REQ-063, REQ-064, REQ-065, REQ-066, REQ-068,
 * REQ-070, RN-027, AC-076, AC-079, AC-081, AC-083
 */

// ── Servidor MCP (config + tokens) ─────────────────────────────────────

export const mcpConfigSchema = z.object({
  enabled: z.boolean(),
  deployment_enabled: z.boolean(),
});

export type McpConfig = z.infer<typeof mcpConfigSchema>;

export const mcpTokenSchema = z.object({
  id: z.string(),
  label: z.string(),
  created_at: z.string(),
  revoked: z.boolean(),
});

export type McpToken = z.infer<typeof mcpTokenSchema>;

export const mcpTokenListSchema = z.object({
  items: z.array(mcpTokenSchema),
});

export type McpTokenList = z.infer<typeof mcpTokenListSchema>;

/** Token recém-criado: o segredo cru é retornado **uma única vez**
 * (REQ-063/AC-077 — nunca reaparece na listagem). */
export const mcpTokenCreatedSchema = z.object({
  id: z.string(),
  label: z.string(),
  created_at: z.string(),
  token: z.string(),
});

export type McpTokenCreated = z.infer<typeof mcpTokenCreatedSchema>;

// ── Conectores externos ────────────────────────────────────────────────

export const mcpServerSchema = z.object({
  id: z.string(),
  name: z.string(),
  url: z.string(),
  enabled: z.boolean(),
  has_credential: z.boolean(),
  created_at: z.string(),
  updated_at: z.string(),
});

export type McpServer = z.infer<typeof mcpServerSchema>;

export const mcpServerListSchema = z.object({
  items: z.array(mcpServerSchema),
});

export type McpServerList = z.infer<typeof mcpServerListSchema>;

export const mcpServerCreateRequestSchema = z.object({
  name: z.string().min(1).max(100),
  url: z.string().min(1),
  credential: z.string().min(1).nullable().optional(),
});

export type McpServerCreateRequest = z.infer<typeof mcpServerCreateRequestSchema>;

export const mcpServerUpdateRequestSchema = z.object({
  url: z.string().min(1).optional(),
  credential: z.string().min(1).nullable().optional(),
  enabled: z.boolean().optional(),
});

export type McpServerUpdateRequest = z.infer<typeof mcpServerUpdateRequestSchema>;

export const mcpConnectionTestSchema = z.object({
  server_id: z.string(),
  tool_count: z.number(),
  tools: z.array(z.string()),
});

export type McpConnectionTest = z.infer<typeof mcpConnectionTestSchema>;

/** Níveis de autonomia (RN-001) — espelha `PermissionLevel` do backend. */
export const permissionLevelSchema = z.enum(["LIVRE", "CONDICIONADA", "PROTEGIDA"]);

export type PermissionLevel = z.infer<typeof permissionLevelSchema>;

export const mcpImportedToolSchema = z.object({
  tool_id: z.string(),
  name: z.string(),
  external_name: z.string(),
  permission: permissionLevelSchema,
});

export type McpImportedTool = z.infer<typeof mcpImportedToolSchema>;

export const mcpImportResponseSchema = z.object({
  server_id: z.string(),
  imported: z.array(mcpImportedToolSchema),
});

export type McpImportResponse = z.infer<typeof mcpImportResponseSchema>;

/** Ferramenta importada com o grant global atual; `permission: null`
 * significa grant revogado (AC-083). */
export const mcpServerToolSchema = z.object({
  tool_id: z.string(),
  name: z.string(),
  external_name: z.string(),
  enabled: z.boolean(),
  permission: permissionLevelSchema.nullable(),
});

export type McpServerTool = z.infer<typeof mcpServerToolSchema>;

export const mcpServerToolListSchema = z.object({
  items: z.array(mcpServerToolSchema),
});

export type McpServerToolList = z.infer<typeof mcpServerToolListSchema>;

// ── Cliente ────────────────────────────────────────────────────────────

const apiBaseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl: apiBaseUrl });

// Servidor MCP — configuração (toggle no app; camada de deployment via env).

export function getMcpConfig(): Promise<McpConfig> {
  return client.get("/mcp/config", mcpConfigSchema);
}

export function updateMcpConfig(enabled: boolean): Promise<McpConfig> {
  return client.patch("/mcp/config", mcpConfigSchema, { enabled });
}

// Servidor MCP — tokens bearer (o segredo é exibido 1× na criação).

export function listMcpTokens(): Promise<McpTokenList> {
  return client.get("/mcp/tokens", mcpTokenListSchema);
}

export function createMcpToken(label: string): Promise<McpTokenCreated> {
  return client.post("/mcp/tokens", mcpTokenCreatedSchema, { label });
}

export function revokeMcpToken(tokenId: string): Promise<void> {
  return client.delete(`/mcp/tokens/${tokenId}`, z.void());
}

// Conectores externos — CRUD + teste + importação + ferramentas.

export function listMcpServers(): Promise<McpServerList> {
  return client.get("/mcp/servers", mcpServerListSchema);
}

export function createMcpServer(request: McpServerCreateRequest): Promise<McpServer> {
  return client.post("/mcp/servers", mcpServerSchema, request);
}

export function updateMcpServer(
  serverId: string,
  request: McpServerUpdateRequest,
): Promise<McpServer> {
  return client.patch(`/mcp/servers/${serverId}`, mcpServerSchema, request);
}

export function deleteMcpServer(serverId: string): Promise<void> {
  return client.delete(`/mcp/servers/${serverId}`, z.void());
}

export function testMcpServerConnection(serverId: string): Promise<McpConnectionTest> {
  return client.post(`/mcp/servers/${serverId}/test`, mcpConnectionTestSchema);
}

export function importMcpServerTools(serverId: string): Promise<McpImportResponse> {
  return client.post(`/mcp/servers/${serverId}/import`, mcpImportResponseSchema);
}

export function listMcpServerTools(serverId: string): Promise<McpServerToolList> {
  return client.get(`/mcp/servers/${serverId}/tools`, mcpServerToolListSchema);
}

// Ferramentas — ajuste/revogação de grant (V-09: endpoints vigentes de
// permissão; revogação via DELETE — RN-001/AC-024/AC-083).

export const toolPermissionResponseSchema = z.object({
  id: z.string(),
  tool_id: z.string(),
  agent_id: z.string().nullable(),
  permission: permissionLevelSchema,
});

export type ToolPermissionResponse = z.infer<typeof toolPermissionResponseSchema>;

export function updateToolPermission(
  toolId: string,
  permission: PermissionLevel,
): Promise<ToolPermissionResponse> {
  return client.patch(`/tools/${toolId}/permission`, toolPermissionResponseSchema, {
    permission,
  });
}

export function revokeToolPermission(toolId: string): Promise<void> {
  return client.delete(`/tools/${toolId}/permission`, z.void());
}
