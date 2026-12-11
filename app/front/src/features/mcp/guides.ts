/**
 * Guias de conexão dos servidores MCP externos pré-configurados
 * (integracoes-mcp — decisão 3: somente servidores oficiais/first-party,
 * no caminho HTTP; nenhum servidor de terceiros embutido).
 *
 * Os fatos de endpoint/transporte/auth abaixo são os verificados na
 * plan-validation §2.5 (ressalva V-05) e no §0 decisão 3 do plano:
 *
 * SDD: REQ-065, AC-079 (guia presente na UI), QO-003, decisão 3, V-05
 */

export interface McpGuide {
  /** Identificador estável do guia (usado em testes/telemetria de UI). */
  id: "github" | "jira" | "figma";
  /** Nome do serviço exibido na UI. */
  name: string;
  /** URL do servidor MCP a informar no cadastro do conector. */
  url: string;
  /** Camada de transporte/protocolo do servidor. */
  transport: string;
  /** Como autenticar (credencial informada no cadastro do conector). */
  auth: string;
  /** Observações relevantes (variantes, descontinuações, contêineres). */
  notes: string[];
  /** Passo a passo resumido para o dono seguir no serviço de destino. */
  steps: string[];
}

export const MCP_GUIDES: readonly McpGuide[] = [
  {
    id: "github",
    name: "GitHub",
    url: "https://api.githubcopilot.com/mcp/",
    transport: "Streamable HTTP (servidor remoto hospedado pela GitHub)",
    auth: "Bearer token — use um Personal Access Token (PAT) do GitHub",
    notes: [
      "Existe a variante read-only em https://api.githubcopilot.com/mcp/readonly — prefira-a quando bastar leitura.",
      "O repositório open-source github/github-mcp-server usa transporte stdio (container local) e não se encaixa no conector v1 (HTTP).",
    ],
    steps: [
      "No GitHub, crie um Personal Access Token (Settings → Developer settings → Personal access tokens) com os escopos desejados.",
      "Copie o token e informe-o como credencial do conector na HANNA.",
      "Cadastre o servidor com a URL https://api.githubcopilot.com/mcp/ e teste a conexão.",
      "Importe as ferramentas e ajuste a permissão de cada uma (Livre/Condicionada/Protegida).",
    ],
  },
  {
    id: "jira",
    name: "Jira (Atlassian)",
    url: "https://mcp.atlassian.com/v1/mcp",
    transport: "Streamable HTTP (Remote MCP Server oficial da Atlassian)",
    auth: "OAuth 2.1 ou API token via Basic (email:token)",
    notes: [
      "O endpoint legado /v1/sse foi descontinuado em 2026-06-30 — use apenas /v1/mcp.",
      "Com API token, a credencial é a senha no formato email:token (Basic).",
    ],
    steps: [
      "Na Atlassian, gere um API token (ID Atlassian → Security → API tokens).",
      "Cadastre o conector com a URL https://mcp.atlassian.com/v1/mcp e a credencial no formato email:token (ou configure OAuth 2.1 conforme o servidor).",
      "Teste a conexão e importe as ferramentas.",
      "Ajuste a permissão de cada ferramenta antes de uso em chat.",
    ],
  },
  {
    id: "figma",
    name: "Figma (Dev Mode)",
    url: "http://127.0.0.1:3845/mcp",
    transport: "Streamable HTTP (Dev Mode MCP Server — app desktop local)",
    auth: "Sem autenticação (servidor local do app desktop)",
    notes: [
      "Requer o app desktop do Figma em execução com o Dev Mode MCP Server ativo (Preferences → Enable Dev Mode MCP Server).",
      "Se a HANNA rodar em contêiner, o servidor não fica em 127.0.0.1 do contêiner — informe http://host.docker.internal:3845/mcp.",
    ],
    steps: [
      "Abra o app desktop do Figma e ative o Dev Mode MCP Server.",
      "Confirme que ele escuta em http://127.0.0.1:3845/mcp.",
      "Cadastre o conector com essa URL (sem credencial) — ou host.docker.internal se a HANNA estiver em contêiner.",
      "Teste a conexão e importe as ferramentas.",
    ],
  },
] as const;
