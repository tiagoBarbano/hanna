/**
 * Cliente SSE mínimo (fetch + ReadableStream).
 *
 * O `EventSource` nativo não permite configurar requisições de forma
 * suficiente para a API (cookie HttpOnly + CORS controlado); este cliente
 * faz o parse dos frames SSE (`event:`/`data:`) e entrega eventos tipados
 * ao chamador, que valida o payload com Zod na borda da feature.
 */

export interface SseFrame {
  /** Nome do evento (ex.: `connected`, `message`, `activity`). */
  event: string;
  /** Payload `data:` já desserializado como JSON (unknown até validação). */
  data: unknown;
}

export interface StreamSseOptions {
  /** Sinal de abort (desconexão ao desmontar/trocar de conversa). */
  signal?: AbortSignal;
}

/**
 * Abre o stream SSE e itera os frames até o servidor fechar ou o signal
 * abortar. Linhas de comentário (``: heartbeat``) são descartadas.
 */
export async function* streamSse(
  url: string,
  options: StreamSseOptions = {},
): AsyncGenerator<SseFrame, void, undefined> {
  const response = await fetch(url, {
    credentials: "include",
    headers: { Accept: "text/event-stream" },
    signal: options.signal,
  });
  if (!response.ok || response.body === null) {
    throw new Error(`Stream SSE indisponível (HTTP ${response.status})`);
  }

  const decoder = new TextDecoder();
  const reader = response.body.getReader();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) {
        break;
      }
      buffer += decoder.decode(value, { stream: true });
      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const frame = parseFrame(buffer.slice(0, boundary));
        buffer = buffer.slice(boundary + 2);
        if (frame !== null) {
          yield frame;
        }
        boundary = buffer.indexOf("\n\n");
      }
    }
  } finally {
    reader.releaseLock();
  }
}

function parseFrame(frame: string): SseFrame | null {
  let event = "message";
  const dataLines: string[] = [];
  for (const line of frame.split("\n")) {
    if (line.startsWith(":")) {
      continue; // comentário/heartbeat
    }
    if (line.startsWith("event:")) {
      event = line.slice("event:".length).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice("data:".length).trim());
    }
  }
  if (dataLines.length === 0) {
    return null;
  }
  try {
    return { event, data: JSON.parse(dataLines.join("\n")) as unknown };
  } catch {
    return null; // data não-JSON: frame descartado
  }
}
