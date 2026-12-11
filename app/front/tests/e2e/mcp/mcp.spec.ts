import { expect, test } from "@playwright/test";

import { uniqueSuffix } from "../utils/test-data";

/**
 * Página MCP (integracoes-mcp — plano §7 passo 6): servidor MCP
 * (toggle + tokens com segredo exibido 1×) e conectores externos (CRUD,
 * credencial nunca exibida, URL inválida com mensagem clara, guias
 * GitHub/Jira/Figma com os endpoints corretos — V-05).
 *
 * Executa contra a pilha real (API em http://localhost:8001); o toggle de
 * configuração é restaurado ao final para não deixar efeito colateral.
 *
 * SDD: REQ-062, REQ-063, REQ-064, REQ-065, REQ-068, AC-076, AC-079,
 * AC-081, AC-083
 */

const GITHUB_URL = "https://api.githubcopilot.com/mcp/";
const JIRA_URL = "https://mcp.atlassian.com/v1/mcp";
const FIGMA_URL = "http://127.0.0.1:3845/mcp";

test("deve criar e revogar um token do servidor MCP", async ({ page }) => {
  const suffix = uniqueSuffix();
  const label = `Token E2E ${suffix}`;

  // Arrange — navegação autenticada até a seção MCP.
  await page.goto("/mcp");

  // Act — criação do token (AC-076: segredo exibido 1×).
  await page.getByLabel("Rótulo do token").fill(label);
  await page.getByRole("button", { name: "Criar token" }).click();

  // Assert — feedback de sucesso e o segredo visível uma única vez.
  await expect(
    page.getByText(`Token "${label}" criado — copie o segredo agora`, {
      exact: false,
    }),
  ).toBeVisible();
  const secretBox = page.locator('[role="status"] code');
  await expect(secretBox).toBeVisible();
  const secret = (await secretBox.textContent()) ?? "";
  expect(secret.length).toBeGreaterThan(10);

  // Assert — o segredo não reaparece na listagem de tokens (RNF-015).
  const tokenList = page.getByRole("list", { name: "Lista de tokens" });
  await expect(tokenList).not.toContainText(secret);

  // Act — revogação (AC-076: token revogado deixa de validar).
  await page.getByRole("button", { name: `Revogar token ${label}` }).click();
  await expect(page.getByText(`Token "${label}" revogado.`)).toBeVisible();
  const item = page
    .getByRole("list", { name: "Lista de tokens" })
    .getByRole("listitem")
    .filter({ hasText: label });
  await expect(item).toContainText("Revogado");
});

test("deve exibir os guias GitHub/Jira/Figma com os endpoints corretos", async ({
  page,
}) => {
  // Arrange.
  await page.goto("/mcp");

  // Assert — AC-079: guia presente na UI (guides.ts — V-05).
  const guides = page.getByRole("list", { name: "Guias de servidores MCP" });
  await expect(guides).toBeVisible();

  // GitHub — servidor remoto hospedado + variante read-only.
  await expect(guides.getByText("GitHub", { exact: true })).toBeVisible();
  await expect(guides.locator("code", { hasText: GITHUB_URL })).toHaveCount(1);
  await expect(guides.getByText("readonly")).toBeVisible();

  // Jira — Remote MCP Server oficial (legado descontinuado).
  await expect(guides.getByText("Jira (Atlassian)")).toBeVisible();
  await expect(guides.locator("code", { hasText: JIRA_URL })).toHaveCount(1);
  await expect(guides.getByText("descontinuado em 2026-06-30")).toBeVisible();

  // Figma — app desktop local + nota host.docker.internal para contêiner.
  await expect(guides.getByText("Figma (Dev Mode)")).toBeVisible();
  await expect(guides.locator("code", { hasText: FIGMA_URL })).toHaveCount(1);
  await expect(guides.getByText("host.docker.internal").first()).toBeVisible();
});

test("deve cadastrar e remover um conector sem expor a credencial", async ({
  page,
}) => {
  const suffix = uniqueSuffix();
  const name = `Conector E2E ${suffix}`;
  const credential = `e2e-cred-${suffix}`;

  // Arrange.
  await page.goto("/mcp");

  // Act — cadastro com URL válida (http local, porta descartável — sem
  // tráfego externo) e credencial opcional (REQ-065/REQ-068).
  await page.getByLabel("Nome").fill(name);
  await page.getByLabel("URL do servidor MCP").fill("http://127.0.0.1:9/mcp");
  await page.getByLabel("Credencial (opcional)").fill(credential);
  await page.getByRole("button", { name: "Cadastrar servidor" }).click();

  // Assert — feedback e item na listagem, ativo e com credencial.
  await expect(page.getByText(`Servidor "${name}" cadastrado.`)).toBeVisible();
  const item = page
    .getByRole("list", { name: "Lista de servidores MCP externos" })
    .getByRole("listitem")
    .filter({ hasText: name });
  await expect(item).toBeVisible();
  await expect(item).toContainText("Ativo");
  await expect(item).toContainText("com credencial");

  // Assert — AC-081: a credencial nunca aparece na interface.
  await expect(page.getByText(credential)).toHaveCount(0);

  // Act — remoção física com confirmação (cascade documentado).
  page.once("dialog", (dialog) => {
    expect(dialog.type()).toBe("confirm");
    void dialog.accept();
  });
  await item.getByRole("button", { name: `Remover servidor ${name}` }).click();

  // Assert — conector removido da lista.
  await expect(item).toBeHidden();
});

test("deve exibir erro de validação para URL inválida", async ({ page }) => {
  // Arrange.
  await page.goto("/mcp");

  // Act — URL com credencial embutida (user:pass@) passa na validação
  // HTML5 do input mas é rejeitada pelo backend (422 invalid_url — V-07;
  // valores malformados como "abc" nem chegam ao backend, o browser
  // bloqueia o submit no client).
  await page.getByLabel("Nome").fill("Conector inválido E2E");
  await page
    .getByLabel("URL do servidor MCP")
    .fill("https://usuario:senha@exemplo.com/mcp");
  await page.getByRole("button", { name: "Cadastrar servidor" }).click();

  // Assert — mensagem amigável do mapeamento de erros na UI (escopo `main`
  // segue o padrão de sites-manage.spec.ts — evita o route-announcer do
  // Next, que também tem role=alert).
  await expect(page.locator("main").getByRole("alert")).toContainText("URL inválida");
});

test("deve alternar a habilitação do servidor MCP e restaurar o estado", async ({
  page,
}) => {
  // Arrange.
  await page.goto("/mcp");
  const toggle = page.getByRole("button", {
    name: /^(Habilitar|Desabilitar)$/,
  });
  // O botão mostra "Desabilitar" quando o servidor está habilitado.
  const wasEnabled = (await toggle.textContent()) === "Desabilitar";

  // Act — alterna uma vez (a camada do app responde imediatamente).
  await toggle.click();

  try {
    // Assert — feedback na camada do app.
    await expect(
      page.getByRole("status").filter({ hasText: "camada do app" }),
    ).toBeVisible();
  } finally {
    // Act — restaura o estado original mesmo se a asserção falhar (a pilha
    // é compartilhada entre execuções — revisão independente, SUGGESTION 3).
    await page
      .getByRole("button", {
        name: wasEnabled ? "Habilitar" : "Desabilitar",
      })
      .click();
    await expect(
      page.getByRole("status").filter({ hasText: "Servidor MCP" }),
    ).toBeVisible();
  }
});
