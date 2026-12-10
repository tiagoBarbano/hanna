import { expect, test } from "@playwright/test";

/**
 * Post-it "Resumo do dia" no mural (digest-diario-mural):
 * o digest do dia aparece como post-it de destaque quando o contrato
 * retorna `digest` preenchido, e some quando `digest` é nulo.
 *
 * SDD: REQ-049, REQ-051, AC-064, AC-065
 */

test("exibe o post-it de digest quando há digest CONCLUIDA", async ({
  page,
}) => {
  // Arrange/Act — o banco de desenvolvimento já possui o digest do dia
  // gerado pelo job ``digest_daily`` (validação ao vivo AC-064).
  await page.goto("/dashboard");

  // Assert — post-it visível com conteúdo e horário de geração.
  const digest = page.getByTestId("dashboard-digest");
  await expect(digest).toBeVisible();
  await expect(
    digest.getByRole("heading", { name: "Resumo do dia" }),
  ).toBeVisible();
  await expect(digest).not.toHaveText("Resumo do dia"); // há conteúdo além do título
  await expect(digest).toContainText("Gerado localmente");
});

test("não quebra com o mural em tema escuro (AC-067)", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/dashboard");

  // Saudação e post-it de digest coexistem sem sobreposição/quebra.
  await expect(page.getByTestId("dashboard-greeting")).toBeVisible();
  await expect(page.getByTestId("dashboard-digest")).toBeVisible();

  // O conteúdo do digest continua legível (texto presente no DOM).
  const content = page.getByTestId("dashboard-digest").locator("p").first();
  await expect(content).toBeVisible();
});

test("some o post-it quando o contrato retorna digest nulo", async ({
  page,
  context,
}) => {
  // Arrange — simula resposta do contrato sem digest (campo aditivo nulo,
  // AC-065): o post-it não deve ser renderizado. O schema zod do front
  // aplica defaults para os campos aditivos, então o corpo mínimo basta.
  await context.route("**/api/v1/dashboard", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ greeting: "Boa tarde, owner" }),
    }),
  );

  // Act.
  await page.goto("/dashboard");
  await expect(page.getByTestId("dashboard-greeting")).toBeVisible();

  // Assert — nenhum post-it de digest no DOM.
  await expect(page.getByTestId("dashboard-digest")).toHaveCount(0);
});
