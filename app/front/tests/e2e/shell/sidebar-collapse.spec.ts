import { expect, test } from "@playwright/test";

/**
 * SDD: REQ-081, AC-099, REQ-083, AC-101 — recolhimento (collapse) do menu
 * principal: modo só-ícones com itens navegáveis/identificáveis, estado
 * persistido entre recarregamentos e fallback expandido sem erro quando o
 * `localStorage` está indisponível.
 */

test("recolhe a sidebar para ícones mantendo a navegação funcional", async ({
  page,
}) => {
  await page.goto("/dashboard");

  const toggle = page.getByRole("button", {
    name: "Recolher menu de navegação",
  });
  await expect(toggle).toBeVisible();
  await toggle.click();

  // Modo só-ícones: o controle passa a oferecer a expansão e os itens
  // seguem identificáveis (aria-label + tooltip) e navegáveis (AC-099).
  await expect(
    page.getByRole("button", { name: "Expandir menu de navegação" }),
  ).toBeVisible();
  const chatLink = page.getByRole("link", { name: "Chat" });
  await expect(chatLink).toBeVisible();
  await expect(chatLink).toHaveAttribute("title", "Chat");

  await chatLink.click();
  await expect(page).toHaveURL(/\/chat/);
});

test("preserva o estado recolhido após recarregar a página", async ({
  page,
}) => {
  await page.goto("/dashboard");
  await page
    .getByRole("button", { name: "Recolher menu de navegação" })
    .click();

  // AC-101: estado persistido restaurado na recarga.
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Expandir menu de navegação" }),
  ).toBeVisible();

  // Expandir de volta restaura os rótulos (AC-099).
  await page
    .getByRole("button", { name: "Expandir menu de navegação" })
    .click();
  await expect(
    page.getByRole("button", { name: "Recolher menu de navegação" }),
  ).toBeVisible();
});

test("com localStorage indisponível a sidebar abre expandida sem erro", async ({
  page,
}) => {
  // AC-101: fallback para o estado padrão expandido.
  await page.addInitScript(() => {
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      get() {
        throw new Error("localStorage indisponível");
      },
    });
  });

  await page.goto("/dashboard");
  await expect(
    page.getByRole("button", { name: "Recolher menu de navegação" }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "Chat" })).toBeVisible();
});
