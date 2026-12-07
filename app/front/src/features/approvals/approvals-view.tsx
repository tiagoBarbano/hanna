"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Check, ShieldCheck, X } from "lucide-react";

import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  approveApprovalRequest,
  denyApprovalRequest,
  listApprovalRequests,
  type ApprovalRequestResponse,
} from "@/features/approvals/approvals.api";
import { ApiError } from "@/lib/http/client";
import { cn } from "cn";

const STATUS_LABEL: Record<ApprovalRequestResponse["status"], string> = {
  PENDENTE: "Pendente",
  APROVADA: "Aprovada",
  REJEITADA: "Rejeitada",
  EXPIRADA: "Expirada",
};

const STATUS_BADGE_VARIANT: Record<
  ApprovalRequestResponse["status"],
  "warning" | "success" | "destructive" | "outline"
> = {
  PENDENTE: "warning",
  APROVADA: "success",
  REJEITADA: "destructive",
  EXPIRADA: "outline",
};

const STATUS_ICON_CLASS: Record<ApprovalRequestResponse["status"], string> = {
  PENDENTE: "bg-warning/10 text-warning",
  APROVADA: "bg-success/10 text-success",
  REJEITADA: "bg-destructive/10 text-destructive",
  EXPIRADA: "bg-muted text-muted-foreground",
};

/**
 * Aprovações (REQ-010/AC-009): decisões explícitas do usuário sobre
 * operações protegidas (RN-002), com expiração por prazo (RN-003).
 */
export function ApprovalsView() {
  const router = useRouter();
  const [requests, setRequests] = useState<ApprovalRequestResponse[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [decidingId, setDecidingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const response = await listApprovalRequests();
      setRequests(response.items);
      setError(null);
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError("Não foi possível carregar as aprovações.");
    }
  }, [router]);

  useEffect(() => {
    let active = true;
    listApprovalRequests()
      .then((response) => {
        if (active) {
          setRequests(response.items);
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
        setError("Não foi possível carregar as aprovações.");
      });
    return () => {
      active = false;
    };
  }, [router]);

  async function handleDecision(
    requestId: string,
    decision: "approve" | "deny",
  ) {
    setDecidingId(requestId);
    try {
      if (decision === "approve") {
        await approveApprovalRequest(requestId);
      } else {
        await denyApprovalRequest(requestId);
      }
      await load();
    } catch {
      setError("Não foi possível registrar a decisão.");
    } finally {
      setDecidingId(null);
    }
  }

  return (
    <div className="mx-auto w-full max-w-4xl flex-1 space-y-5 p-4 md:p-6">
      <PageHeader
        title="Aprovações"
        description="Operações protegidas só são executadas após a sua decisão explícita."
      />

      {error !== null && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}

      <ul className="space-y-2" aria-label="Lista de aprovações">
        {loading ? (
          <li aria-hidden="true">
            <Skeleton className="h-16" />
          </li>
        ) : requests.length === 0 ? (
          <li>
            <EmptyState
              icon={ShieldCheck}
              title="Nenhuma solicitação de aprovação"
              description="Quando uma operação protegida precisar da sua autorização, ela aparecerá aqui."
            />
          </li>
        ) : (
          requests.map((request) => (
            <li key={request.id}>
              <Card size="sm">
                <CardContent className="flex items-center gap-3">
                  <span
                    className={cn(
                      "flex size-8 shrink-0 items-center justify-center rounded-lg",
                      STATUS_ICON_CLASS[request.status],
                    )}
                  >
                    <ShieldCheck className="size-4" aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{request.operation}</p>
                    <p className="truncate text-xs text-muted-foreground">
                      expira em {request.expires_at}
                    </p>
                  </div>
                  <Badge variant={STATUS_BADGE_VARIANT[request.status]}>
                    {STATUS_LABEL[request.status]}
                  </Badge>
                  {request.status === "PENDENTE" && (
                    <div className="flex gap-1">
                      <Button
                        size="xs"
                        disabled={decidingId === request.id}
                        onClick={() => void handleDecision(request.id, "approve")}
                      >
                        <Check aria-hidden="true" />
                        Aprovar
                      </Button>
                      <Button
                        variant="outline"
                        size="xs"
                        disabled={decidingId === request.id}
                        onClick={() => void handleDecision(request.id, "deny")}
                      >
                        <X aria-hidden="true" />
                        Rejeitar
                      </Button>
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
