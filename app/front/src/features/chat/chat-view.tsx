"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Bot,
  Check,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Plus,
  Send,
  Trash2,
  X,
  Zap,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { ApiError } from "@/lib/http/client";
import { streamSse } from "@/lib/sse/client";
import {
  approveApprovalRequest,
  denyApprovalRequest,
} from "@/features/approvals/approvals.api";
import {
  conversationEventsUrl,
  createConversation,
  deleteConversation,
  listConversations,
  listMessages,
  listProposals,
  renameConversation,
  sendMessage,
  sseMessageDataSchema,
  updateConversationSelection,
  type ChatProposal,
  type ConversationResponse,
  type MessageResponse,
} from "@/features/chat/chat.api";
import { listModels, type ModelResponse } from "@/features/models/models.api";
import { listAgents, type AgentResponse } from "@/features/agents/agents.api";
import { usePersistentState } from "@/hooks/use-persistent-state";
import { cn } from "cn";

/** Formata a velocidade de geração em tokens/s (pt-BR: "43,6"). */
function formatTokensPerSecond(value: number): string {
  return value.toLocaleString("pt-BR", { maximumFractionDigits: 1 });
}

/** Rótulos legíveis dos tipos de ação (lista fechada — REQ-041). */
const ACTION_LABELS: Record<string, string> = {
  criar_agendamento: "Criar agendamento",
  criar_tarefa: "Criar tarefa",
  cadastrar_site: "Cadastrar site",
  consultar_site: "Consultar site",
};

/** Rótulos legíveis dos parâmetros conhecidos das propostas. */
const PARAM_LABELS: Record<string, string> = {
  title: "Título",
  cron_expression: "Agendamento (cron)",
  instructions: "Instruções",
  timezone: "Fuso horário",
  description: "Descrição",
  priority: "Prioridade",
  due_date: "Prazo",
  name: "Nome",
  url: "URL",
  urls: "Sites",
};

/** Rótulos dos estados da proposta (aprovação pendente até expirada). */
const PROPOSAL_STATUS_LABELS: Record<string, string> = {
  PENDENTE: "Pendente",
  APROVADA: "Aprovada",
  REJEITADA: "Recusada",
  EXPIRADA: "Expirada",
};

/** Valores de parâmetro viram texto legível (objeto → JSON compacto). */
function formatParamValue(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}

/**
 * Página de chat do MVP (passo 7 — REQ-002): lista de conversas,
 * histórico, envio de mensagem e recebimento da resposta do assistente
 * via SSE.
 *
 * O banco é a fonte de verdade (plano §2.10): mensagens chegam primeiro
 * pelo GET e depois pelo stream SSE, com deduplicação por id.
 *
 * Propostas de ação (chat-que-age — REQ-040..044): cartões com
 * Aprovar/Recusar; o tailer SSE entrega as atividades de proposta
 * (``chat_proposal``/``chat_proposal_exec``, V-05) e o painel é
 * recarregado a cada atividade, sem recarregar a página.
 */
