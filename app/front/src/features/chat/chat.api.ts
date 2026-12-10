import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contratos de conversas/chat (backend: `features/conversations/dto/
 * models.py` e `features/chat/`). O banco é a fonte de verdade das
 * mensagens e o SSE é transporte descartável (plano §2.10).
 */

export const apiBaseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl: apiBaseUrl });

export const conversationResponseSchema = z.object({
  id: z.string(),
  title: z.string(),
  created_at: z.string(),
  updated_at: z.string().nullable(),
});

export type ConversationResponse = z.infer<typeof conversationResponseSchema>;

export const conversationListResponseSchema = z.object({
  items: z.array(conversationResponseSchema),
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
});

export type ConversationListResponse = z.infer<typeof conversationListResponseSchema>;

export const messageRoleSchema = z.enum(["user", "assistant", "system"]);

/**
 * Métricas de geração da resposta do assistente (migration V010):
 * velocidade em tokens/s, tokens gerados, TTFT e tempo total.
 * Ausente em mensagens antigas ou sem métricas reportadas pelo servidor.
 */
export const messageMetricsSchema = z
  .object({
    completion_tokens: z.number().nullable().optional(),
    tokens_per_second: z.number().nullable().optional(),
    ttft_seconds: z.number().nullable().optional(),
    elapsed_seconds: z.number().nullable().optional(),
    characters: z.number().nullable().optional(),
  })
  .nullish();

export type MessageMetrics = NonNullable<z.infer<typeof messageMetricsSchema>>;

export const messageResponseSchema = z.object({
  id: z.string(),
  conversation_id: z.string(),
  role: messageRoleSchema,
  content: z.string(),
  created_at: z.string(),
  metrics: messageMetricsSchema,
});

export type MessageResponse = z.infer<typeof messageResponseSchema>;

export const messageListResponseSchema = z.object({
  items: z.array(messageResponseSchema),
});

export type MessageListResponse = z.infer<typeof messageListResponseSchema>;

/** Payload do evento SSE `message` (sem `conversation_id`). */
export const sseMessageDataSchema = z.object({
  id: z.string(),
  role: messageRoleSchema,
  content: z.string(),
  created_at: z.string(),
  metrics: messageMetricsSchema,
});

export type SseMessageData = z.infer<typeof sseMessageDataSchema>;

export function listConversations(
  limit = 50,
  offset = 0,
): Promise<ConversationListResponse> {
  return client.get(
    `/conversations?limit=${limit}&offset=${offset}`,
    conversationListResponseSchema,
  );
}

export function createConversation(title = ""): Promise<ConversationResponse> {
  return client.post("/conversations", conversationResponseSchema, { title });
}

/** Renomeia uma conversa (título manual na interface). */
export function renameConversation(
  conversationId: string,
  title: string,
): Promise<ConversationResponse> {
  return client.patch(`/conversations/${conversationId}`, conversationResponseSchema, {
    title,
  });
}

export async function deleteConversation(conversationId: string): Promise<void> {
  await client.delete(`/conversations/${conversationId}`, z.void());
}

export function listMessages(conversationId: string): Promise<MessageListResponse> {
  return client.get(
    `/conversations/${conversationId}/messages`,
    messageListResponseSchema,
  );
}

export function sendMessage(
  conversationId: string,
  content: string,
): Promise<MessageResponse> {
  return client.post(
    `/conversations/${conversationId}/messages`,
    messageResponseSchema,
    { content },
  );
}

export function conversationEventsUrl(conversationId: string): string {
  return `${apiBaseUrl}/conversations/${conversationId}/events`;
}

/**
 * Proposta de ação derivada de um turno (backend:
 * `features/chat/dto/proposals.py` — feature chat-que-age). Cada proposta
 * é uma solicitação de aprovação com `operation=chat_proposal`; as ações
 * Aprovar/Recusar usam os endpoints vigentes de aprovações.
 */
export const chatProposalSchema = z.object({
  id: z.string(),
  action_type: z.string(),
  params: z.record(z.string(), z.unknown()),
  justification: z.string(),
  status: z.enum(["PENDENTE", "APROVADA", "REJEITADA", "EXPIRADA"]),
  created_at: z.string(),
  expires_at: z.string(),
  decided_at: z.string().nullable(),
});

export type ChatProposal = z.infer<typeof chatProposalSchema>;

export const chatProposalListResponseSchema = z.object({
  items: z.array(chatProposalSchema),
});

export type ChatProposalListResponse = z.infer<
  typeof chatProposalListResponseSchema
>;

/** Lista as propostas de ação de uma conversa (REQ-040). */
export function listProposals(
  conversationId: string,
): Promise<ChatProposalListResponse> {
  return client.get(
    `/conversations/${conversationId}/proposals`,
    chatProposalListResponseSchema,
  );
}
