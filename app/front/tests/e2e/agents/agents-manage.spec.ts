import { expect, test } from "@playwright/test";

import { uniqueSuffix } from "../utils/test-data";

/**
 * Gestão de agentes (REQ-007 — AC-007): agente cadastrado com
 * especialidade, instruções e configurações fica disponível como agente
 * independente, reutilizável e executável individualmente.
 *
 * SDD: REQ-007, AC-007
 */

test("deve cadastrar um agente reutilizável e executável", async ({ page }) => {
  const suffix = uniqueSuffix();
  const name = `Agente E2E ${suffix}`;
  const specialty = `Analisa dados de teste ${suffix}`;

  // Arrange.
  await page.goto("/agents");

  // Act — cadastro com especialidade e instruções.
  await page.getByLabel("Nome").fill(name);
  await page.getByLabel("Especialidade").fill(specialty);
  await page.getByLabel("Instruções").fill("Seja preciso e cite fontes.");
  await page.getByRole("button", { name: "Criar agente" }).click();

  // Assert — agente disponível na lista como agente independente.
  const item = page.getByRole("listitem").filter({ hasText: name });
  await expect(item).toBeVisible();
  await expect(item).toContainText(specialty);

  // Act — execução individual: dispara QUEUED e acompanha o estado na UI.
  await item.getByLabel("Tarefa para " + name).fill("Responda apenas: ok");
  await item.getByRole("button", { name: "Executar" }).click();

  // Assert — feedback de execução visível (estado da execução — REQ-008).
  await expect(
    item.getByText(/Na fila|Executando|Concluída|Falhou|Cancelada/),
  ).toBeVisible();

  // Assert — sem erro observável: o agente permanece disponível.
  // Escopo `main`: o App Router do Next.js mantém um route announcer
  // oculto com role="alert" no documento (ruído de framework, não da app).
  await expect(item).toBeVisible();
  await expect(page.locator("main").getByRole("alert")).toHaveCount(0);

  // Act — exclusão do agente (revogação, REQ-007) com confirmação.
  page.once("dialog", (dialog) => void dialog.accept());
  await item.getByRole("button", { name: `Excluir ${name}` }).click();

  // Assert — agente removido da lista.
  await expect(item).toBeHidden();
});
