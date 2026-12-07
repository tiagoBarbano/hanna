import { expect, test } from "@playwright/test";

import { uniqueSuffix } from "../utils/test-data";

/**
 * Controle de memória (REQ-006 — AC-006): visualizar, criar, editar e
 * excluir memórias disponíveis desde o MVP.
 *
 * SDD: REQ-006, AC-006
 *
 * O banco da pilha local é compartilhado entre execuções; cada item é
 * identificado pelo conteúdo único criado pelo próprio teste (standard
 * §23/§24) e as ações são escopadas ao item correspondente.
 */

test("deve criar, editar e excluir uma memória", async ({ page }) => {
  const suffix = uniqueSuffix();
  const original = `Memória original ${suffix}`;
  const updated = `Memória editada ${suffix}`;

  // Arrange.
  await page.goto("/memory");

  // Act — criar memória (fato).
  await page.getByLabel("Tipo").selectOption("fato");
  await page.getByLabel("Conteúdo").fill(original);
  await page.getByRole("button", { name: "Salvar memória" }).click();

  // Assert — memória visível na lista.
  const item = page.getByRole("listitem").filter({ hasText: original });
  await expect(item).toBeVisible();

  // Act — editar.
  await item.getByRole("button", { name: "Editar" }).click();
  await page.getByLabel(/Novo conteúdo da memória/).fill(updated);
  // Em edição o item não exibe mais o conteúdo original (o `hasText` do
  // `item` deixaria de casar); o botão "Salvar" exato da edição é único
  // ("Salvar memória" do formulário de criação não é match exato).
  await page.getByRole("button", { name: "Salvar", exact: true }).click();

  // Assert — conteúdo atualizado.
  await expect(
    page.getByRole("listitem").filter({ hasText: updated }),
  ).toBeVisible();
  await expect(
    page.getByRole("listitem").filter({ hasText: original }),
  ).toHaveCount(0);

  // Act — excluir.
  await page
    .getByRole("listitem")
    .filter({ hasText: updated })
    .getByRole("button", { name: "Excluir" })
    .click();

  // Assert — memória removida da lista.
  await expect(
    page.getByRole("listitem").filter({ hasText: updated }),
  ).toHaveCount(0);
});
