"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { DatabaseBackup, RotateCcw } from "lucide-react";

import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  getBackupStatus,
  requestRestore,
  type BackupCopyInfo,
  type BackupStatusResponse,
} from "@/features/backup/backup.api";
import { ApiError } from "@/lib/http/client";

/**
 * Mensagens amigáveis por code de erro de domínio do backend (REQ-059);
 * o corpo do erro de domínio traz `message` descritivo como fallback.
 */
const ERROR_MESSAGES: Record<string, string> = {
  invalid_restore_artifact: "Artefato de restauração inválido (formato esperado).",
  backup_disabled:
    "Backup desabilitado (HANNA_BACKUP_ENABLED=false) — restauração indisponível.",
  backup_copy_not_found: "Cópia de backup não encontrada no diretório.",
};

/** Rótulo amigável do estado da última execução (REQ-054/REQ-060). */
const RUN_STATUS_LABEL: Record<string, string> = {
  EM_ANDAMENTO: "Em execução",
  CONCLUIDA: "Concluído",
  FALHOU: "Falhou",
};

/** Variantes de badge por estado da última execução. */
const RUN_STATUS_VARIANT: Record<string, "success" | "destructive" | "warning"> = {
  EM_ANDAMENTO: "warning",
  CONCLUIDA: "success",
  FALHOU: "destructive",
};

function formatSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatInstant(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleString("pt-BR", {
        dateStyle: "short",
        timeStyle: "short",
      });
}

/**
 * Estado do backup (REQ-060): último resultado + cópias recentes com
 * verificação, e restauração **somente por ação humana explícita**
 * (REQ-059/RN-026) — dialog de confirmação obrigatório antes do enqueue
 * (decisão 7/E1 do plano; AC-071).
 *
 * SDD: REQ-059, REQ-060, RN-026, AC-071, AC-074
 */
