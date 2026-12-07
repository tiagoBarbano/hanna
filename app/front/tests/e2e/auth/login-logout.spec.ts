import { expect, test } from "@playwright/test";

import { e2ePassword } from "../utils/test-data";

/**
 * Login/logout (REQ-001, RNF-001 — AC-001/AC-017).
 *
 * SDD: REQ-001, RNF-001, RN-006, AC-001, AC-017
 *
 * Este arquivo testa o próprio fluxo de autenticação, então não usa o
 * storageState do projeto (sessão zerada por arquivo).
 */

test.use({ storageState: { cookies: [], origins: [] } });

test("deve autenticar com a senha do usuário único e acessar a interface", async ({
  page,
}) => {
  // Arrange — interface de login disponível (AC-001).
  await page.goto("/login");
  await expect(
    page.getByRole("heading", { name: "HANNA" }),
  ).toBeVisible();

  // Act — login com a senha do usuário único (RN-006).
  await page.getByLabel("Senha").fill(e2ePassword());
  await page.getByRole("button", { name: "Entrar" }).click();

  // Assert — sessão criada e área autenticada acessível.
  await expect(page).toHaveURL(/\/dashboard/);
  await expect(page.getByTestId("dashboard-greeting")).toBeVisible();
});

test("deve bloquear acesso sem sessão válida", async ({ page }) => {
  // Act — rota autenticada sem login (AC-017: acesso não liberado).
  await page.goto("/dashboard");

  // Assert — redirecionado para o login (backend exige sessão — RNF-001).
  await expect(page).toHaveURL(/\/login/);
});

test("deve exibir erro para senha incorreta", async ({ page }) => {
  // Arrange.
  await page.goto("/login");

  // Act.
  await page.getByLabel("Senha").fill("senha-incorreta-e2e");
  await page.getByRole("button", { name: "Entrar" }).click();

  // Assert — mensagem de erro observável, sem criar sessão.
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page).toHaveURL(/\/login/);
});

test("deve encerrar a sessão no logout", async ({ page }) => {
  // Arrange — autenticação prévia via storageState zerado: login real.
  await page.goto("/login");
  await page.getByLabel("Senha").fill(e2ePassword());
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/dashboard/);

  // Act — logout pela navegação.
  await page.goto("/dashboard");
  await page.getByRole("button", { name: "Sair" }).click();

  // Assert — sessão encerrada: rota autenticada volta a exigir login.
  await expect(page).toHaveURL(/\/login/);
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login/);
});
