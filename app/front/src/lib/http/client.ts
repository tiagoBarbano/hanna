import { z } from "zod";

/**
 * Cliente HTTP central (plano §5.2: `src/lib/http/` — validação de resposta
 * em runtime com Zod; nunca expor `any`).
 */

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(`API ${status}: ${detail}`);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export interface ApiClientOptions {
  baseUrl: string;
}

export function createApiClient(options: ApiClientOptions) {
  const { baseUrl } = options;

  async function request<T>(
    path: string,
    schema: z.ZodType<T>,
    init?: RequestInit,
  ): Promise<T> {
    const response = await fetch(`${baseUrl}${path}`, {
      ...init,
      credentials: "include",
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
    if (!response.ok) {
      let detail = response.statusText;
      try {
        const body: unknown = await response.json();
        if (
          typeof body === "object" &&
          body !== null &&
          "detail" in body &&
          typeof (body as { detail: unknown }).detail === "string"
        ) {
          detail = (body as { detail: string }).detail;
        }
      } catch {
        // corpo não-JSON: mantém statusText
      }
      throw new ApiError(response.status, detail);
    }
    if (response.status === 204) {
      return undefined as T;
    }
    const json: unknown = await response.json();
    return schema.parse(json);
  }

  return {
    get<T>(path: string, schema: z.ZodType<T>): Promise<T> {
      return request(path, schema);
    },
    post<T>(path: string, schema: z.ZodType<T>, body?: unknown): Promise<T> {
      return request(path, schema, {
        method: "POST",
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    },
    patch<T>(path: string, schema: z.ZodType<T>, body?: unknown): Promise<T> {
      return request(path, schema, {
        method: "PATCH",
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    },
    delete<T>(path: string, schema: z.ZodType<T>): Promise<T> {
      return request(path, schema, { method: "DELETE" });
    },
  };
}
