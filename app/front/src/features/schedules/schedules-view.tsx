"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  CalendarClock,
  ChevronDown,
  ChevronRight,
  Pause,
  Pencil,
  Plus,
  X,
} from "lucide-react";

import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  listExternalSites,
  type ExternalSiteResponse,
} from "@/features/external-sites/external-sites.api";
import {
  cancelSchedule,
  cancelScheduleRun,
  createSchedule,
  listScheduleRuns,
  listSchedules,
  pauseSchedule,
  updateSchedule,
  type ScheduleResponse,
  type ScheduleRunResponse,
} from "@/features/schedules/schedules.api";
import { ApiError } from "@/lib/http/client";

/** Rótulos amigáveis dos provedores externos declaráveis. */
const EXTERNAL_PROVIDER_LABELS: Record<string, string> = {
  coingecko: "CoinGecko",
  site: "Site permitido",
};

/** Rótulos dos estados do agendamento (plano §2.6). */
const STATUS_LABEL: Record<ScheduleResponse["status"], string> = {
  ATIVO: "Ativo",
  PAUSADO: "Pausado",
  CANCELADO: "Cancelado",
};

const STATUS_BADGE_VARIANT: Record<
  ScheduleResponse["status"],
  "secondary" | "info" | "success" | "outline"
> = {
  ATIVO: "success",
  PAUSADO: "secondary",
  CANCELADO: "outline",
};

const RUN_STATUS_LABEL: Record<ScheduleRunResponse["status"], string> = {
  PENDENTE: "Pendente",
  EM_ANDAMENTO: "Em andamento",
  CONCLUIDA: "Concluída",
  FALHOU: "Falhou",
  CANCELADA: "Cancelada",
};

const RUN_BADGE_VARIANT: Record<
  ScheduleRunResponse["status"],
  "secondary" | "info" | "success" | "outline" | "destructive"
> = {
  PENDENTE: "secondary",
  EM_ANDAMENTO: "info",
  CONCLUIDA: "success",
  FALHOU: "destructive",
  CANCELADA: "outline",
};

/** Expressão cron válida no formato de 5 campos (validação complementar;
 *  a fonte normativa é o croniter no backend — plano §5.1). */
const CRON_PATTERN = /^\S+(\s+\S+){4}$/;

/** Intervalo do polling leve da listagem (decisão da Analysis 6.E). */
const POLL_INTERVAL_MS = 30_000;

