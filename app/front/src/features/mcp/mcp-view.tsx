"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  BookOpen,
  KeyRound,
  Plug,
  Plus,
  RefreshCw,
  Server as ServerIcon,
  Trash2,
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
  createMcpServer,
  createMcpToken,
  deleteMcpServer,
  getMcpConfig,
  importMcpServerTools,
  listMcpServerTools,
  listMcpServers,
  listMcpTokens,
  revokeMcpToken,
  revokeToolPermission,
  testMcpServerConnection,
  updateMcpConfig,
  updateMcpServer,
  updateToolPermission,
  type McpConfig,
  type McpServer,
  type McpServerTool,
  type McpToken,
  type PermissionLevel,
} from "@/features/mcp/mcp.api";
import { MCP_GUIDES } from "@/features/mcp/guides";
import { ApiError } from "@/lib/http/client";

/**
 * Mensagens amigáveis por code de erro de domínio do backend; o corpo do
 * erro traz `message` descritivo, usado como fallback quando o code não
 * mapeia.
 */
const ERROR_MESSAGES: Record<string, string> = {
  invalid_url:
    "URL inválida: use http/https com endereço completo (sem credenciais nem fragmento).",
  mcp_vault_unavailable:
    "Credencial não pode ser salva: o cofre não está configurado (defina HANNA_MCP_CREDENTIAL_KEY).",
  connector_unreachable:
    "Não foi possível conectar ao servidor MCP (fora do ar ou endereço incorreto).",
  mcp_tool_name_conflict: "Já existe uma ferramenta com este nome na allowlist.",
};

const PERMISSION_OPTIONS: { value: PermissionLevel; label: string }[] = [
  { value: "LIVRE", label: "Livre — executa imediato" },
  { value: "CONDICIONADA", label: "Condicionada — executa com registro" },
  { value: "PROTEGIDA", label: "Protegida — exige aprovação" },
];

/**
 * Página MCP (integracoes-mcp — plano §7 passo 6): duas seções.
 *
 * - **Servidor MCP**: toggle de habilitação (camada do app + camada de
 *   deployment) e tokens bearer (criar/listar/revogar — segredo exibido
 *   1×);
 * - **Conectores**: CRUD de servidores MCP externos com teste de conexão
 *   e importação de ferramentas (classificação por annotation), ajuste/
 *   revogação de permissão por ferramenta (V-09) e guias GitHub/Jira/
 *   Figma (V-05).
 *
 * SDD: REQ-061, REQ-062, REQ-064, REQ-065, REQ-066, REQ-070, RN-027,
 * AC-076, AC-079, AC-081, AC-083
 */
