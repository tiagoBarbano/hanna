import { expect, test } from "@playwright/test";

import { uniqueSuffix } from "../utils/test-data";

/**
 * Gerenciamento de tarefas (REQ-011 — AC-012): criar com prioridade,
 * prazo e categoria; acompanhar status; excluir. Prazo não pode ser
 * data passada (decisão do Product Owner em 2026-12-07).
 *
 * SDD: REQ-011, AC-012
 */

/** Data local em ISO (YYYY-MM-DD), deslocada em `days` dias. */
function localISODate(days = 0): string {
  const date = new Date();
  date.setDate(date.getDate() + days);
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

test("deve criar, acompanhar o status e excluir uma tarefa", async ({ page }) => {
  const suffix = uniqueSuffix();
  const title = `Tarefa E2E ${suffix}`;
  const description = `Contexto da tarefa E2E ${suffix}`;
  const dueDate = localISODate(30);

  // Arrange.
  await page.goto("/tasks");

  // Act — criar tarefa prioritária com prazo, categoria e detalhes.
  await page.getByLabel("Título").fill(title);
  await page.getByLabel("Prioridade").selectOption("alta");
  await page.getByLabel("Categoria").fill("e2e");
  await page.getByLabel("Prazo").fill(dueDate);
  await page.getByLabel("Detalhes").fill(description);
  await page.getByRole("button", { name: "Criar tarefa" }).click();

  // Assert — tarefa visível com status inicial e metadados.
  const item = page.getByRole("listitem").filter({ hasText: title });
  await expect(item).toBeVisible();
  await expect(item).toContainText("Aberta");
  await expect(item).toContainText("prioridade alta");
  await expect(item).toContainText("e2e");
  await expect(item).toContainText(dueDate);
  await expect(item).toContainText(description);

  // Act — iniciar (ABERTA → EM_ANDAMENTO).
  await item.getByRole("button", { name: "Iniciar" }).click();
  await expect(item).toContainText("Em andamento");

  // Act — concluir (EM_ANDAMENTO → CONCLUIDA).
  await item.getByRole("button", { name: "Concluir" }).click();
  await expect(item).toContainText("Concluída");

  // Act — excluir (limpeza dos dados do teste).
  await item.getByRole("button", { name: "Excluir" }).click();

  // Assert — tarefa removida da lista.
  await expect(page.getByRole("listitem").filter({ hasText: title })).toHaveCount(0);
});

test("deve bloquear prazo em data passada", async ({ page }) => {
  const suffix = uniqueSuffix();
  const title = `Tarefa prazo passado ${suffix}`;

  // Arrange.
  await page.goto("/tasks");

  // Act — informa uma data passada e tenta enviar o formulário.
  await page.getByLabel("Título").fill(title);
  await page.getByLabel("Prazo").fill(localISODate(-1));
  const createRequest = page
    .waitForRequest("**/api/v1/tasks", { timeout: 3000 })
    .catch(() => null);
  await page.getByRole("button", { name: "Criar tarefa" }).click();

  // Assert — envio bloqueado com mensagem e sem chamada à API.
  await expect(page.getByText("O prazo não pode ser uma data passada.")).toBeVisible();
  expect(await createRequest).toBeNull();
  await expect(page.getByRole("listitem").filter({ hasText: title })).toHaveCount(0);
});
