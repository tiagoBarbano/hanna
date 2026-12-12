"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  Cable,
  Check,
  Loader2,
  Pencil,
  PlugZap,
  Plus,
  Star,
  Trash2,
} from "lucide-react";

import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  copilotConnect,
  copilotConnection,
  createModel,
  deleteModel,
  getModelUsage,
  listModelPresets,
  listModels,
  testModelConnection,
  updateModel,
  type CopilotConnectResponse,
  type ModelPresetResponse,
  type ModelResponse,
} from "@/features/models/models.api";
import { ApiError } from "@/lib/http/client";
import { cn } from "cn";

/** Rótulos legíveis dos protocolos de adaptador (REQ-079/RN-036). */
const PROTOCOL_LABELS: Record<string, string> = {
  openai_compatible: "OpenAI-compatible",
  anthropic: "Anthropic",
};

/** Rótulos legíveis dos provedores (REQ-079). */
const PROVIDER_LABELS: Record<string, string> = {
  generic: "Genérico",
  chatgpt: "ChatGPT",
  claude: "Claude",
  copilot: "GitHub Copilot",
  qwen_cloud: "Qwen nuvem",
  qwen_local: "Qwen local",
};

function protocolLabel(value: string): string {
  return PROTOCOL_LABELS[value] ?? value;
}

function providerLabel(value: string): string {
  return PROVIDER_LABELS[value] ?? value;
}

/** Provedores aceitos pelo backend (REQ-079). */
type ModelProvider =
  "generic" | "chatgpt" | "claude" | "copilot" | "qwen_cloud" | "qwen_local";

/** Resultado do teste de conexão de um modelo (QO-002). */
interface TestResult {
  ok: boolean;
  detail: string;
}

/**
 * Página `/models` — gestão do registry de modelos de inferência
 * (REQ-072/073/078/079, AC-086/093/094/096): cadastro por preset ou
 * genérico, listagem com uso por conversas, marcação de padrão, teste
 * de conexão e remoção com aviso das conversas afetadas.
 *
 * Modelos Copilot ganham a conexão GitHub via device flow (REQ-080,
 * AC-097): botão "Conectar com GitHub" com polling do grant e gating
 * fail-closed quando o opt-in de egress está desligado.
 *
 * Segredos nunca aparecem em texto claro (RNF-017/019): a UI só exibe
 * indicadores (`has_api_key`/`has_github_token`).
 */
