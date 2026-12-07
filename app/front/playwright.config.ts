import { defineConfig, devices } from "@playwright/test";

/**
 * Configuração Playwright (standard sdd/standards/testing/playwright-e2e.md).
 *
 * - `setup`: autentica via UI e grava `playwright/.auth/user.json`
 *   (storageState reutilizado pelos testes autenticados — standard §18).
 * - `e2e`: specs de comportamento orientadas ao usuário.
 * - `webServer`: sobe o front local quando a pilha ainda não está rodando
 *   (a API é esperada em http://localhost:8001 — docker compose).
 */

const baseURL = process.env["BASE_URL"] ?? "http://localhost:3000";

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: true,
  forbidOnly: !!process.env["CI"],
  retries: process.env["CI"] ? 2 : 0,
  workers: process.env["CI"] ? 1 : undefined,
  reporter: [["html"], ["list"]],
  use: {
    baseURL,
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  projects: [
    {
      name: "setup",
      testMatch: /auth\.setup\.ts/,
    },
    {
      name: "e2e",
      use: {
        ...devices["Desktop Chrome"],
        storageState: "playwright/.auth/user.json",
      },
      dependencies: ["setup"],
    },
  ],
  webServer: {
    command: "npm run dev",
    url: baseURL,
    reuseExistingServer: !process.env["CI"],
    timeout: 120_000,
    env: {
      NEXT_PUBLIC_API_BASE_URL:
        process.env["E2E_API_BASE_URL"] ?? "http://localhost:8001/api/v1",
    },
  },
});
