"use client";

import { useRouter } from "next/navigation";
import { Children, useEffect, useState } from "react";
import {
  Activity,
  Bell,
  Bot,
  ListTodo,
  type LucideIcon,
  PlayCircle,
  TriangleAlert,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/http/client";
import {
  getDashboard,
  type DashboardResponse,
} from "@/features/dashboard/dashboard.api";

/**
 * Dashboard orientado a post-its (REQ-033): a tela inteira é um mural —
 * saudação como post-it de destaque e cada seção como grupo rotulado com
 * post-its individuais (REQ-034). Execuções FALHOU ganham post-it de
 * alerta (REQ-035).
 *
 * SDD: REQ-033, REQ-034, REQ-035, RNF-009, RNF-010, AC-047, AC-048, AC-049, AC-050, AC-051 (dashboard-mural-postits)
 * SDD: REQ-028, REQ-029, REQ-030, REQ-031, REQ-032, RNF-008, AC-044, AC-045, AC-046 (features anteriores consolidadas neste componente)
 * SDD: REQ-049, AC-064, AC-065, RNF-012 (digest-diario-mural)
 *
 * Preserva headings/testids do e2e dashboard-five-elements.
 */
export function DashboardView() {
  const router = useRouter();
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    getDashboard()
      .then((response) => {
        if (!active) {
          return;
        }
        setData(response);
        setLoading(false);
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
        setError("Não foi possível carregar o dashboard.");
      });
    return () => {
      active = false;
    };
  }, [router]);

  return (
    <div className="mx-auto w-full max-w-6xl flex-1 space-y-8 p-4 md:p-6">
      {/* Saudação contextual como post-it de destaque (REQ-033/AC-047). */}
      <PostIt
        bg="bg-amber-200"
        rotate="rotate-[-1deg]"
        className="mx-auto max-w-2xl p-5"
      >
        <h1
          data-testid="dashboard-greeting"
          className="text-xl font-semibold text-slate-900 md:text-2xl"
        >
          {data?.greeting ?? "Carregando…"}
        </h1>
        <p className="text-sm text-slate-700">
          Visão geral da sua área de trabalho.
        </p>
      </PostIt>

      {/* Digest do dia como post-it de destaque (REQ-049/AC-064); só
          aparece com conteúdo CONCLUIDA (REQ-051). */}
      {data?.digest?.content ? (
        <PostIt
          bg="bg-sky-200"
          rotate="rotate-[1deg]"
          className="mx-auto max-w-2xl p-5"
          testId="dashboard-digest"
        >
          <h2 className="text-base font-semibold text-slate-900">
            Resumo do dia
          </h2>
          <p className="mt-1 whitespace-pre-line break-words text-sm text-slate-800">
            {data.digest.content}
          </p>
          <p className="mt-1 text-xs text-slate-700">
            Gerado localmente • {formatDateTime(data.digest.generated_at)}
          </p>
        </PostIt>
      ) : null}

      {error !== null && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}

      <div className="space-y-8">
        <MuralSection
          id="activities-heading"
          title="Atividades em andamento"
          icon={Activity}
          loading={loading}
          empty="Nenhuma atividade em andamento."
        >
          {data?.activities_in_progress.map((activity, index) => (
            <li key={activity.id}>
              <PostIt {...styleFor(index)}>
                <div className="space-y-1">
                  <p className="break-words text-sm font-medium text-slate-900">
                    {activity.summary}
                  </p>
                  <p className="break-words text-xs text-slate-700">
                    {activity.kind} • {activity.status} •{" "}
                    {formatDateTime(activity.created_at)}
                  </p>
                </div>
              </PostIt>
            </li>
          ))}
        </MuralSection>

        <MuralSection
          id="tasks-heading"
          title="Tarefas prioritárias"
          icon={ListTodo}
          loading={loading}
          empty="Nenhuma tarefa prioritária."
        >
          {data?.priority_tasks.map((task, index) => (
            <li key={task.id}>
              <PostIt {...styleFor(index)}>
                <div className="space-y-1">
                  <p className="break-words text-sm font-medium text-slate-900">
                    {task.title}
                  </p>
                  <Badge
                    variant={task.priority === "alta" ? "warning" : "secondary"}
                  >
                    prioridade {task.priority}
                  </Badge>
                  <p className="break-words text-xs text-slate-700">
                    {task.status}
                    {task.due_date !== null && ` • prazo ${task.due_date}`}
                  </p>
                </div>
              </PostIt>
            </li>
          ))}
        </MuralSection>

        <MuralSection
          id="notifications-heading"
          title="Notificações"
          icon={Bell}
          loading={loading}
          empty="Nenhuma notificação pendente."
        >
          {data?.notifications.map((notification, index) => (
            <li key={notification.id}>
              <PostIt {...styleFor(index)}>
                <div className="space-y-1">
                  <p className="break-words text-sm font-medium text-slate-900">
                    {notification.message}
                  </p>
                  <p className="text-xs text-slate-700">
                    {formatDateTime(notification.created_at)}
                  </p>
                </div>
              </PostIt>
            </li>
          ))}
        </MuralSection>

        <MuralSection
          id="agents-heading"
          title="Agentes ativos"
          icon={Bot}
          loading={loading}
          empty="Nenhum agente ativo."
        >
          {data?.active_agents.map((agent, index) => (
            <li key={agent.id}>
              <PostIt {...styleFor(index)}>
                <div className="flex items-center gap-2">
                  <span className="flex size-6 shrink-0 items-center justify-center rounded bg-white/50 text-slate-700">
                    <Bot className="size-3.5" aria-hidden="true" />
                  </span>
                  <p className="min-w-0 flex-1 break-words text-sm font-medium text-slate-900">
                    {agent.name}
                  </p>
                  <Badge variant="info">{agent.run_status}</Badge>
                </div>
              </PostIt>
            </li>
          ))}
        </MuralSection>

        {/* Execuções: FALHOU entra como post-it de alerta (REQ-035/AC-048);
            clique navega para /schedules (REQ-029/AC-049). */}
        <MuralSection
          id="recent-runs-heading"
          title="Últimas execuções"
          icon={PlayCircle}
          loading={loading}
          empty="Nenhuma execução ainda."
        >
          {data?.recent_schedule_runs.map((run, index) => {
            const failed = run.status === "FALHOU";
            const style = failed
              ? { bg: "bg-rose-200", rotate: "rotate-[1deg]" }
              : styleFor(index);
            return (
              <li key={run.id}>
                <PostIt
                  {...style}
                  onClick={() => router.push("/schedules")}
                  testId="recent-schedule-run"
                >
                  <div className="flex items-start gap-2">
                    <span className="flex size-6 shrink-0 items-center justify-center rounded bg-white/50 text-slate-700">
                      {failed ? (
                        <TriangleAlert
                          className="size-3.5"
                          aria-hidden="true"
                        />
                      ) : (
                        <PlayCircle className="size-3.5" aria-hidden="true" />
                      )}
                    </span>
                    <div className="min-w-0 flex-1 space-y-1">
                      <p className="break-words text-sm font-medium text-slate-900">
                        {run.schedule_title}
                      </p>
                      {failed && (
                        <Badge variant="destructive">
                          <TriangleAlert aria-hidden="true" />
                          FALHOU
                        </Badge>
                      )}
                      <p className="break-words text-xs text-slate-700">
                        {failed
                          ? (run.error ?? "Execução não concluída")
                          : (run.summary || "Resumo indisponível")}{" "}
                        • {formatDateTime(run.finished_at)}
                      </p>
                    </div>
                  </div>
                </PostIt>
              </li>
            );
          })}
        </MuralSection>
      </div>
    </div>
  );
}

