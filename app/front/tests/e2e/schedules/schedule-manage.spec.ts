import { expect, test } from "@playwright/test";

import { uniqueSuffix } from "../utils/test-data";

/**
 * Gerenciamento de agendamentos (agendamentos-tarefas — plano §5):
 * criar rotina com cron + timezone, acompanhar estado, pausar/cancelar e
 * consultar histórico de execuções. Acesso externo permanece opt-in;
 * com "Site permitido", seleciona site da allowlist do usuário.
 *
 * SDD: REQ-016, REQ-019, REQ-020, AC-027, AC-031, AC-032,
 *      REQ-025, REQ-026, AC-039
 */

test("deve criar, pausar e cancelar um agendamento", async ({ page }) => {
  const suffix = uniqueSuffix();
  const title = `Agendamento E2E ${suffix}`;

  // Arrange — navegação pela sidebar autenticada.
  await page.goto("/schedules");

  // Act — criar agendamento com cron e timezone.
  await page.getByLabel("Título").fill(title);
  await page.getByLabel("Cron").fill("0 9 * * *");
  await page.getByLabel("Timezone (IANA)").fill("America/Sao_Paulo");
  await page.getByLabel("Instruções").fill("Resumo diário de teste E2E.");
  await page.getByRole("button", { name: "Criar agendamento" }).click();

  // Assert — visível como ATIVO com cron, timezone e próxima execução.
  const item = page.getByRole("listitem").filter({ hasText: title });
  await expect(item).toBeVisible();
  await expect(item).toContainText("Ativo");
  await expect(item).toContainText("0 9 * * *");
  await expect(item).toContainText("America/Sao_Paulo");
  await expect(item).toContainText("próxima:");

  // Act — histórico expandido mostra o estado inicial (sem execuções).
  await item.getByRole("button", { name: `Ver histórico de ${title}` }).click();
  await expect(item).toContainText("Nenhuma execução registrada ainda.");

  // Act — pausar (ATIVO → PAUSADO — AC-031).
  await item.getByRole("button", { name: "Pausar" }).click();
  await expect(item).toContainText("Pausado");

  // Act — cancelar (PAUSADO → CANCELADO — terminal).
  await item.getByRole("button", { name: "Cancelar" }).click();
  await expect(item).toContainText("Cancelado");

  // Cleanup — CANCELADO é terminal; permanece no histórico da lista.
  await expect(item).toBeVisible();
});

test("deve editar um agendamento existente", async ({ page }) => {
  const suffix = uniqueSuffix();
  const title = `Agendamento editável ${suffix}`;

  // Arrange — cria o agendamento.
  await page.goto("/schedules");
  await page.getByLabel("Título").fill(title);
  await page.getByLabel("Cron").fill("0 9 * * *");
  await page.getByRole("button", { name: "Criar agendamento" }).click();
  const item = page.getByRole("listitem").filter({ hasText: title });
  await expect(item).toBeVisible();

  // Act — edita título e cron (V-01: PATCH recalcula next_run_at).
  await item.getByRole("button", { name: `Editar agendamento ${title}` }).click();
  await page.getByLabel("Título").fill(`${title} v2`);
  await page.getByLabel("Cron").fill("30 18 * * *");
  await page.getByRole("button", { name: "Salvar alterações" }).click();

  // Assert — dados atualizados visíveis.
  const updated = page.getByRole("listitem").filter({ hasText: `${title} v2` });
  await expect(updated).toBeVisible();
  await expect(updated).toContainText("30 18 * * *");
  await expect(updated).toContainText("Ativo");

  // Cleanup — cancela (CANCELADO é terminal; permanece no histórico).
  await updated.getByRole("button", { name: "Cancelar" }).click();
  await expect(updated).toContainText("Cancelado");
});

test("deve recusar cron inválido com mensagem de validação", async ({ page }) => {
  const suffix = uniqueSuffix();
  const title = `Agendamento inválido ${suffix}`;

  // Arrange.
  await page.goto("/schedules");

  // Act — cron que o backend rejeita (fonte de verdade: croniter).
  await page.getByLabel("Título").fill(title);
  await page.getByLabel("Cron").fill("todo dia às 9");
  await page.getByRole("button", { name: "Criar agendamento" }).click();

  // Assert — 422 tratado com mensagem amigável e nada criado.
  await expect(
    page.getByText("Verifique o cron e o timezone informados."),
  ).toBeVisible();
  await expect(page.getByRole("listitem").filter({ hasText: title })).toHaveCount(0);
});

test("acesso externo começa desligado por padrão", async ({ page }) => {
  // Arrange.
  await page.goto("/schedules");

  // Assert — o formulário não pré-seleciona nenhum provedor externo
  // (opt-in explícito — AC-029).
  await expect(page.getByLabel("Acesso externo")).toHaveValue("");
});

test("deve criar agendamento com acesso externo via site permitido", async ({
  page,
}) => {
  const suffix = uniqueSuffix();
  const title = `Agendamento com site ${suffix}`;
  const siteName = `Site do agendamento ${suffix}`;

  // Arrange — cadastra o site permitido na allowlist (REQ-022).
  await page.goto("/external-sites");
  await page.getByLabel("Nome").fill(siteName);
  await page.getByLabel("URL (https://)").fill("https://93.184.216.34/api/dados");
  await page.getByRole("button", { name: "Cadastrar site" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: siteName })).toBeVisible();

  // Act — cria agendamento com opt-in explícito para o site (REQ-025/026).
  await page.goto("/schedules");
  await page.getByLabel("Título").fill(title);
  await page.getByLabel("Cron").fill("0 9 * * *");
  await page.getByLabel("Acesso externo").selectOption("site");
  await page.getByLabel("Site permitido").selectOption({ label: siteName });
  await page.getByRole("button", { name: "Criar agendamento" }).click();

  // Assert — agendamento ativo com badge de acesso externo.
  const item = page.getByRole("listitem").filter({ hasText: title });
  await expect(item).toBeVisible();
  await expect(item).toContainText("Ativo");
  await expect(item).toContainText("externo: Site permitido");

  // Act — remove o site da allowlist com confirmação (AC-039: sem FK, o
  // agendamento permanece — RN-019).
  await page.goto("/external-sites");
  page.once("dialog", (dialog) => void dialog.accept());
  await page.getByRole("button", { name: `Remover site ${siteName}` }).click();

  // Assert — site removido e agendamento existente continua visível.
  await expect(page.getByRole("listitem").filter({ hasText: siteName })).toHaveCount(0);
  await page.goto("/schedules");
  await expect(page.getByRole("listitem").filter({ hasText: title })).toContainText(
    "externo: Site permitido",
  );

  // Cleanup — cancela o agendamento (CANCELADO é terminal).
  await page
    .getByRole("listitem")
    .filter({ hasText: title })
    .getByRole("button", { name: "Cancelar" })
    .click();
});