export function McpView() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  // ── Servidor MCP: config + tokens ─────────────────────────────────
  const [config, setConfig] = useState<McpConfig | null>(null);
  const [configBusy, setConfigBusy] = useState(false);
  const [tokens, setTokens] = useState<McpToken[]>([]);
  const [tokensLoading, setTokensLoading] = useState(true);
  const [tokenLabel, setTokenLabel] = useState("");
  const [tokenSubmitting, setTokenSubmitting] = useState(false);
  /** Segredo do último token criado — exibido uma única vez (REQ-063). */
  const [lastCreatedToken, setLastCreatedToken] = useState<string | null>(null);
  const [busyTokenId, setBusyTokenId] = useState<string | null>(null);

  // ── Conectores ───────────────────────────────────────────────────
  const [servers, setServers] = useState<McpServer[]>([]);
  const [serversLoading, setServersLoading] = useState(true);
  const [serverName, setServerName] = useState("");
  const [serverUrl, setServerUrl] = useState("");
  const [serverCredential, setServerCredential] = useState("");
  const [serverSubmitting, setServerSubmitting] = useState(false);
  const [busyServerId, setBusyServerId] = useState<string | null>(null);
  const [expandedServerId, setExpandedServerId] = useState<string | null>(null);
  const [serverTools, setServerTools] = useState<Record<string, McpServerTool[]>>({});
  const [busyToolKey, setBusyToolKey] = useState<string | null>(null);

  // Cargas iniciais no mount (mesmo padrão de external-sites-view:
  // correntes `.then()/.catch()` com guarda `active`; os loaders nomeados
  // abaixo ficam para os refreshes pós-mutação em handlers de evento).
  useEffect(() => {
    let active = true;
    getMcpConfig()
      .then((response) => {
        if (active) {
          setConfig(response);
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
        setError("Não foi possível carregar a configuração do servidor.");
      });
    listMcpTokens()
      .then((response) => {
        if (active) {
          setTokens(response.items);
          setTokensLoading(false);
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
        setTokensLoading(false);
        setError("Não foi possível carregar os tokens do servidor.");
      });
    listMcpServers()
      .then((response) => {
        if (active) {
          setServers(response.items);
          setServersLoading(false);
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
        setServersLoading(false);
        setError("Não foi possível carregar os conectores.");
      });
    return () => {
      active = false;
    };
  }, [router]);

  function handleApiError(err: unknown, fallback: string) {
    if (err instanceof ApiError && err.status === 422) {
      setError(
        err.code !== null && err.code in ERROR_MESSAGES
          ? ERROR_MESSAGES[err.code]
          : err.detail,
      );
      return;
    }
    setError(fallback);
  }

  // Refreshes pós-mutação (handlers de evento — fora de effects).
  async function loadTokens() {
    try {
      const response = await listMcpTokens();
      setTokens(response.items);
    } catch {
      setError("Não foi possível recarregar os tokens do servidor.");
    }
  }

  async function loadServers() {
    try {
      const response = await listMcpServers();
      setServers(response.items);
    } catch {
      setError("Não foi possível recarregar os conectores.");
    }
  }

  // ── Ações: servidor MCP ───────────────────────────────────────────

  async function handleToggleConfig() {
    if (config === null) {
      return;
    }
    setConfigBusy(true);
    setError(null);
    setFeedback(null);
    try {
      const updated = await updateMcpConfig(!config.enabled);
      setConfig(updated);
      setFeedback(
        updated.enabled
          ? "Servidor MCP habilitado (na camada do app)."
          : "Servidor MCP desabilitado.",
      );
    } catch {
      setError("Não foi possível alterar a configuração do servidor.");
    } finally {
      setConfigBusy(false);
    }
  }

  async function handleCreateToken(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const label = tokenLabel.trim();
    if (label === "" || tokenSubmitting) {
      return;
    }
    setTokenSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      const created = await createMcpToken(label);
      setTokenLabel("");
      setLastCreatedToken(created.token);
      setFeedback(
        `Token "${created.label}" criado — copie o segredo agora; ele não será exibido novamente.`,
      );
      await loadTokens();
    } catch {
      setError("Não foi possível criar o token.");
    } finally {
      setTokenSubmitting(false);
    }
  }

  async function handleRevokeToken(token: McpToken) {
    setBusyTokenId(token.id);
    setError(null);
    setFeedback(null);
    try {
      await revokeMcpToken(token.id);
      setTokens((current) =>
        current.map((item) =>
          item.id === token.id ? { ...item, revoked: true } : item,
        ),
      );
      setFeedback(`Token "${token.label}" revogado.`);
    } catch {
      setError("Não foi possível revogar o token.");
    } finally {
      setBusyTokenId(null);
    }
  }

  // ── Ações: conectores ─────────────────────────────────────────────

  async function handleCreateServer(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = serverName.trim();
    const url = serverUrl.trim();
    const credential = serverCredential.trim();
    if (name === "" || url === "" || serverSubmitting) {
      return;
    }
    setServerSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      await createMcpServer({
        name,
        url,
        credential: credential === "" ? null : credential,
      });
      setServerName("");
      setServerUrl("");
      setServerCredential("");
      setFeedback(`Servidor "${name}" cadastrado.`);
      await loadServers();
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 409) {
        setError("Já existe um servidor com este nome.");
        return;
      }
      handleApiError(err, "Não foi possível cadastrar o servidor.");
    } finally {
      setServerSubmitting(false);
    }
  }

  async function handleToggleServer(server: McpServer) {
    setBusyServerId(server.id);
    setError(null);
    setFeedback(null);
    try {
      const updated = await updateMcpServer(server.id, {
        enabled: !server.enabled,
      });
      setServers((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setFeedback(
        updated.enabled
          ? `Servidor "${updated.name}" reativado.`
          : `Servidor "${updated.name}" desativado — as ferramentas param de ser disponibilizadas.`,
      );
    } catch {
      setError("Não foi possível alterar o estado do servidor.");
    } finally {
      setBusyServerId(null);
    }
  }

  async function handleDeleteServer(server: McpServer) {
    const confirmed = window.confirm(
      `Remover o servidor "${server.name}"? As ferramentas importadas, ` +
        "as permissões e o histórico de execuções são removidos em cascata.",
    );
    if (!confirmed) {
      return;
    }
    setBusyServerId(server.id);
    setError(null);
    setFeedback(null);
    try {
      await deleteMcpServer(server.id);
      setServers((current) => current.filter((item) => item.id !== server.id));
      if (expandedServerId === server.id) {
        setExpandedServerId(null);
      }
      setFeedback(`Servidor "${server.name}" removido.`);
    } catch {
      setError("Não foi possível remover o servidor.");
    } finally {
      setBusyServerId(null);
    }
  }

  async function handleTestConnection(server: McpServer) {
    setBusyServerId(server.id);
    setError(null);
    setFeedback(null);
    try {
      const result = await testMcpServerConnection(server.id);
      setFeedback(
        `Conexão com "${server.name}" ok — ${result.tool_count} ferramenta(s) descoberta(s).`,
      );
    } catch (err: unknown) {
      handleApiError(err, "Não foi possível testar a conexão.");
    } finally {
      setBusyServerId(null);
    }
  }

  async function handleImportTools(server: McpServer) {
    setBusyServerId(server.id);
    setError(null);
    setFeedback(null);
    try {
      const result = await importMcpServerTools(server.id);
      setFeedback(
        `${result.imported.length} ferramenta(s) importada(s) de "${server.name}" com classificação por annotation.`,
      );
      await refreshTools(server.id);
    } catch (err: unknown) {
      handleApiError(err, "Não foi possível importar as ferramentas.");
    } finally {
      setBusyServerId(null);
    }
  }

  async function refreshTools(serverId: string) {
    try {
      const response = await listMcpServerTools(serverId);
      setServerTools((current) => ({
        ...current,
        [serverId]: response.items,
      }));
    } catch {
      setError("Não foi possível carregar as ferramentas do servidor.");
    }
  }

  async function handleToggleTools(server: McpServer) {
    if (expandedServerId === server.id) {
      setExpandedServerId(null);
      return;
    }
    setExpandedServerId(server.id);
    await refreshTools(server.id);
  }

  async function handleChangePermission(
    serverId: string,
    tool: McpServerTool,
    permission: PermissionLevel,
  ) {
    const toolKey = `${tool.tool_id}`;
    setBusyToolKey(toolKey);
    setError(null);
    setFeedback(null);
    try {
      await updateToolPermission(tool.tool_id, permission);
      setServerTools((current) => ({
        ...current,
        [serverId]: (current[serverId] ?? []).map((item) =>
          item.tool_id === tool.tool_id ? { ...item, permission } : item,
        ),
      }));
      setFeedback(`Permissão de "${tool.name}" ajustada para ${permission}.`);
    } catch {
      setError("Não foi possível alterar a permissão da ferramenta.");
    } finally {
      setBusyToolKey(null);
    }
  }

  async function handleRevokePermission(serverId: string, tool: McpServerTool) {
    const confirmed = window.confirm(
      `Revogar a permissão de "${tool.name}"? A ferramenta deixa de ser ` +
        "disponibilizada aos agentes até uma nova permissão ser definida.",
    );
    if (!confirmed) {
      return;
    }
    setBusyToolKey(tool.tool_id);
    setError(null);
    setFeedback(null);
    try {
      await revokeToolPermission(tool.tool_id);
      setServerTools((current) => ({
        ...current,
        [serverId]: (current[serverId] ?? []).map((item) =>
          item.tool_id === tool.tool_id ? { ...item, permission: null } : item,
        ),
      }));
      setFeedback(`Permissão de "${tool.name}" revogada.`);
    } catch {
      setError("Não foi possível revogar a permissão da ferramenta.");
    } finally {
      setBusyToolKey(null);
    }
  }

  const serverEffective =
    config !== null && config.enabled && config.deployment_enabled;

  return (
    <div className="mx-auto w-full max-w-4xl flex-1 space-y-6 p-4 md:p-6">
      <PageHeader
        title="MCP"
        description="Exponha o HANNA como servidor MCP (somente leitura) e conecte servidores MCP externos — GitHub, Jira, Figma e outros."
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

      {/* ── Servidor MCP ─────────────────────────────────────────── */}
      <section aria-label="Servidor MCP" className="space-y-3">
        <h2 className="text-lg font-semibold">Servidor MCP</h2>

        <Card className="gap-0 py-0">
          <CardContent className="flex flex-wrap items-center gap-3 p-4">
            <div className="min-w-0 flex-1 space-y-0.5">
              <div className="flex items-center gap-2">
                <ServerIcon
                  aria-hidden="true"
                  className="size-4 text-muted-foreground"
                />
                <p className="font-medium">Servidor MCP da instância</p>
                {config !== null && (
                  <Badge variant={serverEffective ? "success" : "secondary"}>
                    {serverEffective ? "Ativo" : "Inativo"}
                  </Badge>
                )}
              </div>
              <p className="text-xs text-muted-foreground">
                Camada do app:{" "}
                {config === null
                  ? "carregando…"
                  : config.enabled
                    ? "habilitado"
                    : "desabilitado"}
                {" · "}
                Camada de deployment (env):{" "}
                {config === null
                  ? "…"
                  : config.deployment_enabled
                    ? "habilitado"
                    : "desabilitado"}
              </p>
              {config !== null && !config.deployment_enabled && (
                <p className="text-xs text-warning">
                  A camada de deployment está desligada (defina
                  HANNA_MCP_SERVER_ENABLED=true no ambiente) — o servidor só responde
                  com as duas camadas ligadas.
                </p>
              )}
            </div>
            <Button
              variant="outline"
              size="xs"
              disabled={configBusy || config === null}
              onClick={() => void handleToggleConfig()}
            >
              {config !== null && config.enabled ? "Desabilitar" : "Habilitar"}
            </Button>
          </CardContent>
        </Card>

        <Card className="gap-0 py-0">
          <CardContent className="space-y-3 p-4">
            <div className="flex items-center gap-2">
              <KeyRound aria-hidden="true" className="size-4 text-muted-foreground" />
              <p className="font-medium">Tokens de acesso</p>
            </div>
            <form
              onSubmit={(event) => void handleCreateToken(event)}
              aria-label="Novo token"
              className="flex flex-wrap items-end gap-3"
            >
              <div className="flex min-w-56 flex-1 flex-col gap-1.5">
                <Label htmlFor="token-label">Rótulo do token</Label>
                <Input
                  id="token-label"
                  name="label"
                  value={tokenLabel}
                  onChange={(event) => setTokenLabel(event.target.value)}
                  placeholder="Ex.: Claude Desktop"
                  maxLength={100}
                />
              </div>
              <Button type="submit" disabled={tokenSubmitting}>
                <Plus aria-hidden="true" />
                Criar token
              </Button>
            </form>
            {lastCreatedToken !== null && (
              <div
                role="status"
                className="rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm"
              >
                <p className="font-medium">
                  Token criado — copie o segredo agora. Ele não será exibido novamente.
                </p>
                <code className="block break-all text-xs">{lastCreatedToken}</code>
                <Button
                  variant="ghost"
                  size="xs"
                  className="mt-1"
                  onClick={() => setLastCreatedToken(null)}
                >
                  Já copiei
                </Button>
              </div>
            )}
            <ul aria-label="Lista de tokens" className="space-y-2">
              {tokensLoading ? (
                <li aria-hidden="true">
                  <Skeleton className="h-10" />
                </li>
              ) : tokens.length === 0 ? (
                <li>
                  <EmptyState
                    icon={KeyRound}
                    title="Nenhum token"
                    description="Crie um token para permitir que clientes MCP se conectem ao servidor."
                  />
                </li>
              ) : (
                tokens.map((token) => (
                  <li key={token.id}>
                    <Card size="sm">
                      <CardContent className="flex items-center gap-3">
                        <div className="min-w-0 flex-1 space-y-0.5">
                          <div className="flex items-center gap-2">
                            <p className="truncate font-medium">{token.label}</p>
                            <Badge variant={token.revoked ? "secondary" : "success"}>
                              {token.revoked ? "Revogado" : "Ativo"}
                            </Badge>
                          </div>
                          <p className="text-xs text-muted-foreground">
                            Criado em{" "}
                            {new Date(token.created_at).toLocaleString("pt-BR")}
                          </p>
                        </div>
                        {!token.revoked && (
                          <Button
                            variant="destructive"
                            size="xs"
                            disabled={busyTokenId === token.id}
                            aria-label={`Revogar token ${token.label}`}
                            onClick={() => void handleRevokeToken(token)}
                          >
                            <Trash2 aria-hidden="true" />
                            Revogar
                          </Button>
                        )}
                      </CardContent>
                    </Card>
                  </li>
                ))
              )}
            </ul>
          </CardContent>
        </Card>
      </section>

      {/* ── Conectores externos ──────────────────────────────────── */}
      <section aria-label="Conectores externos" className="space-y-3">
        <h2 className="text-lg font-semibold">Conectores externos</h2>

        <Card className="gap-0 py-0">
          <form
            onSubmit={(event) => void handleCreateServer(event)}
            aria-label="Novo conector"
            className="flex flex-wrap items-end gap-3 p-4"
          >
            <div className="flex min-w-48 flex-1 flex-col gap-1.5">
              <Label htmlFor="server-name">Nome</Label>
              <Input
                id="server-name"
                name="name"
                value={serverName}
                onChange={(event) => setServerName(event.target.value)}
                placeholder="Ex.: Meu GitHub"
                maxLength={100}
              />
            </div>
            <div className="flex min-w-64 flex-[2] flex-col gap-1.5">
              <Label htmlFor="server-url">URL do servidor MCP</Label>
              <Input
                id="server-url"
                name="url"
                type="url"
                value={serverUrl}
                onChange={(event) => setServerUrl(event.target.value)}
                placeholder="https://exemplo.com/mcp"
              />
            </div>
            <div className="flex min-w-48 flex-1 flex-col gap-1.5">
              <Label htmlFor="server-credential">Credencial (opcional)</Label>
              <Input
                id="server-credential"
                name="credential"
                type="password"
                value={serverCredential}
                onChange={(event) => setServerCredential(event.target.value)}
                placeholder="Token/bearer do serviço"
                autoComplete="off"
              />
            </div>
            <Button type="submit" disabled={serverSubmitting}>
              <Plus aria-hidden="true" />
              Cadastrar servidor
            </Button>
          </form>
        </Card>

        <ul aria-label="Lista de servidores MCP externos" className="space-y-2">
          {serversLoading ? (
            <li aria-hidden="true">
              <Skeleton className="h-16" />
            </li>
          ) : servers.length === 0 ? (
            <li>
              <EmptyState
                icon={Plug}
                title="Nenhum conector"
                description="Cadastre um servidor MCP externo (ou siga um dos guias abaixo) para importar ferramentas."
              />
            </li>
          ) : (
            servers.map((server) => (
              <li key={server.id}>
                <Card size="sm">
                  <CardContent className="space-y-2">
                    <div className="flex flex-wrap items-center gap-3">
                      <div className="min-w-0 flex-1 space-y-0.5">
                        <div className="flex items-center gap-2">
                          <p className="truncate font-medium">{server.name}</p>
                          <Badge variant={server.enabled ? "success" : "secondary"}>
                            {server.enabled ? "Ativo" : "Inativo"}
                          </Badge>
                          {server.has_credential && (
                            <Badge variant="outline">com credencial</Badge>
                          )}
                        </div>
                        <p
                          className="truncate text-xs text-muted-foreground"
                          title={server.url}
                        >
                          <code>{server.url}</code>
                        </p>
                      </div>
                      <Button
                        variant="outline"
                        size="xs"
                        disabled={busyServerId === server.id}
                        aria-label={`Testar conexão com ${server.name}`}
                        onClick={() => void handleTestConnection(server)}
                      >
                        <RefreshCw aria-hidden="true" />
                        Testar
                      </Button>
                      <Button
                        variant="outline"
                        size="xs"
                        disabled={busyServerId === server.id}
                        aria-label={`Importar ferramentas de ${server.name}`}
                        onClick={() => void handleImportTools(server)}
                      >
                        <Plus aria-hidden="true" />
                        Importar
                      </Button>
                      <Button
                        variant="outline"
                        size="xs"
                        disabled={busyServerId === server.id}
                        aria-label={
                          server.enabled
                            ? `Desativar servidor ${server.name}`
                            : `Reativar servidor ${server.name}`
                        }
                        onClick={() => void handleToggleServer(server)}
                      >
                        {server.enabled ? "Desativar" : "Reativar"}
                      </Button>
                      <Button
                        variant="destructive"
                        size="xs"
                        disabled={busyServerId === server.id}
                        aria-label={`Remover servidor ${server.name}`}
                        onClick={() => void handleDeleteServer(server)}
                      >
                        <Trash2 aria-hidden="true" />
                        Remover
                      </Button>
                      <Button
                        variant="ghost"
                        size="xs"
                        aria-expanded={expandedServerId === server.id}
                        aria-label={`Ver ferramentas de ${server.name}`}
                        onClick={() => void handleToggleTools(server)}
                      >
                        {expandedServerId === server.id
                          ? "Ocultar ferramentas"
                          : "Ver ferramentas"}
                      </Button>
                    </div>

                    {expandedServerId === server.id && (
                      <div
                        aria-label={`Ferramentas de ${server.name}`}
                        className="space-y-1.5 border-t pt-2"
                      >
                        {(serverTools[server.id] ?? []).length === 0 ? (
                          <p className="text-xs text-muted-foreground">
                            Nenhuma ferramenta importada ainda — use
                            &quot;Importar&quot; para descobrir as ferramentas do
                            servidor.
                          </p>
                        ) : (
                          (serverTools[server.id] ?? []).map((tool) => (
                            <div
                              key={tool.tool_id}
                              className="flex flex-wrap items-center gap-2 rounded-lg border px-3 py-2"
                            >
                              <div className="min-w-0 flex-1">
                                <p className="truncate text-sm font-medium">
                                  {tool.name}
                                </p>
                                <p className="truncate text-xs text-muted-foreground">
                                  {tool.external_name}
                                  {!tool.enabled && " · desabilitada"}
                                  {tool.permission === null && " · permissão revogada"}
                                </p>
                              </div>
                              <Label
                                htmlFor={`permission-${tool.tool_id}`}
                                className="sr-only"
                              >
                                Permissão de {tool.name}
                              </Label>
                              <Select
                                id={`permission-${tool.tool_id}`}
                                value={tool.permission ?? ""}
                                disabled={
                                  busyToolKey === tool.tool_id ||
                                  tool.permission === null
                                }
                                aria-label={`Permissão de ${tool.name}`}
                                onChange={(event) =>
                                  void handleChangePermission(
                                    server.id,
                                    tool,
                                    event.target.value as PermissionLevel,
                                  )
                                }
                              >
                                {tool.permission === null && (
                                  <option value="" disabled>
                                    Revogada
                                  </option>
                                )}
                                {PERMISSION_OPTIONS.map((option) => (
                                  <option key={option.value} value={option.value}>
                                    {option.label}
                                  </option>
                                ))}
                              </Select>
                              {tool.permission !== null && (
                                <Button
                                  variant="outline"
                                  size="xs"
                                  disabled={busyToolKey === tool.tool_id}
                                  aria-label={`Revogar permissão de ${tool.name}`}
                                  onClick={() =>
                                    void handleRevokePermission(server.id, tool)
                                  }
                                >
                                  Revogar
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
      </section>

      {/* ── Guias ────────────────────────────────────────────────── */}
      <section aria-label="Guias de conexão" className="space-y-3">
        <h2 className="text-lg font-semibold">Guias de conexão</h2>
        <ul aria-label="Guias de servidores MCP" className="space-y-2">
          {MCP_GUIDES.map((guide) => (
            <li key={guide.id}>
              <Card size="sm">
                <CardContent className="space-y-2 p-4">
                  <div className="flex items-center gap-2">
                    <BookOpen
                      aria-hidden="true"
                      className="size-4 text-muted-foreground"
                    />
                    <p className="font-medium">{guide.name}</p>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    <code>{guide.url}</code> — {guide.transport}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Autenticação: {guide.auth}
                  </p>
                  <ol
                    aria-label={`Passos para ${guide.name}`}
                    className="list-decimal space-y-0.5 pl-5 text-xs"
                  >
                    {guide.steps.map((step) => (
                      <li key={step}>{step}</li>
                    ))}
                  </ol>
                  {guide.notes.length > 0 && (
                    <ul
                      aria-label={`Observações para ${guide.name}`}
                      className="list-disc space-y-0.5 pl-5 text-xs text-muted-foreground"
                    >
                      {guide.notes.map((note) => (
                        <li key={note}>{note}</li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