export interface PostItProps {
  /** Classes de fundo pastel (ex.: `bg-amber-200`). */
  bg: string;
  /** Classe de rotação determinística (≤ 2°). */
  rotate: string;
  /** Quando definido, o post-it é um `<button>` focável (AC-049). */
  onClick?: () => void;
  testId?: string;
  className?: string;
  children: React.ReactNode;
}

/**
 * Post-it individual do mural (REQ-030/REQ-033): fita adesiva decorativa,
 * sombra, rotação e hover que endireita (neutralizado com
 * `prefers-reduced-motion` — RNF-010).
 */
function PostIt({
  bg,
  rotate,
  onClick,
  testId,
  className,
  children,
}: PostItProps) {
  const base = `relative w-full rounded-md p-3 text-left shadow-sm transition-transform hover:rotate-0 hover:shadow-md motion-reduce:transition-none motion-reduce:hover:rotate-0 ${bg} ${rotate} ${className ?? ""}`;
  const tape = (
    <span
      aria-hidden="true"
      className="absolute -top-1.5 left-1/2 h-3 w-10 -translate-x-1/2 rotate-[-1deg] rounded-sm bg-white/40 shadow-sm"
    />
  );
  if (onClick !== undefined) {
    return (
      <button
        type="button"
        onClick={onClick}
        data-testid={testId}
        className={base}
      >
        {tape}
        {children}
      </button>
    );
  }
  return (
    <div data-testid={testId} className={base}>
      {tape}
      {children}
    </div>
  );
}

