import { McpView } from "@/features/mcp/mcp-view";

export const metadata = {
  title: "HANNA — MCP",
};

// MCP (integracoes-mcp — plano §5.1/§7 passo 6): página do servidor MCP
// (toggle + tokens) e dos conectores externos (CRUD/ferramentas/guias);
// sem regra de negócio (padrão das páginas do grupo `(shell)`).
//
// SDD: REQ-061, REQ-062, REQ-064, REQ-065, REQ-066, AC-079
export default function McpPage() {
  return <McpView />;
}