/** Formata instantes ISO para exibição (fuso local do usuário). */
function formatInstant(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleString("pt-BR", {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
}

/**
 * Agendamentos de tarefas (REQ-016..021): criar rotina com cron + timezone,
 * acompanhar próxima execução e histórico, pausar/cancelar e declarar acesso
 * externo opt-in por agendamento (AC-028/AC-029).
 */
export function SchedulesView() {
  const router = useRouter();
  const [schedules, setSchedules] = useState<ScheduleResponse[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [runs, setRuns] = useState<ScheduleRunResponse[]>([]);
  const [runsLoading, setRunsLoading] = useState(false);

  // Formulário de criação/edição (V-01: edição recalcula `next_run_at`).
  const [editingId, setEditingId] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [instructions, setInstructions] = useState("");
  const [cronExpression, setCronExpression] = useState("0 9 * * *");
  const [timezone, setTimezone] = useState("");
  const [externalProvider, setExternalProvider] = useState<string>("");
  // Site permitido selecionado (provider "site").
  // SDD: REQ-025, REQ-026 (provider "site" — sites-permitidos, V012).
  const [externalSiteId, setExternalSiteId] = useState<string>("");
  const [externalSites, setExternalSites] = useState<ExternalSiteResponse[]>([]);
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    try {
      const response = await listSchedules();
      setSchedules(response.items);
      setError(null);
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError("Não foi possível carregar os agendamentos.");
    }
  }, [router]);

  useEffect(() => {
    let active = true;
    listSchedules()
      .then((response) => {
        if (active) {
          setSchedules(response.items);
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
        setError("Não foi possível carregar os agendamentos.");
      });
    return () => {
      active = false;
    };
  }, [router]);

  // Polling leve da listagem (estados de execução mudam no worker).
  useEffect(() => {
    const timer = setInterval(() => void load(), POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [load]);

  // Carrega a allowlist sob demanda (provider "site" selecionado).
  useEffect(() => {
    if (externalProvider !== "site" || externalSites.length > 0) {
      return;
    }
    let active = true;
    listExternalSites()
      .then((response) => {
        if (active) {
          setExternalSites(response.items);
        }
      })
      .catch(() => {
        // Falha de carga: o seletor fica vazio com dica de cadastro.
      });
    return () => {
      active = false;
    };
  }, [externalProvider, externalSites.length]);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedTitle = title.trim();
    if (trimmedTitle === "" || submitting) {
      return;
    }
    if (!CRON_PATTERN.test(cronExpression.trim())) {
      setError("Verifique o cron e o timezone informados.");
      return;
    }
    setSubmitting(true);
    try {
      const external =
        externalProvider === "" ? null : (externalProvider as "coingecko" | "site");
      // Provider "site" exige site_id da allowlist (REQ-026; o backend
      // revalida e responde 422 `invalid_external_config` se inválido).
      const externalConfig = external === "site" ? { site_id: externalSiteId } : null;
      if (external === "site" && externalSiteId === "") {
        setSubmitting(false);
        setError("Selecione um site permitido da allowlist.");
        return;
      }
      if (editingId !== null) {
        // Edição (V-01): o backend recalcula `next_run_at`.
        await updateSchedule(editingId, {
          title: trimmedTitle,
          instructions: instructions.trim(),
          cron_expression: cronExpression.trim(),
          timezone: timezone.trim() === "" ? null : timezone.trim(),
          external_provider: external,
          external_config: externalConfig,
        });
      } else {
        await createSchedule({
          title: trimmedTitle,
          instructions: instructions.trim(),
          task_kind: "analise_local",
          cron_expression: cronExpression.trim(),
          timezone: timezone.trim() === "" ? null : timezone.trim(),
          external_provider: external,
          external_config: externalConfig,
        });
      }
      resetForm();
      await load();
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 422) {
        // REQ-026: `invalid_external_config` (site ausente/inválido) tem
        // mensagem própria; demais casos permanecem com a dica de cron.
        setError(
          err.code === "invalid_external_config"
            ? "O site permitido informado é inválido ou não está na sua allowlist."
            : "Verifique o cron e o timezone informados.",
        );
        return;
      }
      if (err instanceof ApiError && err.status === 409) {
        setError("Conflito de estado: a alteração não foi aplicada.");
        return;
      }
      setError(
        editingId !== null
          ? "Não foi possível alterar o agendamento."
          : "Não foi possível criar o agendamento.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  function resetForm() {
    setEditingId(null);
    setTitle("");
    setInstructions("");
    setCronExpression("0 9 * * *");
    setTimezone("");
    setExternalProvider("");
    setExternalSiteId("");
  }

  function startEdit(schedule: ScheduleResponse) {
    setEditingId(schedule.id);
    setTitle(schedule.title);
    setInstructions(schedule.instructions);
    setCronExpression(schedule.cron_expression);
    setTimezone(schedule.timezone);
    setExternalProvider(schedule.external_provider ?? "");
    // Retoma o site selecionado quando o provider é "site" (REQ-026).
    const config = schedule.external_config;
    setExternalSiteId(
      schedule.external_provider === "site" && typeof config["site_id"] === "string"
        ? config["site_id"]
        : "",
    );
    setError(null);
  }

  async function handlePause(schedule: ScheduleResponse) {
    try {
      await pauseSchedule(schedule.id);
      await load();
    } catch {
      setError("Não foi possível pausar o agendamento.");
    }
  }

  async function handleCancel(schedule: ScheduleResponse) {
    try {
      await cancelSchedule(schedule.id);
      await load();
    } catch {
      setError("Não foi possível cancelar o agendamento.");
    }
  }

  async function toggleHistory(scheduleId: string) {
    if (expandedId === scheduleId) {
      setExpandedId(null);
      setRuns([]);
      return;
    }
    setExpandedId(scheduleId);
    setRunsLoading(true);
    try {
      const response = await listScheduleRuns(scheduleId, { limit: 20 });
      setRuns(response.items);
    } catch {
      setError("Não foi possível carregar o histórico de execuções.");
    } finally {
      setRunsLoading(false);
    }
  }

  async function handleCancelRun(run: ScheduleRunResponse) {
    try {
      await cancelScheduleRun(run.id);
      await toggleHistory(expandedId ?? "");
    } catch {
      setError("Não foi possível cancelar a execução.");
    }
  }

  return (
    <div className="mx-auto w-full max-w-4xl flex-1 space-y-5 p-4 md:p-6">
      <PageHeader
        title="Agendamentos"
        description="Rotinas recorrentes criadas por você, executadas localmente com histórico e notificações in-app."
      />

      {error !== null && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}

      <Card className="gap-0 py-0">
        <form
          onSubmit={handleSubmit}
          aria-label={editingId === null ? "Novo agendamento" : "Editar agendamento"}
          className="flex flex-wrap items-end gap-3 p-4"
        >
          <div className="flex min-w-56 flex-1 flex-col gap-1.5">
            <Label htmlFor="schedule-title">Título</Label>
            <Input
              id="schedule-title"
              name="title"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="Ex.: Resumo da manhã"
            />
          </div>
          <div className="flex w-44 flex-col gap-1.5">
            <Label htmlFor="schedule-cron">Cron</Label>
            <Input
              id="schedule-cron"
              name="cron"
              value={cronExpression}
              onChange={(event) => setCronExpression(event.target.value)}
              placeholder="0 9 * * *"
            />
          </div>
          <div className="flex w-48 flex-col gap-1.5">
            <Label htmlFor="schedule-timezone">Timezone (IANA)</Label>
            <Input
              id="schedule-timezone"
              name="timezone"
              value={timezone}
              onChange={(event) => setTimezone(event.target.value)}
              placeholder="America/Sao_Paulo"
            />
          </div>
          <div className="flex w-40 flex-col gap-1.5">
            <Label htmlFor="schedule-external">Acesso externo</Label>
            <Select
              id="schedule-external"
              value={externalProvider}
              onChange={(event) => {
                setExternalProvider(event.target.value);
                if (event.target.value !== "site") {
                  setExternalSiteId("");
                }
              }}
            >
              <option value="">Nenhum (padrão)</option>
              <option value="coingecko">CoinGecko</option>
              <option value="site">Site permitido</option>
            </Select>
          </div>
          {externalProvider === "site" && (
            <div className="flex w-56 flex-col gap-1.5">
              <Label htmlFor="schedule-external-site">Site permitido</Label>
              <Select
                id="schedule-external-site"
                value={externalSiteId}
                onChange={(event) => setExternalSiteId(event.target.value)}
              >
                <option value="">Selecione um site…</option>
                {externalSites.map((site) => (
                  <option key={site.id} value={site.id}>
                    {site.enabled ? site.name : `${site.name} (inativo)`}
                  </option>
                ))}
              </Select>
              {externalSites.length === 0 && (
                <p className="text-xs text-muted-foreground">
                  Cadastre sites em “Sites permitidos” antes de selecionar.
                </p>
              )}
            </div>
          )}
          <div className="flex w-full flex-col gap-1.5">
            <Label htmlFor="schedule-instructions">Instruções</Label>
            <textarea
              id="schedule-instructions"
              name="instructions"
              value={instructions}
              onChange={(event) => setInstructions(event.target.value)}
              placeholder="O que a HANNA deve fazer em cada execução (inferência local)…"
              maxLength={5000}
              rows={2}
              className="w-full min-w-0 rounded-lg border border-input bg-transparent px-2.5 py-1.5 text-base transition-colors outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm dark:bg-input/30"
            />
          </div>
          <Button type="submit" disabled={submitting}>
            <Plus aria-hidden="true" />
            {editingId === null ? "Criar agendamento" : "Salvar alterações"}
          </Button>
          {editingId !== null && (
            <Button
              type="button"
              variant="ghost"
              onClick={resetForm}
              disabled={submitting}
            >
              Cancelar edição
            </Button>
          )}
        </form>
      </Card>

      <ul className="space-y-2" aria-label="Lista de agendamentos">
        {loading ? (
          <li aria-hidden="true">
            <Skeleton className="h-16" />
          </li>
        ) : schedules.length === 0 ? (
          <li>
            <EmptyState
              icon={CalendarClock}
              title="Nenhum agendamento"
              description="Crie a primeira rotina recorrente no formulário acima."
            />
          </li>
        ) : (
          schedules.map((schedule) => (
            <li key={schedule.id}>
              <Card size="sm">
                <CardContent className="space-y-2">
                  <div className="flex items-center gap-3">
                    <Button
                      variant="ghost"
                      size="xs"
                      aria-label={
                        expandedId === schedule.id
                          ? `Recolher histórico de ${schedule.title}`
                          : `Ver histórico de ${schedule.title}`
                      }
                      aria-expanded={expandedId === schedule.id}
                      onClick={() => void toggleHistory(schedule.id)}
                    >
                      {expandedId === schedule.id ? (
                        <ChevronDown aria-hidden="true" />
                      ) : (
                        <ChevronRight aria-hidden="true" />
                      )}
                    </Button>
                    <div className="min-w-0 flex-1 space-y-0.5">
                      <div className="flex items-center gap-2">
                        <p className="truncate font-medium">{schedule.title}</p>
                        <Badge variant={STATUS_BADGE_VARIANT[schedule.status]}>
                          {STATUS_LABEL[schedule.status]}
                        </Badge>
                        {schedule.external_provider !== null && (
                          <Badge variant="info">
                            externo:{" "}
                            {EXTERNAL_PROVIDER_LABELS[schedule.external_provider] ??
                              schedule.external_provider}
                          </Badge>
                        )}
                      </div>
                      <p className="truncate text-xs text-muted-foreground">
                        <code>{schedule.cron_expression}</code> • {schedule.timezone}
                        {schedule.next_run_at !== null &&
                          ` • próxima: ${formatInstant(schedule.next_run_at)}`}
                        {schedule.last_run_at !== null &&
                          ` • última: ${formatInstant(schedule.last_run_at)}`}
                      </p>
                    </div>
                    {schedule.status !== "CANCELADO" && (
                      <Button
                        variant="outline"
                        size="xs"
                        aria-label={`Editar agendamento ${schedule.title}`}
                        onClick={() => startEdit(schedule)}
                      >
                        <Pencil aria-hidden="true" />
                        Editar
                      </Button>
                    )}
                    {schedule.status === "ATIVO" && (
                      <Button
                        variant="outline"
                        size="xs"
                        onClick={() => void handlePause(schedule)}
                      >
                        <Pause aria-hidden="true" />
                        Pausar
                      </Button>
                    )}
                    {schedule.status !== "CANCELADO" && (
                      <Button
                        variant="destructive"
                        size="xs"
                        aria-label={`Cancelar agendamento ${schedule.title}`}
                        onClick={() => void handleCancel(schedule)}
                      >
                        <X aria-hidden="true" />
                        Cancelar
                      </Button>
                    )}
                  </div>

                  {expandedId === schedule.id && (
                    <div
                      className="space-y-1.5 border-t pt-2"
                      aria-label={`Histórico de execuções de ${schedule.title}`}
                    >
                      {runsLoading ? (
                        <Skeleton className="h-8" />
                      ) : runs.length === 0 ? (
                        <p className="text-xs text-muted-foreground">
                          Nenhuma execução registrada ainda.
                        </p>
                      ) : (
                        runs.map((run) => (
                          <div key={run.id} className="flex items-center gap-2 text-xs">
                            <Badge variant={RUN_BADGE_VARIANT[run.status]}>
                              {RUN_STATUS_LABEL[run.status]}
                            </Badge>
                            <span className="text-muted-foreground">
                              {formatInstant(run.scheduled_at)}
                            </span>
                            {run.error !== null && (
                              <span
                                className="min-w-0 flex-1 truncate text-destructive"
                                title={run.error}
                              >
                                {run.error}
                              </span>
                            )}
                            {run.status === "CONCLUIDA" &&
                              typeof run.result?.["summary"] === "string" && (
                                <span
                                  className="min-w-0 flex-1 truncate text-muted-foreground"
                                  title={run.result["summary"]}
                                >
                                  {run.result["summary"]}
                                </span>
                              )}
                            {run.status === "PENDENTE" && (
                              <Button
                                variant="outline"
                                size="xs"
                                onClick={() => void handleCancelRun(run)}
                              >
                                Cancelar execução
                              </Button>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </CardContent>
              </Card>
            </li>
          ))
        )}
      </ul>
    </div>
  );
}
