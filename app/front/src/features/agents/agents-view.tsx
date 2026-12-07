"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Bot, Play, Plus, Trash2 } from "lucide-react";

import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createAgent,
  deleteAgent,
  getAgentRun,
  listAgents,
  startAgentRun,
  type AgentResponse,
  type AgentRunResponse,
} from "@/features/agents/agents.api";
import { ApiError } from "@/lib/http/client";
import { cn } from "cn";

/** Estados finais de execução (não precisam mais de polling). */
const FINAL_RUN_STATUSES = new Set(["SUCCEEDED", "FAILED", "CANCELLED"]);

/** Rótulos de estado da execução (pt-BR). */
const RUN_STATUS_LABEL: Record<string, string> = {
  QUEUED: "Na fila",
  RUNNING: "Executando…",
  SUCCEEDED: "Concluída",
  FAILED: "Falhou",
  CANCELLED: "Cancelada",
};

/** Cores por estado (Aurora Ink: tons semânticos suaves). */
const RUN_STATUS_CLASS: Record<string, string> = {
  QUEUED: "bg-muted text-muted-foreground",
  RUNNING: "bg-blue-500/15 text-blue-600 dark:text-blue-400",
  SUCCEEDED: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400",
  FAILED: "bg-destructive/10 text-destructive",
  CANCELLED: "bg-muted text-muted-foreground",
};

/** Intervalo de acompanhamento do estado da execução (ms). */
const RUN_POLL_INTERVAL_MS = 1200;

/**
 * Gestão de agentes (REQ-007/AC-007): cadastro reutilizável com
 * especialidade, instruções e configurações; execução individual.
 */
