import { expect, test } from "@playwright/test";

import { uniqueSuffix } from "../utils/test-data";

/**
 * Gerenciamento de sites permitidos (sites-permitidos — plano §5/§7):
 * cadastrar com URL https:// válida, acompanhar na listagem, desativar e
 * remover com confirmação; erros 422 da API exibidos na UI.
 *
 * A URL de cadastro usa literal IP global (resolução determinística sem
 * consulta DNS — mesmo padrão da suíte backend), pois o backend valida
 * SSRF no cadastro (REQ-024).
 *
 * SDD: REQ-022, REQ-023, REQ-024, REQ-027, AC-035, AC-036
 */

const VALID_URL = "https://93.184.216.34/api/precos";

test("deve cadastrar, desativar e remover um site permitido", async ({ page }) => {
  const suffix = uniqueSuffix();
  const name = `Site E2E ${suffix}`;

  // Arrange — navegação autenticada até a seção.
  await page.goto("/external-sites");

  // Act — cadastro com nome + URL completa https:// (AC-035).
  await page.getByLabel("Nome").fill(name);
  await page.getByLabel("URL (https://)").fill(VALID_URL);
  await page.getByRole("button", { name: "Cadastrar site" }).click();

  // Assert — feedback de sucesso e site na listagem, ativo.
  await expect(page.getByText("Site permitido cadastrado.")).toBeVisible();
  const item = page.getByRole("listitem").filter({ hasText: name });
  await expect(item).toBeVisible();
  await expect(item).toContainText("Ativo");
  await expect(item).toContainText("93.184.216.34");

  // Act — desativar (AC-036/RN-016: bloqueia uso futuro).
  await item.getByRole("button", { name: `Desativar site ${name}` }).click();
  await expect(item).toContainText("Inativo");

  // Act — remoção física com confirmação (Q-T03).
  page.once("dialog", (dialog) => {
    expect(dialog.type()).toBe("confirm");
    void dialog.accept();
  });
  await item.getByRole("button", { name: `Remover site ${name}` }).click();

  // Assert — site removido da lista.
  await expect(item).toBeHidden();
});

test("deve exibir erro de validação para URL http://", async ({ page }) => {
  const suffix = uniqueSuffix();
  const name = `Site inválido E2E ${suffix}`;

  // Arrange.
  await page.goto("/external-sites");

  // Act — URL sem https:// é rejeitada pelo backend (422 — AC-036).
  await page.getByLabel("Nome").fill(name);
  await page.getByLabel("URL (https://)").fill("http://exemplo.com/api");
  await page.getByRole("button", { name: "Cadastrar site" }).click();

  // Assert — erro 422 exibido com mensagem clara e nada cadastrado.
  // Escopo `main`: silencia o route announcer oculto do App Router.
  await expect(page.locator("main").getByRole("alert")).toContainText("URL inválida");
  await expect(page.getByRole("listitem").filter({ hasText: name })).toHaveCount(0);
});
