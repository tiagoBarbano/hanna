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
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/http/client";
import {
  getDashboard,
  type DashboardResponse,
} from "@/features/dashboard/dashboard.api";

/**
 * Dashboard inicial (REQ-013/AC-014): saudação contextual, atividades em
 * andamento, tarefas prioritárias, notificações e agentes ativos.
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
    <div className="mx-auto w-full max-w-6xl flex-1 space-y-6 p-4 md:p-6">
      <div className="space-y-1">
        <h1
          className="text-2xl font-semibold tracking-tight md:text-3xl"
          data-testid="dashboard-greeting"
        >
          {data?.greeting ?? "Carregando…"}
        </h1>
        <p className="text-sm text-muted-foreground">
          Visão geral da sua área de trabalho.
        </p>
      </div>

      {error !== null && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}

      <div className="grid items-start gap-4 lg:grid-cols-2">
        <DashboardSection
          id="activities-heading"
          title="Atividades em andamento"
          icon={Activity}
          loading={loading}
          empty="Nenhuma atividade em andamento."
        >
          {data?.activities_in_progress.map((activity) => (
            <li
              key={activity.id}
              className="flex items-center gap-3 rounded-lg bg-muted/50 px-3 py-2"
            >
              <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-info/10 text-info">
                <Activity className="size-3.5" aria-hidden="true" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">
                  {activity.summary}
                </p>
                <p className="truncate text-xs text-muted-foreground">
                  {activity.kind} • {activity.status}
                </p>
              </div>
            </li>
          ))}
        </DashboardSection>

        <DashboardSection
          id="tasks-heading"
          title="Tarefas prioritárias"
          icon={ListTodo}
          loading={loading}
          empty="Nenhuma tarefa prioritária."
        >
          {data?.priority_tasks.map((task) => (
            <li
              key={task.id}
              className="flex items-center gap-3 rounded-lg bg-muted/50 px-3 py-2"
            >
              <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                <ListTodo className="size-3.5" aria-hidden="true" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">{task.title}</p>
                <p className="truncate text-xs text-muted-foreground">
                  prioridade {task.priority} • {task.status}
                  {task.due_date !== null && ` • prazo ${task.due_date}`}
                </p>
              </div>
            </li>
          ))}
        </DashboardSection>

        <DashboardSection
          id="notifications-heading"
          title="Notificações"
          icon={Bell}
          loading={loading}
          empty="Nenhuma notificação pendente."
        >
          {data?.notifications.map((notification) => (
            <li
              key={notification.id}
              className="rounded-lg bg-muted/50 px-3 py-2"
            >
              <p className="text-sm">{notification.message}</p>
            </li>
          ))}
        </DashboardSection>

        <DashboardSection
          id="agents-heading"
          title="Agentes ativos"
          icon={Bot}
          loading={loading}
          empty="Nenhum agente ativo."
        >
          {data?.active_agents.map((agent) => (
            <li
              key={agent.id}
              className="flex items-center gap-3 rounded-lg bg-muted/50 px-3 py-2"
            >
              <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-accent text-accent-foreground">
                <Bot className="size-3.5" aria-hidden="true" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">{agent.name}</p>
              </div>
              <Badge variant="info">{agent.run_status}</Badge>
            </li>
          ))}
        </DashboardSection>

        {/* SDD: REQ-028, REQ-029 (dashboard-ultima-execucao) */}
        <DashboardSection
          id="recent-runs-heading"
          title="Últimas execuções"
          icon={PlayCircle}
          loading={loading}
          empty="Nenhuma execução concluída ainda."
        >
          {data?.recent_schedule_runs.map((run) => (
            <li key={run.id}>
              <button
                type="button"
                onClick={() => router.push("/schedules")}
                className="flex w-full items-center gap-3 rounded-lg bg-muted/50 px-3 py-2 text-left transition-colors hover:bg-muted"
                data-testid="recent-schedule-run"
              >
                <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-info/10 text-info">
                  <PlayCircle className="size-3.5" aria-hidden="true" />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">
                    {run.schedule_title}
                  </p>
                  <p
                    className="truncate text-xs text-muted-foreground"
                    title={run.summary}
                  >
                    {run.summary || "Resumo indisponível"} •{" "}
                    {formatDateTime(run.finished_at)}
                  </p>
                </div>
              </button>
            </li>
          ))}
        </DashboardSection>
      </div>
    </div>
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

export interface DashboardSectionProps {
  id: string;
  title: string;
  icon: LucideIcon;
  loading: boolean;
  empty: string;
  children: React.ReactNode;
}

/**
 * Card de seção do dashboard com cabeçalho (ícone + título + contagem) e
 * corpo com skeletons de carregamento ou estado vazio.
 */
function DashboardSection({
  id,
  title,
  icon: Icon,
  loading,
  empty,
  children,
}: DashboardSectionProps) {
  const items = Children.toArray(children);
  return (
    <Card className="gap-0 py-0">
      <div className="flex items-center gap-2 border-b px-4 py-3">
        <span className="flex size-7 items-center justify-center rounded-lg bg-primary/10 text-primary">
          <Icon className="size-4" aria-hidden="true" />
        </span>
        <h2 id={id} className="text-sm font-semibold">
          {title}
        </h2>
        {!loading && items.length > 0 && (
          <Badge variant="secondary" className="ml-auto">
            {items.length}
          </Badge>
        )}
      </div>
      <div className="p-3">
        {loading ? (
          <div className="space-y-2" aria-hidden="true">
            <Skeleton className="h-11" />
            <Skeleton className="h-11" />
            <Skeleton className="h-11" />
          </div>
        ) : items.length === 0 ? (
          <p className="px-1 py-3 text-sm text-muted-foreground">{empty}</p>
        ) : (
          <ul className="space-y-2">{children}</ul>
        )}
      </div>
    </Card>
  );
}
