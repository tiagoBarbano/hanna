import { expect, test as setup } from "@playwright/test";

import { e2ePassword } from "../utils/test-data";

/**
 * Setup de autenticação (standard §18): login real via UI e gravação do
 * storageState reutilizado pelo projeto `e2e`.
 */
setup("autentica e grava storageState", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Senha").fill(e2ePassword());
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
  await page.context().storageState({
    path: "playwright/.auth/user.json",
  });
});
