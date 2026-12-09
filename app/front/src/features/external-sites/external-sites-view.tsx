"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Globe, Plus, Trash2 } from "lucide-react";

import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createExternalSite,
  deleteExternalSite,
  listExternalSites,
  updateExternalSite,
  type ExternalSiteResponse,
} from "@/features/external-sites/external-sites.api";
import { ApiError } from "@/lib/http/client";

/**
 * Mensagens amigáveis por code de erro de domínio do backend (REQ-027);
 * o corpo do erro de domínio traz `message` descritivo, usado como
 * fallback quando o code não mapeia.
 */
const ERROR_MESSAGES: Record<string, string> = {
  invalid_url: "URL inválida: use https:// com endereço completo.",
  forbidden_host: "Host proibido: o site não pode resolver para endereço interno.",
  unresolvable_host: "Host não resolvido: verifique o endereço informado.",
};

/**
 * Sites permitidos (REQ-022..027): allowlist do usuário de sites externos
 * que agendamentos podem consultar (opt-in duplo no gateway). Cadastro
 * validado (https:// + SSRF), desativar/reativar e remoção física com
 * confirmação (AC-035/AC-036).
 *
 * SDD: REQ-022, REQ-023, REQ-027, AC-035, AC-036
 */
export function ExternalSitesView() {
  const router = useRouter();
  const [sites, setSites] = useState<ExternalSiteResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  // Formulário de cadastro (nome + URL completa).
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    try {
      const response = await listExternalSites();
      setSites(response.items);
      setError(null);
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError("Não foi possível carregar os sites permitidos.");
    }
  }, [router]);

  useEffect(() => {
    let active = true;
    listExternalSites()
      .then((response) => {
        if (active) {
          setSites(response.items);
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
        setError("Não foi possível carregar os sites permitidos.");
      });
    return () => {
      active = false;
    };
  }, [router]);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedName = name.trim();
    const trimmedUrl = url.trim();
    if (trimmedName === "" || trimmedUrl === "" || submitting) {
      return;
    }
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      await createExternalSite({ name: trimmedName, url: trimmedUrl });
      setName("");
      setUrl("");
      setFeedback("Site permitido cadastrado.");
      await load();
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 422) {
        // REQ-027: exibir o erro 422 da API (code mapeado ou message).
        setError(
          err.code !== null && err.code in ERROR_MESSAGES
            ? ERROR_MESSAGES[err.code]
            : err.detail,
        );
        return;
      }
      setError("Não foi possível cadastrar o site permitido.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleToggle(site: ExternalSiteResponse) {
    setBusyId(site.id);
    setError(null);
    setFeedback(null);
    try {
      const updated = await updateExternalSite(site.id, {
        enabled: !site.enabled,
      });
      setSites((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setFeedback(
        updated.enabled
          ? `Site "${updated.name}" reativado.`
          : `Site "${updated.name}" desativado.`,
      );
    } catch {
      setError("Não foi possível alterar o estado do site.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleDelete(site: ExternalSiteResponse) {
    // Remoção física exige confirmação (Q-T03; RN-019 — histórico intacto).
    const confirmed = window.confirm(
      `Remover o site permitido "${site.name}"? Agendamentos que o utilizam ` +
        "permanecem no histórico, mas não conseguirão consultá-lo.",
    );
    if (!confirmed) {
      return;
    }
    setBusyId(site.id);
    setError(null);
    setFeedback(null);
    try {
      await deleteExternalSite(site.id);
      setSites((current) => current.filter((item) => item.id !== site.id));
      setFeedback(`Site "${site.name}" removido.`);
    } catch {
      setError("Não foi possível remover o site permitido.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="mx-auto w-full max-w-4xl flex-1 space-y-5 p-4 md:p-6">
      <PageHeader
        title="Sites permitidos"
        description="Allowlist de sites externos que seus agendamentos podem consultar. Somente https://, com validação SSRF no cadastro."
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

      <Card className="gap-0 py-0">
        <form
          onSubmit={handleSubmit}
          aria-label="Novo site permitido"
          className="flex flex-wrap items-end gap-3 p-4"
        >
          <div className="flex min-w-56 flex-1 flex-col gap-1.5">
            <Label htmlFor="site-name">Nome</Label>
            <Input
              id="site-name"
              name="name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Ex.: Preços de criptomoedas"
              maxLength={100}
            />
          </div>
          <div className="flex min-w-64 flex-[2] flex-col gap-1.5">
            <Label htmlFor="site-url">URL (https://)</Label>
            <Input
              id="site-url"
              name="url"
              type="url"
              value={url}
              onChange={(event) => setUrl(event.target.value)}
              placeholder="https://exemplo.com/api/precos"
            />
          </div>
          <Button type="submit" disabled={submitting}>
            <Plus aria-hidden="true" />
            Cadastrar site
          </Button>
        </form>
      </Card>

      <ul className="space-y-2" aria-label="Lista de sites permitidos">
        {loading ? (
          <li aria-hidden="true">
            <Skeleton className="h-16" />
          </li>
        ) : sites.length === 0 ? (
          <li>
            <EmptyState
              icon={Globe}
              title="Nenhum site permitido"
              description="Cadastre o primeiro site na allowlist acima; agendamentos poderão consultá-lo mediante opt-in explícito."
            />
          </li>
        ) : (
          sites.map((site) => (
            <li key={site.id}>
              <Card size="sm">
                <CardContent className="flex items-center gap-3">
                  <div className="min-w-0 flex-1 space-y-0.5">
                    <div className="flex items-center gap-2">
                      <p className="truncate font-medium">{site.name}</p>
                      <Badge variant={site.enabled ? "success" : "secondary"}>
                        {site.enabled ? "Ativo" : "Inativo"}
                      </Badge>
                    </div>
                    <p
                      className="truncate text-xs text-muted-foreground"
                      title={site.url}
                    >
                      <code>{site.url}</code>
                    </p>
                  </div>
                  <Button
                    variant="outline"
                    size="xs"
                    disabled={busyId === site.id}
                    aria-label={
                      site.enabled
                        ? `Desativar site ${site.name}`
                        : `Reativar site ${site.name}`
                    }
                    onClick={() => void handleToggle(site)}
                  >
                    {site.enabled ? "Desativar" : "Reativar"}
                  </Button>
                  <Button
                    variant="destructive"
                    size="xs"
                    disabled={busyId === site.id}
                    aria-label={`Remover site ${site.name}`}
                    onClick={() => void handleDelete(site)}
                  >
                    <Trash2 aria-hidden="true" />
                    Remover
                  </Button>
                </CardContent>
              </Card>
            </li>
          ))
        )}
      </ul>
    </div>
  );
}
