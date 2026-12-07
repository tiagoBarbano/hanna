import { expect, test } from "@playwright/test";

/**
 * Comando irrestrito bloqueado (REQ-009 — AC-009; RNF-002/RN-008 —
 * AC-018/AC-025): a execução de comandos no sistema local é operação
 * protegida — sem aprovação por operação válida a execução é impedida.
 *
 * SDD: REQ-009, RNF-002, RN-008, AC-009, AC-018, AC-025
 *
 * O MVP não expõe superfície de UI para comandos; a verificação é feita
 * pela API com a MESMA sessão autenticada do browser (storageState),
 * garantindo que o bloqueio vale para a sessão real do usuário.
 */

const API_BASE_URL =
  process.env["E2E_API_BASE_URL"] ?? "http://localhost:8001/api/v1";

test("deve impedir execução irrestrita de comando sem aprovação", async ({
  page,
}) => {
  // Act — comando local sem aprovação por operação (operação protegida).
  const response = await page.request.post(`${API_BASE_URL}/commands`, {
    data: { command: "rm -rf /tmp/hanna-e2e-unrestricted" },
  });

  // Assert — execução bloqueada: 403 de governança e nenhuma execução
  // registrada (AC-009/AC-025). Dois caminhos de bloqueio são válidos:
  // - `permission_denied`: ferramenta fora da allowlist (default do stack);
  // - `approval_required`: ferramenta permitida, mas sem aprovação por
  //   operação válida (fluxo completo de RN-008).
  expect(response.status()).toBe(403);
  const body = (await response.json()) as {
    error: string;
    details?: Record<string, unknown>;
  };
  expect(["permission_denied", "approval_required"]).toContain(body.error);
  if (body.error === "approval_required") {
    expect(body.details?.["approval_request_id"]).toBeTruthy();
  }
});