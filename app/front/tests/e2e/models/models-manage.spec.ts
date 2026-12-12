import { expect, test } from "@playwright/test";

import { uniqueSuffix } from "../utils/test-data";

/**
 * Página `/models` — menu agrupado (REQ-071/AC-085) e gestão do
 * registry de modelos (REQ-072/073/078/AC-086/AC-094).
 *
 * SDD: REQ-071, REQ-072, REQ-073, REQ-078, AC-085, AC-086, AC-094
 */

test("menu agrupado exibe as seções e itens de REQ-071", async ({ page }) => {
  // Arrange — qualquer rota autenticada renderiza o shell.
  await page.goto("/dashboard");

  // Assert — as 5 seções com títulos visíveis (sidebar desktop).
  const nav = page.getByRole("navigation", { name: "Navegação principal" });
  for (const section of [
    "Principal",
    "Operação",
    "Dados & Agentes",
    "Integrações",
    "Sistema",
  ]) {
    await expect(nav.getByRole("heading", { name: section })).toBeVisible();
  }

  // Assert — itens exatos de cada seção (REQ-071).
  const expectedItems: Array<[string, string]> = [
    ["Principal", "Dashboard"],
    ["Principal", "Chat"],
    ["Operação", "Tarefas"],
    ["Operação", "Agendamentos"],
    ["Operação", "Aprovações"],
    ["Operação", "Atividades"],
    ["Dados & Agentes", "Memória"],
    ["Dados & Agentes", "Agentes"],
    ["Integrações", "MCP"],
    ["Integrações", "Sites permitidos"],
    ["Sistema", "Backup"],
    ["Sistema", "Modelos"],
  ];
  for (const [, label] of expectedItems) {
    await expect(nav.getByRole("link", { name: label })).toBeVisible();
  }

  // Assert — a nova rota /models é acessível (AC-085).
  await nav.getByRole("link", { name: "Modelos" }).click();
  await expect(page).toHaveURL(/\/models/);
  await expect(page.getByRole("heading", { name: "Modelos", level: 1 })).toBeVisible();
});

test("deve cadastrar um modelo genérico e removê-lo", async ({ page }) => {
  const suffix = uniqueSuffix();
  const name = `modelo-e2e-${suffix}`;
  const displayName = `Modelo E2E ${suffix}`;

  // Arrange.
  await page.goto("/models");

  // Act — cadastro genérico com endpoint loopback (RN-034: aceito).
  await page.getByRole("button", { name: "Novo modelo" }).click();
  await page.getByLabel("Nome interno").fill(name);
  await page.getByLabel("Nome de exibição").fill(displayName);
  await page.getByLabel("Endpoint").fill("http://127.0.0.1:8080/v1");
  await page.getByRole("button", { name: "Cadastrar" }).click();

  // Assert — modelo aparece na listagem (AC-086).
  const item = page.getByRole("listitem").filter({ hasText: displayName });
  await expect(item).toBeVisible();
  await expect(item).toContainText(name);
  await expect(item).toContainText("OpenAI-compatible");

  // Assert — sem erro observável após o cadastro.
  await expect(page.locator("main p[role='alert']")).toHaveCount(0);

  // Act — remoção (nenhuma conversa usa o modelo: sem aviso de realocação).
  await item.getByRole("button", { name: `Remover ${displayName}` }).click();

  // Assert — modelo removido da listagem.
  await expect(item).toBeHidden();
});

test("remoção do modelo padrão é bloqueada com orientação", async ({ page }) => {
  const suffix = uniqueSuffix();
  const helperName = `modelo-ajudante-${suffix}`;

  // Arrange — garante um segundo modelo (o bloqueio exige "outros modelos").
  await page.goto("/models");
  await page.getByRole("button", { name: "Novo modelo" }).click();
  await page.getByLabel("Nome interno").fill(helperName);
  await page.getByLabel("Endpoint").fill("http://127.0.0.1:8080/v1");
  await page.getByRole("button", { name: "Cadastrar" }).click();
  const helperItem = page.getByRole("listitem").filter({ hasText: helperName });
  await expect(helperItem).toBeVisible();

  // Act — tenta remover o modelo padrão havendo outros modelos: com
  // conversas em uso, a UI mostra o aviso de realocação e a remoção
  // confirmada é recusada pelo backend com orientação (AC-094/RN-031).
  const defaultItem = page.getByRole("listitem").filter({ hasText: "Padrão" }).first();
  await expect(defaultItem).toBeVisible();
  await defaultItem.getByRole("button", { name: /^Remover/ }).click();
  await defaultItem.getByRole("button", { name: "Remover e realocar" }).click();

  // Assert — recusa com mensagem clara orientando marcar outro padrão.
  await expect(page.locator("main p[role='alert']")).toContainText(
    /padrão não pode ser removido/i,
  );
  await expect(defaultItem).toBeVisible();

  // Cleanup — remove o modelo ajudante criado (sem conversas em uso:
  // remoção direta, sem painel de confirmação).
  await helperItem.getByRole("button", { name: `Remover ${helperName}` }).click();
  await expect(helperItem).toBeHidden();
});

test("modelo Copilot oferece conexão GitHub com gating fail-closed", async ({
  page,
}) => {
  // SDD: REQ-080, AC-097, QA-002 (opt-in desligado → mensagem clara)
  const suffix = uniqueSuffix();
  const name = `copilot-e2e-${suffix}`;
  const displayName = `Copilot E2E ${suffix}`;

  // Arrange — cadastro de modelo do preset GitHub Copilot (AC-096).
  await page.goto("/models");
  await page.getByRole("button", { name: "Novo modelo" }).click();
  await page.getByLabel("Preset de provedor").selectOption("copilot");
  await page.getByLabel("Nome interno").fill(name);
  await page.getByLabel("Nome de exibição").fill(displayName);
  await page.getByRole("button", { name: "Cadastrar" }).click();

  const item = page.getByRole("listitem").filter({ hasText: displayName });
  await expect(item).toBeVisible();

  // Assert — botão de conexão disponível para o provedor Copilot.
  const connectButton = item.getByRole("button", {
    name: `Conectar ${displayName} com GitHub`,
  });
  await expect(connectButton).toBeVisible();

  // Act — clique com o opt-in de device flow DESLIGADO no ambiente de
  // teste (default fail-closed; o completo fluxo com GitHub real exige
  // autorização humana e está coberto nos testes de backend).
  await connectButton.click();

  // Assert — mensagem clara orientando a ativação explícita (AC-097).
  await expect(page.locator("main p[role='alert']")).toContainText(/desativada/i);

  // Cleanup — remove o modelo de teste (sem conversas em uso).
  await item.getByRole("button", { name: `Remover ${displayName}` }).click();
  await expect(item).toBeHidden();
});
