"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Activity, MousePointerClick } from "lucide-react";

import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  getActivity,
  listActivities,
  type ActivityDetailResponse,
  type ActivityResponse,
} from "@/features/activities/activities.api";
import { ApiError } from "@/lib/http/client";
import { cn } from "cn";

const STATUS_LABEL: Record<ActivityResponse["status"], string> = {
  EM_ANDAMENTO: "Em andamento",
  CONCLUIDA: "Concluída",
  FALHOU: "Falhou",
  CANCELADA: "Cancelada",
};

const STATUS_BADGE_VARIANT: Record<
  ActivityResponse["status"],
  "info" | "success" | "destructive" | "outline"
> = {
  EM_ANDAMENTO: "info",
  CONCLUIDA: "success",
  FALHOU: "destructive",
  CANCELADA: "outline",
};

/**
 * Acompanhamento de atividades (REQ-014/AC-021): listagem com filtros
 * (tipo/status) e detalhe com histórico de eventos.
 */
export function ActivitiesView() {
  const router = useRouter();
  const [activities, setActivities] = useState<ActivityResponse[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [selected, setSelected] = useState<ActivityDetailResponse | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    listActivities(
      statusFilter === ""
        ? {}
        : { status: statusFilter as ActivityResponse["status"] },
    )
      .then((response) => {
        if (active) {
          setActivities(response.items);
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
        setError("Não foi possível carregar as atividades.");
      });
    return () => {
      active = false;
    };
  }, [router, statusFilter]);

  async function handleSelect(activityId: string) {
    try {
      setSelected(await getActivity(activityId));
    } catch {
      setError("Não foi possível carregar o detalhe da atividade.");
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-5 p-4 md:p-6 lg:flex-row lg:gap-6">
      <div className="flex min-w-0 flex-1 flex-col gap-4">
        <PageHeader
          title="Atividades"
          description="Acompanhe o que a HANNA está executando e o histórico de cada atividade."
        />

        {error !== null && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}

        <div className="flex items-center gap-2">
          <Label htmlFor="activity-status-filter">Status</Label>
          <Select
            id="activity-status-filter"
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value)}
            className="w-44"
          >
            <option value="">Todos</option>
            <option value="EM_ANDAMENTO">Em andamento</option>
            <option value="CONCLUIDA">Concluída</option>
            <option value="FALHOU">Falhou</option>
            <option value="CANCELADA">Cancelada</option>
          </Select>
        </div>

        <ul className="space-y-2" aria-label="Lista de atividades">
          {loading ? (
            <li aria-hidden="true">
              <Skeleton className="h-16" />
            </li>
          ) : activities.length === 0 ? (
            <li>
              <EmptyState
                icon={Activity}
                title="Nenhuma atividade"
                description="As atividades executadas pela HANNA aparecerão aqui com seu histórico completo."
              />
            </li>
          ) : (
            activities.map((activity) => (
              <li key={activity.id}>
                <button
                  type="button"
                  onClick={() => void handleSelect(activity.id)}
                  className={cn(
                    "w-full rounded-xl border bg-card px-3 py-2.5 text-left transition-colors hover:bg-muted/50",
                    selected?.id === activity.id
                      ? "border-primary/60 ring-1 ring-primary/30"
                      : "border-border",
                  )}
                >
                  <div className="flex items-center gap-2">
                    <p className="min-w-0 flex-1 truncate text-sm font-medium">
                      {activity.summary}
                    </p>
                    <Badge variant={STATUS_BADGE_VARIANT[activity.status]}>
                      {STATUS_LABEL[activity.status]}
                    </Badge>
                  </div>
                  <p className="mt-1 truncate text-xs text-muted-foreground">
                    {activity.kind} • {activity.created_at}
                  </p>
                </button>
              </li>
            ))
          )}
        </ul>
      </div>

      <aside
        aria-label="Detalhe da atividade"
        className="w-full shrink-0 lg:w-80"
      >
        <h2 className="mb-3 text-lg font-medium">Histórico</h2>
        {selected === null ? (
          <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border px-6 py-10 text-center">
            <span className="flex size-10 items-center justify-center rounded-full bg-muted text-muted-foreground">
              <MousePointerClick className="size-5" aria-hidden="true" />
            </span>
            <p className="text-sm text-muted-foreground">
              Selecione uma atividade para ver o histórico.
            </p>
          </div>
        ) : (
          <Card size="sm">
            <CardContent className="pt-4">
              <ol className="space-y-0" aria-label="Eventos da atividade">
                {selected.events.map((event) => (
                  <li
                    key={event.id}
                    className="relative flex gap-3 pb-4 last:pb-0 before:absolute before:top-4 before:bottom-0 before:left-[6px] before:w-px before:bg-border last:before:hidden"
                  >
                    <span className="relative z-10 mt-0.5 flex size-3.5 shrink-0 items-center justify-center rounded-full border-2 border-primary bg-background" />
                    <div className="min-w-0">
                      <p className="text-sm font-medium">{event.event_type}</p>
                      <p className="text-xs text-muted-foreground">
                        {event.created_at}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
        )}
      </aside>
    </div>
  );
}