export function BackupView() {
  const router = useRouter();
  const [status, setStatus] = useState<BackupStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  // Confirmação de restauração (RN-026): null = fechado; senão o artefato.
  const [pendingRestore, setPendingRestore] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    try {
      const response = await getBackupStatus();
      setStatus(response);
      setError(null);
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError("Não foi possível carregar o estado do backup.");
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    // Busca inicial via callback assíncrono (padrão das demais views:
    // evita setState síncrono no corpo do effect).
    let active = true;
    getBackupStatus()
      .then((response) => {
        if (active) {
          setStatus(response);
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
        setError("Não foi possível carregar o estado do backup.");
      });
    return () => {
      active = false;
    };
  }, [router]);

  async function handleConfirmRestore(artifact: string) {
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      const result = await requestRestore(artifact);
      setPendingRestore(null);
      setFeedback(
        `Restauração de ${result.artifact} enfileirada (job ${result.job_id}). ` +
          "O resultado será exibido no estado das atividades.",
      );
      await load();
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setPendingRestore(null);
      if (err instanceof ApiError && err.code !== null && err.code in ERROR_MESSAGES) {
        setError(ERROR_MESSAGES[err.code] ?? err.detail);
      } else if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError("Não foi possível enfileirar a restauração.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  const lastRun = status?.last_run ?? null;

  return (
    <div className="mx-auto w-full max-w-4xl flex-1 space-y-5 p-4 md:p-6">
      <PageHeader
        title="Backup"
        description="Cópias de segurança do banco de dados, criptografadas no destino. A restauração é destrutiva e exige confirmação explícita (nunca acontece automaticamente)."
      />

      {error !== null && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      {feedback !== null && (
        <p role="status" className="text-sm text-muted-foreground">
          {feedback}
        </p>
      )}

      {/* Último resultado (REQ-054/REQ-060). */}
      <Card className="gap-0 py-0">
        <CardContent className="flex items-center gap-3">
          <div className="min-w-0 flex-1 space-y-0.5">
            <p className="font-medium">Último backup</p>
            {loading ? (
              <Skeleton className="h-4 w-48" />
            ) : lastRun === null ? (
              <p className="text-sm text-muted-foreground">
                Nenhuma execução registrada ainda.
              </p>
            ) : (
              <p
                className="truncate text-sm text-muted-foreground"
                title={lastRun.summary}
              >
                {lastRun.summary}
                {lastRun.updated_at !== null &&
                  ` — ${formatInstant(lastRun.updated_at)}`}
              </p>
            )}
          </div>
          {!loading && lastRun !== null && (
            <Badge variant={RUN_STATUS_VARIANT[lastRun.status] ?? "secondary"}>
              {RUN_STATUS_LABEL[lastRun.status] ?? lastRun.status}
            </Badge>
          )}
        </CardContent>
      </Card>

      {/* Cópias recentes (REQ-060 — fonte da verdade é o diretório). */}
      <ul className="space-y-2" aria-label="Lista de cópias de backup">
        {loading ? (
          <li aria-hidden="true">
            <Skeleton className="h-16" />
          </li>
        ) : (status?.copies.length ?? 0) === 0 ? (
          <li>
            <EmptyState
              icon={DatabaseBackup}
              title="Nenhuma cópia de backup"
              description="As cópias aparecem aqui assim que a rotina de backup executar com sucesso."
            />
          </li>
        ) : (
          status?.copies.map((copy: BackupCopyInfo) => (
            <li key={copy.name}>
              <Card size="sm">
                <CardContent className="flex items-center gap-3">
                  <div className="min-w-0 flex-1 space-y-0.5">
                    <div className="flex items-center gap-2">
                      <p className="truncate font-medium">
                        <code>{copy.name}</code>
                      </p>
                      <Badge
                        variant={
                          copy.verification === "verificada" ? "success" : "warning"
                        }
                      >
                        {copy.verification === "verificada"
                          ? "Verificada"
                          : "Desconhecida"}
                      </Badge>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {formatSize(copy.size_bytes)} — {formatInstant(copy.modified_at)}
                    </p>
                  </div>
                  <Button
                    variant="outline"
                    size="xs"
                    aria-label={`Restaurar cópia ${copy.name}`}
                    onClick={() => {
                      setFeedback(null);
                      setPendingRestore(copy.name);
                    }}
                  >
                    <RotateCcw aria-hidden="true" />
                    Restaurar
                  </Button>
                </CardContent>
              </Card>
            </li>
          ))
        )}
      </ul>

      {/* Dialog de confirmação — RN-026: ação humana explícita. */}
      {pendingRestore !== null && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <button
            type="button"
            aria-label="Cancelar restauração"
            onClick={() => {
              if (!submitting) {
                setPendingRestore(null);
              }
            }}
            className="absolute inset-0 bg-black/50"
          />
          <div
            role="dialog"
            aria-modal="true"
            aria-label={`Restaurar a cópia ${pendingRestore}`}
            className="relative w-full max-w-md space-y-4 rounded-lg border bg-background p-5 shadow-2xl"
          >
            <div className="space-y-2">
              <h2 className="font-semibold">Restaurar backup?</h2>
              <p className="text-sm text-muted-foreground">
                A restauração da cópia <code>{pendingRestore}</code> é{" "}
                <strong>destrutiva</strong>: o banco atual será substituído pelo
                conteúdo da cópia. Uma cópia de segurança do estado atual é criada
                automaticamente antes (snapshot pré-restore). A ação não pode ser
                desfeita além desse snapshot e exige nova confirmação para repetir.
              </p>
            </div>
            <div className="flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={submitting}
                onClick={() => setPendingRestore(null)}
              >
                Cancelar
              </Button>
              <Button
                type="button"
                variant="destructive"
                disabled={submitting}
                onClick={() => void handleConfirmRestore(pendingRestore)}
              >
                {submitting ? "Enfileirando…" : "Restaurar cópia"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
