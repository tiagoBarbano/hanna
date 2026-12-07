import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contrato de autenticação (backend: `features/auth/dto/models.py`).
 * Sessão mantida pelo backend em cookie HttpOnly; o front não vê o token.
 */

export const sessionResponseSchema = z.object({
  user_id: z.string(),
  username: z.string(),
  expires_at: z.string(),
});

export type SessionResponse = z.infer<typeof sessionResponseSchema>;

export const loginRequestSchema = z.object({
  password: z.string().min(1),
});

const baseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl });

export function login(password: string): Promise<SessionResponse> {
  return client.post("/auth/login", sessionResponseSchema, {
    password: loginRequestSchema.parse({ password }).password,
  });
}

export function getSession(): Promise<SessionResponse> {
  return client.get("/auth/session", sessionResponseSchema);
}

export function logout(): Promise<void> {
  return client.post("/auth/logout", z.void());
}
