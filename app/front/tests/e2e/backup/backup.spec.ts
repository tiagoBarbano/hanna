import { expect, test } from "@playwright/test";

/**
 * Página /backup (backup-restauracao — decisão E1 do plano):
 * último resultado, lista de cópias com estado de verificação e
 * restauração **somente por ação humana explícita** (RN-026) — o dialog
 * de confirmação é obrigatório antes do enqueue (AC-071).
 *
 * Os contratos são simulados com `context.route` (padrão da suíte): o
 * fluxo de restauração depende de uma cópia presente no diretório de
 * backup do backend, que a validação ao vivo cobre à parte.
 *
 * SDD: REQ-059, REQ-060, RN-026, AC-071, AC-074
 */

const COPY = "hanna-20261210T000000Z.dump.gpg";

function backupBody() {
  return {
    copies: [
      {
        name: COPY,
        size_bytes: 2048,
        modified_at: "2026-12-10T00:00:00Z",
        verification: "verificada",
      },
    ],
    last_run: {
      status: "CONCLUIDA",
      summary: "Backup concluído com sucesso",
      updated_at: "2026-12-10T00:00:00Z",
    },
  };
}

test("exibe último resultado e cópias com estado de verificação", async ({
  page,
  context,
}) => {
  // Arrange — contrato GET /backups com uma cópia verificada.
  await context.route("**/api/v1/backups", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(backupBody()),
    }),
  );

  // Act.
  await page.goto("/backup");

  // Assert — último resultado e cópia listados (AC-074).
  await expect(page.getByRole("heading", { name: "Backup" })).toBeVisible();
  await expect(page.getByText("Backup concluído com sucesso")).toBeVisible();
  await expect(page.getByText("Concluído", { exact: true })).toBeVisible();
  const item = page.getByRole("listitem").filter({ hasText: COPY });
  await expect(item).toBeVisible();
  await expect(item).toContainText("Verificada");
});

test("exige confirmação explícita antes de restaurar (RN-026)", async ({
  page,
  context,
}) => {
  // Arrange — GET com uma cópia; POST de restore é capturado para afirmar
  // que só ocorre após confirmação no dialog.
  let restoreRequested = false;
  await context.route("**/api/v1/backups", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(backupBody()),
    }),
  );
  await context.route("**/api/v1/backups/restore", (route) => {
    restoreRequested = true;
    return route.fulfill({
      status: 202,
      contentType: "application/json",
      body: JSON.stringify({
        job_id: "11111111-1111-1111-1111-111111111111",
        status: "PENDING",
        artifact: COPY,
      }),
    });
  });
  await page.goto("/backup");

  // Act — clique em Restaurar abre o dialog; CANCELAR não enfileira nada.
  const item = page.getByRole("listitem").filter({ hasText: COPY });
  await item.getByRole("button", { name: `Restaurar cópia ${COPY}` }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText("destrutiva");
  await dialog.getByRole("button", { name: "Cancelar" }).click();
  await expect(dialog).toBeHidden();
  expect(restoreRequested).toBe(false);

  // Act — abrir de novo e CONFIRMAR: só então o job é enfileirado.
  await item.getByRole("button", { name: `Restaurar cópia ${COPY}` }).click();
  await dialog.getByRole("button", { name: "Restaurar cópia" }).click();

  // Assert — enqueue após confirmação + feedback com o job (AC-071).
  await expect(dialog).toBeHidden();
  expect(restoreRequested).toBe(true);
  await expect(page.getByText(/enfileirada/)).toBeVisible();
});