export function ChatView() {
  const router = useRouter();
  const [conversations, setConversations] = useState<ConversationResponse[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageResponse[]>([]);
  const [proposals, setProposals] = useState<ChatProposal[]>([]);
  const [decidingId, setDecidingId] = useState<string | null>(null);
  // Seleções "lembrar este domínio" por id de proposta (D-3): o painel é
  // recarregado a cada atividade SSE, mas as seleções persistem (V-05).
  const [rememberChoices, setRememberChoices] = useState<Record<string, boolean>>({});
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [renameDraft, setRenameDraft] = useState("");
  // Seleção por conversa (REQ-074/076 — plano §1.5): opções dos seletores
  // do cabeçalho (modelos + agentes) e estado de envio da seleção.
  const [models, setModels] = useState<ModelResponse[]>([]);
  const [agents, setAgents] = useState<AgentResponse[]>([]);
  const [selectionBusy, setSelectionBusy] = useState(false);
  // SDD: REQ-082, AC-100, REQ-083, AC-101 — recolhimento do painel de
  // conversas; persistido entre sessões (fallback: visível).
  const [conversationsHidden, setConversationsHidden] = usePersistentState(
    "hanna.chat.conversations.hidden",
    false,
  );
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

  // Opções dos seletores de modelo/agente do cabeçalho (REQ-074/076):
  // carregam uma vez junto das conversas; a seleção em si persiste na
  // conversa via PATCH (AC-089/091).
  useEffect(() => {
    listModels()
      .then((list) => setModels(list.items))
      .catch(() => {
        // Falha transitória: seletor fica com a opção "Padrão" apenas.
      });
    listAgents()
      .then((list) => setAgents(list.items))
      .catch(() => {
        // Falha transitória: seletor fica com "Sem agente" apenas.
      });
  }, []);

  // Mensagens da conversa selecionada + stream SSE (REQ-002).
  useEffect(() => {
    if (selectedId === null) {
      return;
    }
    const controller = new AbortController();
    let active = true;

    // Propostas de ação da conversa (chat-que-age — REQ-040): carregam
    // junto com as mensagens e são recarregadas a cada atividade entregue
    // pelo SSE (cartões sempre fiéis ao banco, sem recarregar a página).
    const refreshProposals = () => {
      listProposals(selectedId)
        .then((list) => {
          if (active) {
            setProposals(list.items);
          }
        })
        .catch(() => {
          // Falha transitória: mantém os cartões atuais.
        });
    };
    refreshProposals();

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
          if (!active) {
            continue;
          }
          if (frame.event === "activity") {
            // Atividades de proposta/execução chegam aqui (V-05): o
            // recarregamento do painel é barato e mantém os cartões
            // alinhados com o banco (fonte de verdade).
            refreshProposals();
            continue;
          }
          if (frame.event !== "message") {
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

  // Decisão humana sobre uma proposta (REQ-042): usa os endpoints vigentes
  // de aprovações; o worker executa por varredura após "Aprovar" (V-02).
  // ``remember`` ("lembrar este domínio", D-3) vale só para
  // ``consultar_site`` e vai no corpo da aprovação.
  const handleDecision = useCallback(
    async (proposal: ChatProposal, decision: "approve" | "deny") => {
      if (decidingId !== null) {
        return;
      }
      setDecidingId(proposal.id);
      try {
        const updated =
          decision === "approve"
            ? await approveApprovalRequest(
                proposal.id,
                undefined,
                proposal.action_type === "consultar_site"
                  ? (rememberChoices[proposal.id] ?? false)
                  : undefined,
              )
            : await denyApprovalRequest(proposal.id);
        setProposals((current) =>
          current.map((item) =>
            item.id === proposal.id
              ? { ...item, status: updated.status, decided_at: updated.decided_at }
              : item,
          ),
        );
        setError(null);
      } catch (err: unknown) {
        setError(
          err instanceof ApiError
            ? `Falha ao registrar a decisão: ${err.detail}`
            : "Falha ao registrar a decisão.",
        );
      } finally {
        setDecidingId(null);
      }
    },
    [decidingId, rememberChoices],
  );

  const selected = conversations.find((conversation) => conversation.id === selectedId);
  const headerTitle =
    selected === undefined || selected.title === "" ? "Chat" : selected.title;

  /**
   * Aplica a seleção (modelo ou agente) no cabeçalho da conversa ativa
   * (REQ-074/076): PATCH parcial na conversa; ``""`` limpa a seleção
   * (modelo volta ao padrão — REQ-075; agente remove a persona — REQ-077).
   */
  const handleSelectionChange = useCallback(
    async (field: "model_id" | "agent_id", value: string) => {
      if (selectedId === null || selectionBusy) {
        return;
      }
      setSelectionBusy(true);
      try {
        const updated = await updateConversationSelection(selectedId, {
          [field]: value === "" ? null : value,
        });
        setConversations((current) =>
          current.map((item) => (item.id === updated.id ? updated : item)),
        );
        setError(null);
      } catch (err: unknown) {
        setError(
          err instanceof ApiError
            ? `Não foi possível salvar a seleção: ${err.detail}`
            : "Não foi possível salvar a seleção.",
        );
      } finally {
        setSelectionBusy(false);
      }
    },
    [selectedId, selectionBusy],
  );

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
      {!conversationsHidden && (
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
      )}

      <section className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex shrink-0 items-center gap-2 border-b px-4 py-3">
          {/* SDD: REQ-082, AC-100 — toggle do painel de conversas. */}
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            aria-label={
              conversationsHidden
                ? "Mostrar lista de conversas"
                : "Ocultar lista de conversas"
            }
            aria-expanded={!conversationsHidden}
            onClick={() => setConversationsHidden(!conversationsHidden)}
          >
            {conversationsHidden ? (
              <PanelLeftOpen className="size-4" aria-hidden="true" />
            ) : (
              <PanelLeftClose className="size-4" aria-hidden="true" />
            )}
          </Button>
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
          {/* Seleção por conversa (REQ-074/076 — plano §1.5): modelo e
              agente/persona persistem via PATCH e sobrevivem a reload. */}
          {selected !== undefined && !renaming && (
            <div className="ml-auto flex shrink-0 items-center gap-2">
              <label className="flex items-center gap-1.5 text-xs text-muted-foreground">
                Modelo
                <Select
                  aria-label="Modelo da conversa"
                  className="h-7 w-36 text-xs"
                  value={selected.model_id ?? ""}
                  disabled={selectionBusy}
                  onChange={(event) =>
                    void handleSelectionChange("model_id", event.target.value)
                  }
                >
                  <option value="">Padrão</option>
                  {models.map((model) => (
                    <option key={model.id} value={model.id}>
                      {model.display_name}
                    </option>
                  ))}
                </Select>
              </label>
              <label className="flex items-center gap-1.5 text-xs text-muted-foreground">
                Agente
                <Select
                  aria-label="Agente da conversa"
                  className="h-7 w-36 text-xs"
                  value={selected.agent_id ?? ""}
                  disabled={selectionBusy}
                  onChange={(event) =>
                    void handleSelectionChange("agent_id", event.target.value)
                  }
                >
                  <option value="">Sem agente</option>
                  {agents.map((agent) => (
                    <option key={agent.id} value={agent.id}>
                      {agent.name}
                    </option>
                  ))}
                </Select>
              </label>
            </div>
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

        {/* Propostas de ação (chat-que-age — REQ-040/AC-056): cartões com
            tipo, parâmetros legíveis, justificativa e ações Aprovar/Recusar
            enquanto pendentes. Acessibilidade: contraste AA, foco de
            teclado visível (anéis padrão do Button) e sem animações. */}
        {proposals.length > 0 && (
          <section
            aria-label="Propostas de ação"
            className="shrink-0 space-y-2 border-t bg-muted/30 px-4 py-3"
          >
            <h2 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
              Propostas de ação
            </h2>
            {proposals.map((proposal) => (
              <article
                key={proposal.id}
                className="rounded-xl border bg-background p-3 shadow-sm"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium">
                    {ACTION_LABELS[proposal.action_type] ?? proposal.action_type}
                  </span>
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 text-xs font-medium",
                      proposal.status === "PENDENTE" &&
                        "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-100",
                      proposal.status === "APROVADA" &&
                        "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-100",
                      (proposal.status === "REJEITADA" ||
                        proposal.status === "EXPIRADA") &&
                        "bg-muted text-muted-foreground",
                    )}
                  >
                    {PROPOSAL_STATUS_LABELS[proposal.status] ?? proposal.status}
                  </span>
                </div>
                <dl className="mt-2 space-y-1 text-xs">
                  {Object.entries(proposal.params).map(([key, value]) => (
                    <div key={key} className="flex gap-2">
                      <dt className="w-32 shrink-0 text-muted-foreground">
                        {PARAM_LABELS[key] ?? key}
                      </dt>
                      <dd className="min-w-0 break-words">{formatParamValue(value)}</dd>
                    </div>
                  ))}
                </dl>
                {proposal.justification !== "" && (
                  <p className="mt-2 text-xs text-muted-foreground italic">
                    {proposal.justification}
                  </p>
                )}
                {proposal.status === "PENDENTE" && (
                  <div className="mt-3 space-y-2">
                    {proposal.action_type === "consultar_site" && (
                      // D-3 — consulta-web-agente: ao aprovar, o(s) domínio(s)
                      // podem ser lembrados na allowlist. A seleção persiste
                      // entre recargas do painel via SSE (V-05).
                      <div className="flex items-center gap-2">
                        <input
                          id={`remember-${proposal.id}`}
                          type="checkbox"
                          className="size-3.5 accent-foreground"
                          checked={rememberChoices[proposal.id] ?? false}
                          onChange={(event) =>
                            setRememberChoices((current) => ({
                              ...current,
                              [proposal.id]: event.target.checked,
                            }))
                          }
                          disabled={decidingId !== null}
                        />
                        <label
                          htmlFor={`remember-${proposal.id}`}
                          className="text-xs text-muted-foreground select-none"
                        >
                          Lembrar este(s) domínio(s) na allowlist
                        </label>
                      </div>
                    )}
                    <div className="flex gap-2">
                      <Button
                        size="xs"
                        disabled={decidingId !== null}
                        onClick={() => void handleDecision(proposal, "approve")}
                      >
                        <Check aria-hidden="true" />
                        Aprovar
                      </Button>
                      <Button
                        size="xs"
                        variant="outline"
                        disabled={decidingId !== null}
                        onClick={() => void handleDecision(proposal, "deny")}
                      >
                        <X aria-hidden="true" />
                        Recusar
                      </Button>
                    </div>
                  </div>
                )}
              </article>
            ))}
          </section>
        )}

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
