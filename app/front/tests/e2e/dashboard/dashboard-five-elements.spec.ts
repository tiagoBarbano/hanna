import { expect, test } from "@playwright/test";

/**
 * Dashboard com os cinco elementos (REQ-013 — AC-014): saudação
 * contextual, atividades em andamento, tarefas prioritárias,
 * notificações e agentes ativos.
 *
 * SDD: REQ-013, AC-014
 */

test("deve exibir os cinco elementos do dashboard", async ({ page }) => {
  // Arrange.
  await page.goto("/dashboard");

  // Assert 1 — saudação contextual (com nome do usuário).
  await expect(page.getByTestId("dashboard-greeting")).toBeVisible();
  await expect(page.getByTestId("dashboard-greeting")).not.toHaveText(
    "Carregando…",
  );

  // Assert 2 — atividades em andamento.
  await expect(
    page.getByRole("heading", { name: "Atividades em andamento" }),
  ).toBeVisible();

  // Assert 3 — tarefas prioritárias.
  await expect(
    page.getByRole("heading", { name: "Tarefas prioritárias" }),
  ).toBeVisible();

  // Assert 4 — notificações.
  await expect(
    page.getByRole("heading", { name: "Notificações" }),
  ).toBeVisible();

  // Assert 5 — agentes ativos.
  await expect(
    page.getByRole("heading", { name: "Agentes ativos" }),
  ).toBeVisible();
});