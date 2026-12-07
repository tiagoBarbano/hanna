"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Bot, MessageSquare, Pencil, Plus, Send, Trash2, Zap } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ApiError } from "@/lib/http/client";
import { streamSse } from "@/lib/sse/client";
import {
  conversationEventsUrl,
  createConversation,
  deleteConversation,
  listConversations,
  listMessages,
  renameConversation,
  sendMessage,
  sseMessageDataSchema,
  type ConversationResponse,
  type MessageResponse,
} from "@/features/chat/chat.api";
import { cn } from "cn";

/** Formata a velocidade de geração em tokens/s (pt-BR: "43,6"). */
function formatTokensPerSecond(value: number): string {
  return value.toLocaleString("pt-BR", { maximumFractionDigits: 1 });
}

/**
 * Página de chat do MVP (passo 7 — REQ-002): lista de conversas,
 * histórico, envio de mensagem e recebimento da resposta do assistente
 * via SSE.
 *
 * O banco é a fonte de verdade (plano §2.10): mensagens chegam primeiro
 * pelo GET e depois pelo stream SSE, com deduplicação por id.
 */
export function ChatView() {
  const router = useRouter();
  const [conversations, setConversations] = useState<ConversationResponse[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageResponse[]>([]);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [renameDraft, setRenameDraft] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  // Carrega as conversas do usuário; sem sessão → login (RNF-001).
  useEffect(() => {
    let active = true;
    listConversations()
      .then((list) => {
        if (!active) {
          return;
        }
        setConversations(list.items);
        setSelectedId((current) => current ?? list.items[0]?.id ?? null);
      })
      .catch((err: unknown) => {
        if (!active) {
          return;
        }
        if (err instanceof ApiError && err.status === 401) {
          router.replace("/login");
          return;
        }
        setError("Não foi possível carregar as conversas.");
      });
    return () => {
      active = false;
    };
  }, [router]);

  // Mensagens da conversa selecionada + stream SSE (REQ-002).
  useEffect(() => {
    if (selectedId === null) {
      return;
    }
    const controller = new AbortController();
    let active = true;

    listMessages(selectedId)
      .then((list) => {
        if (active) {
          setMessages((current) => {
            // O banco é a fonte de verdade, mas o stream SSE pode entregar
            // um turno antes deste GET resolver (dedup por id, plano §2.10):
            // preserva mensagens já recebidas DA MESMA conversa que ainda
            // não estão na lista (mensagens de outras conversas são descartadas).
            const serverIds = new Set(list.items.map((m) => m.id));
            const fromStream = current.filter(
              (m) => m.conversation_id === selectedId && !serverIds.has(m.id),
            );
            return [...list.items, ...fromStream];
          });
        }
      })
      .catch(() => {
        if (active) {
          setError("Não foi possível carregar as mensagens.");
        }
      });

    const consumeStream = async () => {
      try {
        for await (const frame of streamSse(conversationEventsUrl(selectedId), {
          signal: controller.signal,
        })) {
          if (!active || frame.event !== "message") {
            continue;
          }
          const parsed = sseMessageDataSchema.safeParse(frame.data);
          if (!parsed.success) {
            continue;
          }
          const incoming = parsed.data;
          setMessages((current) =>
            current.some(
              (message) =>
                message.id === incoming.id && message.conversation_id === selectedId,
            )
              ? current
              : [...current, { ...incoming, conversation_id: selectedId }],
          );
        }
      } catch {
        // Abort ao desmontar/trocar de conversa não é erro para o usuário.
      }
    };
    void consumeStream();
    return () => {
      active = false;
      controller.abort();
    };
  }, [selectedId]);

  // Mantém a visão ancorada na mensagem mais recente.
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleNewConversation = useCallback(async () => {
    try {
      const conversation = await createConversation("");
      setConversations((current) => [conversation, ...current]);
      setRenaming(false);
      setSelectedId(conversation.id);
      setError(null);
    } catch {
      setError("Não foi possível criar a conversa.");
    }
  }, []);

  const handleDeleteConversation = useCallback(
    async (conversation: ConversationResponse) => {
      const title =
        conversation.title === "" ? "Conversa sem título" : conversation.title;
      const confirmed = window.confirm(
        `Excluir "${title}"? As mensagens desta conversa serão apagadas.`,
      );
      if (!confirmed) {
        return;
      }
      try {
        await deleteConversation(conversation.id);
        const next = conversations.filter(
          (candidate) => candidate.id !== conversation.id,
        );
        setConversations(next);
        if (selectedId === conversation.id) {
          // Encerra o SSE da conversa excluída e seleciona a seguinte.
          setSelectedId(next[0]?.id ?? null);
          setMessages([]);
        }
        setError(null);
      } catch {
        setError("Não foi possível excluir a conversa.");
      }
    },
    [conversations, selectedId],
  );

  const handleSend = useCallback(async () => {
    const content = draft.trim();
    if (selectedId === null || content === "" || sending) {
      return;
    }
    setSending(true);
    try {
      const message = await sendMessage(selectedId, content);
      setMessages((current) =>
        current.some((existing) => existing.id === message.id)
          ? current
          : [...current, message],
      );
      setDraft("");
      setError(null);
      // Primeira mensagem em conversa sem título: o backend gerou um título
      // automático — atualiza a lista para exibi-lo.
      const current = conversations.find((item) => item.id === selectedId);
      if (current !== undefined && current.title === "") {
        listConversations()
          .then((list) => setConversations(list.items))
          .catch(() => {
            // Falha ao atualizar a lista não impede o envio.
          });
      }
    } catch (err: unknown) {
      setError(
        err instanceof ApiError
          ? `Falha ao enviar mensagem: ${err.detail}`
          : "Falha ao enviar mensagem.",
      );
    } finally {
      setSending(false);
    }
  }, [draft, selectedId, sending, conversations]);

  const selected = conversations.find((conversation) => conversation.id === selectedId);
  const headerTitle =
    selected === undefined || selected.title === "" ? "Chat" : selected.title;

  const startRename = useCallback(() => {
    if (selected === undefined) {
      return;
    }
    setRenameDraft(selected.title === "" ? "" : selected.title);
    setRenaming(true);
  }, [selected]);

  const submitRename = useCallback(async () => {
    if (selectedId === null) {
      return;
    }
    const title = renameDraft.trim();
    if (title === "" || title.length > 300) {
      setError("O título deve ter entre 1 e 300 caracteres.");
      return;
    }
    try {
      const updated = await renameConversation(selectedId, title);
      setConversations((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setRenaming(false);
      setError(null);
    } catch {
      setError("Não foi possível renomear a conversa.");
    }
  }, [renameDraft, selectedId]);

  return (
    <div className="flex h-full min-h-0 flex-col md:flex-row">
      <aside className="flex max-h-44 shrink-0 flex-col border-b bg-muted/30 md:max-h-none md:w-64 md:border-r md:border-b-0">
        <div className="flex items-center justify-between border-b p-2.5 md:p-3">
          <span className="text-sm font-semibold">Conversas</span>
          <Button size="xs" onClick={handleNewConversation}>
            <Plus aria-hidden="true" />
            Nova
          </Button>
        </div>
        <nav
          aria-label="Lista de conversas"
          className="flex-1 space-y-0.5 overflow-y-auto p-1.5"
        >
          {conversations.map((conversation) => {
            const conversationTitle =
              conversation.title === "" ? "Conversa sem título" : conversation.title;
            return (
              <div key={conversation.id} className="group relative flex items-center">
                <button
                  type="button"
                  onClick={() => {
                    setRenaming(false);
                    setSelectedId(conversation.id);
                  }}
                  className={cn(
                    "flex w-full items-center gap-2 rounded-lg py-2 pr-9 pl-2.5 text-left text-sm transition-colors",
                    conversation.id === selectedId
                      ? "bg-accent font-medium text-accent-foreground"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground",
                  )}
                >
                  <MessageSquare className="size-3.5 shrink-0" aria-hidden="true" />
                  <span className="truncate">{conversationTitle}</span>
                </button>
                <button
                  type="button"
                  aria-label={`Excluir ${conversationTitle}`}
                  onClick={() => {
                    void handleDeleteConversation(conversation);
                  }}
                  className="absolute right-1.5 rounded-md p-1.5 text-muted-foreground opacity-0 transition-[opacity,color,background-color] group-hover:opacity-100 hover:bg-destructive/10 hover:text-destructive focus-visible:opacity-100 focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <Trash2 className="size-3.5" aria-hidden="true" />
                </button>
              </div>
            );
          })}
        </nav>
      </aside>

      <section className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex shrink-0 items-center gap-2 border-b px-4 py-3">
          <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
            <Bot className="size-4" aria-hidden="true" />
          </span>
          <h1 className="truncate text-sm font-semibold">{headerTitle}</h1>
          {selected !== undefined && !renaming && (
            <button
              type="button"
              aria-label="Renomear conversa"
              onClick={startRename}
              className="shrink-0 rounded-md p-1 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
            >
              <Pencil className="size-3.5" aria-hidden="true" />
            </button>
          )}
          {renaming && (
            <form
              className="flex min-w-0 flex-1 items-center gap-1.5"
              onSubmit={(event) => {
                event.preventDefault();
                void submitRename();
              }}
            >
              <Input
                value={renameDraft}
                onChange={(event) => setRenameDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Escape") {
                    setRenaming(false);
                  }
                }}
                aria-label="Título da conversa"
                maxLength={300}
                autoFocus
                className="h-7 text-sm"
              />
              <Button size="xs" type="submit">
                Salvar
              </Button>
              <Button
                size="xs"
                type="button"
                variant="ghost"
                onClick={() => setRenaming(false)}
              >
                Cancelar
              </Button>
            </form>
          )}
        </header>

        <div
          role="log"
          aria-label="Mensagens da conversa"
          className="flex-1 overflow-y-auto"
        >
          <div className="flex min-h-full flex-col p-4">
            {messages.length === 0 ? (
              <div className="flex flex-1 flex-col items-center justify-center gap-2 text-center">
                <span className="flex size-12 items-center justify-center rounded-full bg-linear-to-br from-violet-500 to-fuchsia-500 text-white shadow-md shadow-violet-500/25">
                  <Bot className="size-5" aria-hidden="true" />
                </span>
                <p className="text-sm font-medium">Comece a conversa</p>
                <p className="max-w-xs text-xs text-muted-foreground">
                  Envie uma mensagem — a HANNA responde usando apenas os recursos da sua
                  máquina.
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                {messages.map((message) => (
                  <div
                    key={message.id}
                    className={cn(
                      "flex",
                      message.role === "user" ? "justify-end" : "justify-start",
                    )}
                  >
                    {message.role === "assistant" && (
                      <span className="mt-auto mr-2 flex size-6 shrink-0 items-center justify-center rounded-full bg-linear-to-br from-violet-500 to-fuchsia-500 text-white">
                        <Bot className="size-3" aria-hidden="true" />
                      </span>
                    )}
                    <div
                      className={cn(
                        "flex max-w-[75%] flex-col",
                        message.role === "user" && "items-end",
                      )}
                    >
                      <div
                        className={cn(
                          "rounded-2xl px-3.5 py-2 text-sm whitespace-pre-wrap",
                          message.role === "user"
                            ? "rounded-br-md bg-primary text-primary-foreground shadow-sm"
                            : "rounded-bl-md bg-muted text-foreground",
                        )}
                      >
                        {message.content}
                      </div>
                      {message.role === "assistant" &&
                        message.metrics?.tokens_per_second != null && (
                          <p
                            className="mt-1 flex items-center gap-1 text-xs text-muted-foreground"
                            title={
                              message.metrics.completion_tokens != null
                                ? `${message.metrics.completion_tokens} tokens gerados`
                                : undefined
                            }
                          >
                            <Zap className="size-3" aria-hidden="true" />
                            {formatTokensPerSecond(
                              message.metrics.tokens_per_second,
                            )}{" "}
                            tokens/s
                          </p>
                        )}
                    </div>
                  </div>
                ))}
              </div>
            )}
            <div ref={bottomRef} />
          </div>
        </div>

        {error !== null && (
          <p role="alert" className="px-4 pb-2 text-sm text-destructive">
            {error}
          </p>
        )}

        <form
          className="flex shrink-0 gap-2 border-t p-3"
          onSubmit={(event) => {
            event.preventDefault();
            void handleSend();
          }}
        >
          <Input
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder={
              selectedId === null ? "Selecione ou crie uma conversa" : "Mensagem…"
            }
            disabled={selectedId === null || sending}
            className="rounded-full"
          />
          <Button
            type="submit"
            disabled={selectedId === null || sending}
            className="gap-1.5 rounded-full"
          >
            <Send aria-hidden="true" />
            Enviar
          </Button>
        </form>
      </section>
    </div>
  );
}