interface MuralSectionProps {
  id: string;
  title: string;
  icon: LucideIcon;
  loading: boolean;
  empty: string;
  children: React.ReactNode;
}

/**
 * Grupo rotulado do mural (REQ-033): heading semântico (preserva o e2e de
 * cinco elementos), grid responsivo de post-its e estados de
 * carregamento/vazio.
 */
function MuralSection({
  id,
  title,
  icon: Icon,
  loading,
  empty,
  children,
}: MuralSectionProps) {
  const items = Children.toArray(children);
  return (
    <section aria-labelledby={id} className="space-y-3">
      <div className="flex items-center gap-2">
        <span className="flex size-7 items-center justify-center rounded-lg bg-primary/10 text-primary">
          <Icon className="size-4" aria-hidden="true" />
        </span>
        <h2
          id={id}
          className="text-sm font-semibold uppercase tracking-wide text-muted-foreground"
        >
          {title}
        </h2>
      </div>
      {loading ? (
        <div
          className="grid items-start gap-4 pt-2 sm:grid-cols-2 xl:grid-cols-3"
          aria-hidden="true"
        >
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
      ) : items.length === 0 ? (
        <p className="text-sm text-muted-foreground">{empty}</p>
      ) : (
        <ul className="grid items-start gap-4 pt-2 sm:grid-cols-2 xl:grid-cols-3">
          {children}
        </ul>
      )}
    </section>
  );
}

/** Formata um timestamp ISO em pt-BR (data + hora curtas). */
function formatDateTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

/**
 * Paleta e rotações determinísticas dos post-its (REQ-030/AC-046):
 * ciclo por índice (`i % 4`), sem aleatoriedade em render. Rotações
 * ≤ 2° para não prejudicar leitura/foco (RNF-010). Tons `*-200`
 * (ajuste visual do PO, 2026-12-09).
 */
const POST_IT_STYLES = [
  { bg: "bg-amber-200", rotate: "rotate-[-2deg]" },
  { bg: "bg-pink-200", rotate: "rotate-[1.5deg]" },
  { bg: "bg-sky-200", rotate: "rotate-[-1deg]" },
  { bg: "bg-emerald-200", rotate: "rotate-[2deg]" },
] as const;

/** Estilo determinístico do post-it para o índice da lista. */
function styleFor(index: number) {
  return POST_IT_STYLES[index % POST_IT_STYLES.length];
}