export function AgentsView() {
  const router = useRouter();
  const [agents, setAgents] = useState<AgentResponse[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [name, setName] = useState("");
  const [specialty, setSpecialty] = useState("");
  const [instructions, setInstructions] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [startingId, setStartingId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  /** Última execução disparada por agente (acompanhamento — REQ-008). */
  const [runs, setRuns] = useState<Record<string, AgentRunResponse>>({});
  /** Tarefa digitada pelo usuário para cada agente. */
  const [tasks, setTasks] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    try {
      const response = await listAgents();
      setAgents(response.items);
      setError(null);
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError("Não foi possível carregar os agentes.");
    }
  }, [router]);

  useEffect(() => {
    let active = true;
    listAgents()
      .then((response) => {
        if (active) {
          setAgents(response.items);
          setError(null);
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!active) {
          return;
        }
        if (err instanceof ApiError && err.status === 401) {
          router.replace("/login");
          return;
        }
        setLoading(false);
        setError("Não foi possível carregar os agentes.");
      });
    return () => {
      active = false;
    };
  }, [router]);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = name.trim();
    if (trimmed === "" || submitting) {
      return;
    }
    setSubmitting(true);
    try {
      await createAgent({
        name: trimmed,
        specialty: specialty.trim(),
        instructions: instructions.trim(),
        settings: {},
      });
      setName("");
      setSpecialty("");
      setInstructions("");
      await load();
    } catch {
      setError("Não foi possível criar o agente.");
    } finally {
      setSubmitting(false);
    }
  }

  /**
   * Acompanha o estado de uma execução até um estado final (REQ-008):
   * polling leve do backend, atualizando o badge/resultado do agente.
   */
  async function pollRun(run: AgentRunResponse): Promise<void> {
    if (FINAL_RUN_STATUSES.has(run.status)) {
      return;
    }
    try {
      const updated = await getAgentRun(run.id);
      setRuns((current) => ({ ...current, [updated.agent_id]: updated }));
      if (!FINAL_RUN_STATUSES.has(updated.status)) {
        setTimeout(() => void pollRun(updated), RUN_POLL_INTERVAL_MS);
      }
    } catch {
      // Falha transitória de polling: mantém o último estado exibido.
    }
  }

  async function handleDelete(agent: AgentResponse) {
    const confirmed = window.confirm(
      `Excluir o agente "${agent.name}"? As execuções dele também serão removidas.`,
    );
    if (!confirmed) {
      return;
    }
    setDeletingId(agent.id);
    try {
      await deleteAgent(agent.id);
      setAgents((current) => current.filter((item) => item.id !== agent.id));
      setRuns((current) => {
        const next = { ...current };
        delete next[agent.id];
        return next;
      });
      setTasks((current) => {
        const next = { ...current };
        delete next[agent.id];
        return next;
      });
      setError(null);
    } catch {
      setError("Não foi possível excluir o agente.");
    } finally {
      setDeletingId(null);
    }
  }

  async function handleRun(agentId: string) {
    setStartingId(agentId);
    try {
      const task = (tasks[agentId] ?? "").trim();
      const run = await startAgentRun(agentId, task === "" ? {} : { input: task });
      setRuns((current) => ({ ...current, [agentId]: run }));
      setError(null);
      void pollRun(run);
    } catch {
      setError("Não foi possível iniciar a execução.");
    } finally {
      setStartingId(null);
    }
  }

  return (
    <div className="mx-auto w-full max-w-4xl flex-1 space-y-5 p-4 md:p-6">
      <PageHeader
        title="Agentes"
        description="Agentes reutilizáveis com especialidade e instruções próprias, executados sob demanda."
      />

      {error !== null && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}

      <Card className="gap-0 py-0">
        <form
          onSubmit={handleSubmit}
          aria-label="Novo agente"
          className="flex flex-wrap items-end gap-3 p-4"
        >
          <div className="flex w-56 flex-col gap-1.5">
            <Label htmlFor="agent-name">Nome</Label>
            <Input
              id="agent-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Ex.: Analista de dados"
            />
          </div>
          <div className="flex w-56 flex-col gap-1.5">
            <Label htmlFor="agent-specialty">Especialidade</Label>
            <Input
              id="agent-specialty"
              value={specialty}
              onChange={(event) => setSpecialty(event.target.value)}
            />
          </div>
          <div className="flex min-w-64 flex-1 flex-col gap-1.5">
            <Label htmlFor="agent-instructions">Instruções</Label>
            <Input
              id="agent-instructions"
              value={instructions}
              onChange={(event) => setInstructions(event.target.value)}
              placeholder="Orientações para a execução"
            />
          </div>
          <Button type="submit" disabled={submitting}>
            <Plus aria-hidden="true" />
            Criar agente
          </Button>
        </form>
      </Card>

      <ul className="space-y-2" aria-label="Lista de agentes">
        {loading ? (
          <li aria-hidden="true">
            <Skeleton className="h-16" />
          </li>
        ) : agents.length === 0 ? (
          <li>
            <EmptyState
              icon={Bot}
              title="Nenhum agente cadastrado"
              description="Crie um agente com especialidade e instruções para executá-lo sempre que precisar."
            />
          </li>
        ) : (
          agents.map((agent) => {
            const run = runs[agent.id];
            return (
              <li key={agent.id}>
                <Card size="sm">
                  <CardContent className="flex flex-col gap-2.5">
                    <div className="flex items-center gap-3">
                      <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-linear-to-br from-violet-500 to-fuchsia-500 text-white shadow-sm shadow-violet-500/25">
                        <Bot className="size-4" aria-hidden="true" />
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="truncate font-medium">{agent.name}</p>
                        <p className="truncate text-xs text-muted-foreground">
                          {agent.specialty === ""
                            ? "sem especialidade"
                            : agent.specialty}
                        </p>
                      </div>
                      <Button
                        variant="outline"
                        size="xs"
                        disabled={startingId === agent.id}
                        onClick={() => void handleRun(agent.id)}
                      >
                        <Play aria-hidden="true" />
                        Executar
                      </Button>
                      <Button
                        variant="outline"
                        size="xs"
                        aria-label={`Excluir ${agent.name}`}
                        disabled={deletingId === agent.id}
                        onClick={() => void handleDelete(agent)}
                        className="border-destructive/30 text-destructive hover:bg-destructive/10 hover:text-destructive"
                      >
                        <Trash2 aria-hidden="true" />
                        Excluir
                      </Button>
                    </div>
                    <Input
                      aria-label={`Tarefa para ${agent.name}`}
                      placeholder="O que o agente deve fazer? (ex.: Resuma o texto abaixo em 3 pontos)"
                      value={tasks[agent.id] ?? ""}
                      onChange={(event) =>
                        setTasks((current) => ({
                          ...current,
                          [agent.id]: event.target.value,
                        }))
                      }
                      className="h-8 text-sm"
                    />
                    {run !== undefined && (
                      <div className="flex flex-col gap-1">
                        <span
                          className={cn(
                            "inline-flex w-fit items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium",
                            RUN_STATUS_CLASS[run.status] ??
                              "bg-muted text-muted-foreground",
                          )}
                        >
                          {run.status === "RUNNING" && (
                            <span
                              className="size-1.5 animate-pulse rounded-full bg-current"
                              aria-hidden="true"
                            />
                          )}
                          {RUN_STATUS_LABEL[run.status] ?? run.status}
                        </span>
                        {run.status === "SUCCEEDED" &&
                          typeof run.result?.["content"] === "string" && (
                            <p className="rounded-lg bg-muted/60 px-2.5 py-1.5 text-sm whitespace-pre-wrap">
                              {run.result["content"]}
                            </p>
                          )}
                        {run.error !== null && (
                          <p className="text-xs text-destructive">{run.error}</p>
                        )}
                      </div>
                    )}
                  </CardContent>
                </Card>
              </li>
            );
          })
        )}
      </ul>
    </div>
  );
}