// SDD: REQ-072, REQ-073, REQ-078, REQ-079, REQ-080, RNF-017, AC-086, AC-093, AC-094, AC-096, AC-097
export function ModelsView() {
  const router = useRouter();
  const [models, setModels] = useState<ModelResponse[]>([]);
  const [presets, setPresets] = useState<ModelPresetResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Formulário de criação (preset OU genérico — REQ-079).
  const [creating, setCreating] = useState(false);
  const [presetKey, setPresetKey] = useState("");
  const [formName, setFormName] = useState("");
  const [formDisplayName, setFormDisplayName] = useState("");
  const [formBaseUrl, setFormBaseUrl] = useState("");
  const [formApiKey, setFormApiKey] = useState("");
  const [formIsDefault, setFormIsDefault] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // Edição inline de um modelo (REQ-073).
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDisplayName, setEditDisplayName] = useState("");
  const [editBaseUrl, setEditBaseUrl] = useState("");
  const [editApiKey, setEditApiKey] = useState("");
  const [editIsDefault, setEditIsDefault] = useState<boolean | null>(null);

  // Teste de conexão por modelo (QO-002).
  const [testingId, setTestingId] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<Record<string, TestResult>>({});

  // Remoção com aviso de conversas afetadas (REQ-078/AC-093).
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteUsage, setDeleteUsage] = useState<string | null>(null);
  /** Modelo aguardando confirmação de remoção (painel de realocação). */
  const [deleteConfirmId, setDeleteConfirmId] = useState<string | null>(null);

  // Device flow GitHub do preset Copilot (REQ-080 — Marco 10).
  // SDD: REQ-080, RNF-019, AC-097, QA-002, QA-003
  const [connectingId, setConnectingId] = useState<string | null>(null);
  const [connectInfo, setConnectInfo] = useState<CopilotConnectResponse | null>(null);
  const [connectState, setConnectState] = useState<
    "pending" | "authorized" | "expired" | "error"
  >("pending");
  const [connectDetail, setConnectDetail] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [list, presetList] = await Promise.all([listModels(), listModelPresets()]);
      setModels(list.items);
      setPresets(presetList.items);
      setError(null);
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError("Não foi possível carregar os modelos.");
    }
  }, [router]);

  useEffect(() => {
    let active = true;
    Promise.all([listModels(), listModelPresets()])
      .then(([list, presetList]) => {
        if (!active) {
          return;
        }
        setModels(list.items);
        setPresets(presetList.items);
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
        setError("Não foi possível carregar os modelos.");
      });
    return () => {
      active = false;
    };
  }, [router]);

  /** Preset selecionado no formulário de criação (pré-preenche endpoint). */
  const selectedPreset = presets.find((preset) => preset.key === presetKey);

  async function handleCreate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = formName.trim();
    if (name === "" || submitting) {
      return;
    }
    setSubmitting(true);
    try {
      const preset = presets.find((item) => item.key === presetKey);
      await createModel({
        name,
        display_name:
          formDisplayName.trim() === "" ? undefined : formDisplayName.trim(),
        preset: preset === undefined ? undefined : preset.key,
        protocol:
          preset === undefined
            ? undefined
            : (preset.protocol as "openai_compatible" | "anthropic"),
        provider: preset === undefined ? undefined : (preset.provider as ModelProvider),
        base_url:
          preset === undefined
            ? formBaseUrl.trim() === ""
              ? undefined
              : formBaseUrl.trim()
            : preset.base_url,
        api_key: formApiKey === "" ? undefined : formApiKey,
        is_default: formIsDefault,
      });
      setCreating(false);
      setFormName("");
      setFormDisplayName("");
      setFormBaseUrl("");
      setFormApiKey("");
      setFormIsDefault(false);
      setPresetKey("");
      setNotice("Modelo cadastrado.");
      await load();
    } catch (err: unknown) {
      setError(
        err instanceof ApiError
          ? `Não foi possível cadastrar o modelo: ${err.detail}`
          : "Não foi possível cadastrar o modelo.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  function startEdit(model: ModelResponse) {
    setEditingId(model.id);
    setEditDisplayName(model.display_name);
    setEditBaseUrl(model.base_url);
    setEditApiKey("");
    setEditIsDefault(model.is_default);
    setDeleteUsage(null);
  }

  async function submitEdit(model: ModelResponse) {
    try {
      const updated = await updateModel(model.id, {
        display_name: editDisplayName.trim(),
        base_url: editBaseUrl.trim(),
        // Chave: ausente = mantém a atual; informada = substitui (RNF-017).
        api_key: editApiKey === "" ? undefined : editApiKey,
        is_default: editIsDefault ?? undefined,
      });
      setModels((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setEditingId(null);
      setNotice("Modelo atualizado.");
      setError(null);
    } catch (err: unknown) {
      setError(
        err instanceof ApiError
          ? `Não foi possível atualizar o modelo: ${err.detail}`
          : "Não foi possível atualizar o modelo.",
      );
    }
  }

  async function handleTest(model: ModelResponse) {
    setTestingId(model.id);
    try {
      const result = await testModelConnection(model.id);
      setTestResults((current) => ({
        ...current,
        [model.id]: { ok: result.ok, detail: result.detail },
      }));
      setError(null);
    } catch (err: unknown) {
      setTestResults((current) => ({
        ...current,
        [model.id]: {
          ok: false,
          detail:
            err instanceof ApiError ? err.detail : "Não foi possível testar a conexão.",
        },
      }));
    } finally {
      setTestingId(null);
    }
  }

  /** Solicita remoção: busca uso por conversas antes de confirmar (AC-093). */
  async function handleDelete(model: ModelResponse) {
    setDeletingId(model.id);
    try {
      const usage = await getModelUsage(model.id);
      if (usage.total === 0) {
        await deleteModel(model.id);
        setModels((current) => current.filter((item) => item.id !== model.id));
        setNotice("Modelo removido.");
        setError(null);
      } else {
        // Aviso das conversas afetadas antes de confirmar (REQ-078/AC-093);
        // a remoção em si só ocorre na confirmação explícita.
        setDeleteUsage(
          usage.items
            .map((item) => (item.title === "" ? "Conversa sem título" : item.title))
            .join(", "),
        );
        setDeleteConfirmId(model.id);
        setError(null);
      }
    } catch (err: unknown) {
      setError(
        err instanceof ApiError
          ? `Não foi possível remover o modelo: ${err.detail}`
          : "Não foi possível remover o modelo.",
      );
    } finally {
      setDeletingId(null);
    }
  }

  /** Confirma remoção com conversas afetadas (realocação ao padrão — RN-032). */
  async function confirmDelete(model: ModelResponse) {
    setDeletingId(model.id);
    try {
      await deleteModel(model.id);
      setModels((current) => current.filter((item) => item.id !== model.id));
      setDeleteUsage(null);
      setDeleteConfirmId(null);
      setNotice(
        `Modelo removido. ${deleteUsage ?? "Conversas afetadas"} passam a usar o modelo padrão.`,
      );
      setError(null);
    } catch (err: unknown) {
      setError(
        err instanceof ApiError
          ? `Não foi possível remover o modelo: ${err.detail}`
          : "Não foi possível remover o modelo.",
      );
    } finally {
      setDeletingId(null);
    }
  }

  async function handleToggleDefault(model: ModelResponse) {
    try {
      const updated = await updateModel(model.id, {
        is_default: !model.is_default,
      });
      await load();
      setNotice(
        updated.is_default
          ? `"${updated.display_name}" marcado como padrão.`
          : `"${updated.display_name}" não é mais o padrão.`,
      );
      setError(null);
    } catch (err: unknown) {
      setError(
        err instanceof ApiError
          ? `Não foi possível marcar como padrão: ${err.detail}`
          : "Não foi possível marcar como padrão.",
      );
    }
  }

  /** Inicia o device flow GitHub de um modelo Copilot (REQ-080). */
  async function handleCopilotConnect(model: ModelResponse) {
    setConnectingId(model.id);
    try {
      const info = await copilotConnect(model.id);
      setConnectInfo(info);
      setConnectState("pending");
      setConnectDetail(null);
      setError(null);
    } catch (err: unknown) {
      setConnectingId(null);
      if (err instanceof ApiError && err.code === "device_flow_disabled") {
        // AC-097: opt-in desligado → mensagem clara (fail-closed).
        setError(
          "A conexão com GitHub está desativada no servidor: ative " +
            "explicitamente HANNA_COPILOT_DEVICE_FLOW_ENABLED=true para " +
            "permitir a conexão com github.com.",
        );
      } else {
        setError(
          err instanceof ApiError
            ? `Não foi possível iniciar a conexão: ${err.detail}`
            : "Não foi possível iniciar a conexão.",
        );
      }
    }
  }

  /** Fecha o painel do device flow (conexão reiniciada — QA-002). */
  function closeConnectPanel() {
    setConnectInfo(null);
    setConnectState("pending");
    setConnectDetail(null);
  }

  // Polling do grant do device flow (um poll por chamada; a UI agenda o
  // intervalo informado pelo GitHub). Estados: pending/authorized/expired/
  // error (plano §1.4).
  useEffect(() => {
    if (connectInfo === null || connectState !== "pending") {
      return;
    }
    let active = true;
    const delayMs = Math.max(connectInfo.interval, 5) * 1000;
    const timer = setInterval(() => {
      void (async () => {
        try {
          const result = await copilotConnection();
          if (!active) {
            return;
          }
          if (result.state === "authorized") {
            setConnectState("authorized");
            setNotice(
              "GitHub conectado. Os turnos deste modelo autenticam com o token.",
            );
            await load();
          } else if (result.state === "expired" || result.state === "error") {
            setConnectState(result.state);
            setConnectDetail(result.detail);
          }
          // "pending": mantém o polling.
        } catch (err: unknown) {
          if (!active) {
            return;
          }
          if (err instanceof ApiError && err.code === "no_pending_connection") {
            // QA-002: grant consumido/reiniciado — mensagem clara.
            setConnectState("error");
            setConnectDetail(
              "A conexão foi reiniciada ou já concluída. Inicie novamente.",
            );
            return;
          }
          // Falha transitória: o backend preserva o grant; segue no intervalo.
        }
      })();
    }, delayMs);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [connectInfo, connectState, load]);

  return (
    <div className="mx-auto w-full max-w-4xl flex-1 space-y-5 p-4 md:p-6">
      <PageHeader
        title="Modelos"
        description="Modelos de inferência disponíveis para o chat: cadastro por preset ou genérico, padrão único, teste de conexão e uso por conversas."
      >
        <Button
          type="button"
          size="sm"
          onClick={() => {
            setCreating((current) => !current);
            setError(null);
          }}
        >
          <Plus aria-hidden="true" />
          {creating ? "Cancelar" : "Novo modelo"}
        </Button>
      </PageHeader>

      {error !== null && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      {notice !== null && (
        <p role="status" className="text-sm text-muted-foreground">
          {notice}
        </p>
      )}

      {creating && (
        <Card className="gap-0 py-0">
          <form
            onSubmit={handleCreate}
            aria-label="Novo modelo"
            className="grid gap-3 p-4 md:grid-cols-2"
          >
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="model-preset">Preset de provedor</Label>
              <Select
                id="model-preset"
                value={presetKey}
                onChange={(event) => {
                  setPresetKey(event.target.value);
                  const preset = presets.find(
                    (item) => item.key === event.target.value,
                  );
                  if (preset !== undefined) {
                    setFormBaseUrl(preset.base_url);
                  }
                }}
              >
                <option value="">Genérico (OpenAI-compatible)</option>
                {presets.map((preset) => (
                  <option key={preset.key} value={preset.key}>
                    {preset.label}
                  </option>
                ))}
              </Select>
              {selectedPreset !== undefined && (
                <p className="text-xs text-muted-foreground">
                  {selectedPreset.description}
                </p>
              )}
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="model-name">Nome interno</Label>
              <Input
                id="model-name"
                value={formName}
                onChange={(event) => setFormName(event.target.value)}
                placeholder="Ex.: gpt-4o-mini (reconhecido pelo provedor)"
                required
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="model-display-name">Nome de exibição</Label>
              <Input
                id="model-display-name"
                value={formDisplayName}
                onChange={(event) => setFormDisplayName(event.target.value)}
                placeholder="Opcional — default: o próprio nome"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="model-base-url">
                Endpoint {selectedPreset !== undefined && "(preenchido pelo preset)"}
              </Label>
              <Input
                id="model-base-url"
                value={formBaseUrl}
                onChange={(event) => setFormBaseUrl(event.target.value)}
                placeholder="http://127.0.0.1:8080/v1"
                readOnly={selectedPreset !== undefined}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="model-api-key">
                Chave de API{" "}
                {selectedPreset?.requires_key === false ? "(opcional)" : ""}
              </Label>
              <Input
                id="model-api-key"
                type="password"
                autoComplete="off"
                value={formApiKey}
                onChange={(event) => setFormApiKey(event.target.value)}
                placeholder={
                  formApiKey === "" ? "Opcional — criptografada no servidor" : ""
                }
              />
            </div>
            <div className="flex items-end gap-4">
              <label
                htmlFor="model-is-default"
                className="flex items-center gap-2 text-sm select-none"
              >
                <input
                  id="model-is-default"
                  type="checkbox"
                  className="size-4 accent-foreground"
                  checked={formIsDefault}
                  onChange={(event) => setFormIsDefault(event.target.checked)}
                />
                Marcar como padrão
              </label>
              <Button type="submit" disabled={submitting}>
                {submitting ? (
                  <Loader2 className="animate-spin" aria-hidden="true" />
                ) : (
                  <Plus aria-hidden="true" />
                )}
                Cadastrar
              </Button>
            </div>
          </form>
        </Card>
      )}

      <ul className="space-y-2" aria-label="Lista de modelos">
        {loading ? (
          <li aria-hidden="true">
            <Skeleton className="h-20" />
          </li>
        ) : models.length === 0 ? (
          <li>
            <EmptyState
              icon={Cable}
              title="Nenhum modelo cadastrado"
              description="Cadastre um modelo por preset (ChatGPT, Claude, Copilot, Qwen) ou endpoint genérico OpenAI-compatible."
            />
          </li>
        ) : (
          models.map((model) => {
            const testResult = testResults[model.id];
            const isEditing = editingId === model.id;
            return (
              <li key={model.id}>
                <Card size="sm">
                  <CardContent className="flex flex-col gap-2.5">
                    <div className="flex flex-wrap items-center gap-3">
                      <div className="min-w-0 flex-1">
                        <p className="flex items-center gap-2 font-medium">
                          <span className="truncate">{model.display_name}</span>
                          {model.is_default && (
                            <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:text-emerald-400">
                              <Star className="size-3" aria-hidden="true" />
                              Padrão
                            </span>
                          )}
                        </p>
                        <p className="truncate text-xs text-muted-foreground">
                          {model.name} • {protocolLabel(model.protocol)} •{" "}
                          {providerLabel(model.provider)} • {model.base_url}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {model.conversation_count === 0
                            ? "Nenhuma conversa usando este modelo"
                            : `${model.conversation_count} conversa(s) usando este modelo`}
                          {model.has_api_key && " • chave de API configurada"}
                          {model.has_github_token && " • GitHub conectado"}
                        </p>
                      </div>
                      {!model.is_default && (
                        <Button
                          variant="outline"
                          size="xs"
                          aria-label={`Marcar ${model.display_name} como padrão`}
                          onClick={() => void handleToggleDefault(model)}
                        >
                          <Star aria-hidden="true" />
                          Padrão
                        </Button>
                      )}
                      {model.provider === "copilot" && (
                        <Button
                          variant="outline"
                          size="xs"
                          aria-label={`Conectar ${model.display_name} com GitHub`}
                          disabled={connectingId === model.id}
                          onClick={() => void handleCopilotConnect(model)}
                        >
                          {connectingId === model.id ? (
                            <Loader2 className="animate-spin" aria-hidden="true" />
                          ) : (
                            <Cable aria-hidden="true" />
                          )}
                          Conectar com GitHub
                        </Button>
                      )}
                      <Button
                        variant="outline"
                        size="xs"
                        disabled={testingId === model.id}
                        aria-label={`Testar conexão de ${model.display_name}`}
                        onClick={() => void handleTest(model)}
                      >
                        {testingId === model.id ? (
                          <Loader2 className="animate-spin" aria-hidden="true" />
                        ) : (
                          <PlugZap aria-hidden="true" />
                        )}
                        Testar
                      </Button>
                      <Button
                        variant="outline"
                        size="xs"
                        aria-label={`Editar ${model.display_name}`}
                        onClick={() =>
                          isEditing ? setEditingId(null) : startEdit(model)
                        }
                      >
                        <Pencil aria-hidden="true" />
                        {isEditing ? "Fechar" : "Editar"}
                      </Button>
                      <Button
                        variant="outline"
                        size="xs"
                        aria-label={`Remover ${model.display_name}`}
                        disabled={deletingId === model.id}
                        onClick={() => void handleDelete(model)}
                        className="border-destructive/30 text-destructive hover:bg-destructive/10 hover:text-destructive"
                      >
                        <Trash2 aria-hidden="true" />
                        Remover
                      </Button>
                    </div>

                    {testResult !== undefined && (
                      <p
                        role="status"
                        className={cn(
                          "text-xs",
                          testResult.ok
                            ? "text-emerald-700 dark:text-emerald-400"
                            : "text-destructive",
                        )}
                      >
                        {testResult.ok ? "Conexão OK" : "Falha na conexão"} —{" "}
                        {testResult.detail}
                      </p>
                    )}

                    {connectInfo !== null && connectInfo.model_id === model.id && (
                      <div
                        role="status"
                        aria-label="Conexão GitHub"
                        className="space-y-2 rounded-lg border p-3 text-xs"
                      >
                        {connectState === "pending" && (
                          <>
                            <p className="font-medium">
                              Aguardando autorização no GitHub…
                            </p>
                            <p>
                              Acesse{" "}
                              <a
                                href={connectInfo.verification_uri}
                                target="_blank"
                                rel="noreferrer"
                                className="underline"
                              >
                                {connectInfo.verification_uri}
                              </a>{" "}
                              e informe o código{" "}
                              <span className="font-mono font-semibold">
                                {connectInfo.user_code}
                              </span>
                              .
                            </p>
                          </>
                        )}
                        {connectState === "authorized" && (
                          <p className="text-emerald-700 dark:text-emerald-400">
                            GitHub conectado.
                          </p>
                        )}
                        {(connectState === "expired" || connectState === "error") && (
                          <p className="text-destructive">
                            {connectDetail ?? "A conexão não foi concluída."}
                          </p>
                        )}
                        <div className="flex gap-2">
                          {(connectState === "expired" || connectState === "error") && (
                            <Button
                              size="xs"
                              onClick={() => void handleCopilotConnect(model)}
                            >
                              Tentar novamente
                            </Button>
                          )}
                          <Button size="xs" variant="ghost" onClick={closeConnectPanel}>
                            Fechar
                          </Button>
                        </div>
                      </div>
                    )}

                    {deleteUsage !== null && deleteConfirmId === model.id && (
                      <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-xs">
                        <p className="font-medium">
                          {deleteUsage.split(",").length} conversa(s) usam este modelo:{" "}
                          {deleteUsage}.
                        </p>
                        <p className="mt-1 text-muted-foreground">
                          Após a remoção, essas conversas passam a usar o modelo padrão.
                          Nenhuma mensagem é perdida (REQ-078).
                        </p>
                        <div className="mt-2 flex gap-2">
                          <Button
                            size="xs"
                            onClick={() => void confirmDelete(model)}
                            className="border-destructive/30 bg-destructive/10 text-destructive hover:bg-destructive/20 hover:text-destructive"
                          >
                            <Check aria-hidden="true" />
                            Remover e realocar
                          </Button>
                          <Button
                            size="xs"
                            variant="ghost"
                            onClick={() => {
                              setDeleteUsage(null);
                              setDeleteConfirmId(null);
                            }}
                          >
                            Cancelar
                          </Button>
                        </div>
                      </div>
                    )}

                    {isEditing && (
                      <form
                        aria-label={`Editar ${model.display_name}`}
                        className="grid gap-3 rounded-lg border p-3 md:grid-cols-2"
                        onSubmit={(event) => {
                          event.preventDefault();
                          void submitEdit(model);
                        }}
                      >
                        <div className="flex flex-col gap-1.5">
                          <Label htmlFor={`edit-display-${model.id}`}>
                            Nome de exibição
                          </Label>
                          <Input
                            id={`edit-display-${model.id}`}
                            value={editDisplayName}
                            onChange={(event) => setEditDisplayName(event.target.value)}
                            className="h-8 text-sm"
                          />
                        </div>
                        <div className="flex flex-col gap-1.5">
                          <Label htmlFor={`edit-base-${model.id}`}>Endpoint</Label>
                          <Input
                            id={`edit-base-${model.id}`}
                            value={editBaseUrl}
                            onChange={(event) => setEditBaseUrl(event.target.value)}
                            className="h-8 text-sm"
                          />
                        </div>
                        <div className="flex flex-col gap-1.5">
                          <Label htmlFor={`edit-key-${model.id}`}>
                            Nova chave de API (opcional)
                          </Label>
                          <Input
                            id={`edit-key-${model.id}`}
                            type="password"
                            autoComplete="off"
                            value={editApiKey}
                            onChange={(event) => setEditApiKey(event.target.value)}
                            placeholder={
                              model.has_api_key
                                ? "Configurada — informe para substituir"
                                : "Opcional"
                            }
                            className="h-8 text-sm"
                          />
                        </div>
                        <div className="flex items-end gap-3">
                          <label
                            htmlFor={`edit-default-${model.id}`}
                            className="flex items-center gap-2 text-sm select-none"
                          >
                            <input
                              id={`edit-default-${model.id}`}
                              type="checkbox"
                              className="size-4 accent-foreground"
                              checked={editIsDefault ?? model.is_default}
                              onChange={(event) =>
                                setEditIsDefault(event.target.checked)
                              }
                            />
                            Padrão
                          </label>
                          <Button size="xs" type="submit">
                            <Check aria-hidden="true" />
                            Salvar
                          </Button>
                        </div>
                      </form>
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
