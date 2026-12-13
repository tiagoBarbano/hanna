import { expect, test } from "@playwright/test";

import { uniqueSuffix } from "../utils/test-data";

/**
 * SDD: REQ-082, AC-100, REQ-083, AC-101 — toggle do painel de conversas da
 * página de chat: oculta/restaura sem alterar a conversa selecionada, com
 * estado persistido e fallback expandido sem erro.
 */

test("oculta e restaura o painel sem alterar a conversa selecionada", async ({
  page,
}) => {
  await page.goto("/chat");

  // Conversa própria com título único: evita corrida com a auto-seleção
  // de conversas persistidas entre runs (R-003 da revisão independente).
  await page.getByRole("button", { name: "Nova" }).click();
  const uniqueTitle = `Conversa painel e2e ${uniqueSuffix()}`;
  await page.getByRole("button", { name: "Renomear conversa" }).click();
  await page.getByLabel("Título da conversa").fill(uniqueTitle);
  await page.getByRole("button", { name: "Salvar" }).click();
  const headerTitle = page.getByRole("heading", { name: uniqueTitle });
  await expect(headerTitle).toBeVisible();

  const list = page.getByRole("navigation", { name: "Lista de conversas" });
  await expect(list).toBeVisible();

  const toggle = page.getByRole("button", {
    name: "Ocultar lista de conversas",
  });
  await toggle.click();

  // AC-100: painel oculto; conversa ativa ocupa o espaço e a seleção não
  // muda (a conversa selecionada continua visível no cabeçalho).
  await expect(list).toBeHidden();
  await expect(
    page.getByRole("button", { name: "Mostrar lista de conversas" }),
  ).toBeVisible();
  await expect(headerTitle).toBeVisible();

  await page
    .getByRole("button", { name: "Mostrar lista de conversas" })
    .click();
  await expect(list).toBeVisible();
  await expect(headerTitle).toBeVisible();
});

test("preserva o painel oculto após recarregar a página", async ({ page }) => {
  await page.goto("/chat");
  await page.getByRole("button", { name: "Ocultar lista de conversas" }).click();

  // AC-101: estado persistido restaurado na recarga.
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Mostrar lista de conversas" }),
  ).toBeVisible();
  await expect(
    page.getByRole("navigation", { name: "Lista de conversas" }),
  ).toBeHidden();
});

test("com localStorage indisponível o painel abre visível sem erro", async ({
  page,
}) => {
  // AC-101: fallback para o estado padrão visível.
  await page.addInitScript(() => {
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      get() {
        throw new Error("localStorage indisponível");
      },
    });
  });

  await page.goto("/chat");
  await expect(
    page.getByRole("button", { name: "Ocultar lista de conversas" }),
  ).toBeVisible();
  await expect(
    page.getByRole("navigation", { name: "Lista de conversas" }),
  ).toBeVisible();
});
