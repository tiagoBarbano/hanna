import { expect, test } from "@playwright/test";

import { uniqueSuffix } from "../utils/test-data";

/**
 * Fluxo de chat (REQ-002 — AC-002): criar conversa, enviar mensagem e
 * receber a resposta no chat.
 *
 * SDD: REQ-002, AC-002
 *
 * A resposta do assistente depende de inferência local (modelo servido
 * por llama-server); nesse arquivo o frame SSE da resposta é simulado de
 * forma determinística (standard §21), mantendo reais a criação da
 * conversa e a persistência/envio da mensagem do usuário. O turno real
 * do assistente é coberto pelos testes de integração do backend.
 */

test("deve enviar mensagem e receber resposta do assistente no chat", async ({
  page,
}) => {
  // Arrange — stream SSE da conversa com resposta determinística.
  // O id do frame é derivado do id da conversa (como no backend real, que
  // emite ids únicos por mensagem): conversas persistidas entre runs são
  // auto-selecionadas na carga da página e receberiam o mesmo id fixo,
  // contaminando o estado do teste.
  const assistantContent = `Resposta da HANNA (e2e ${uniqueSuffix()})`;
  await page.route("**/conversations/*/events", async (route) => {
    const pathSegments = new URL(route.request().url()).pathname.split("/");
    const conversationId = pathSegments[pathSegments.length - 2] ?? "e2e";
    const frame = {
      id: `e2e-assistant-${conversationId}`,
      role: "assistant",
      content: assistantContent,
      created_at: new Date().toISOString(),
      metrics: {
        tokens_per_second: 43.6,
        completion_tokens: 120,
        ttft_seconds: 0.05,
        elapsed_seconds: 2.8,
        characters: assistantContent.length,
      },
    };
    await route.fulfill({
      status: 200,
      contentType: "text/event-stream",
      body:
        `event: connected\ndata: {"conversation_id":"e2e"}\n\n` +
        `event: message\ndata: ${JSON.stringify(frame)}\n\n`,
    });
  });

  await page.goto("/chat");

  // Act — nova conversa + envio de mensagem do usuário.
  await page.getByRole("button", { name: "Nova" }).click();
  const userInput = `Mensagem de teste ${uniqueSuffix()}`;
  await page.getByPlaceholder("Mensagem…").fill(userInput);
  await page.getByRole("button", { name: "Enviar" }).click();

  // Assert — mensagem do usuário exibida no chat (persistência real).
  // Escopo no log de mensagens: o auto-título da conversa repete o texto
  // na lista lateral, o que tornaria o locator ambíguo (strict mode).
  const log = page.getByRole("log", { name: "Mensagens da conversa" });
  await expect(log.getByText(userInput)).toBeVisible();

  // Assert — resposta do assistente exibida no chat (AC-002).
  await expect(log.getByText(assistantContent)).toBeVisible();

  // Assert — métricas de geração (tokens/s) exibidas sob a resposta.
  await expect(log.getByText(/tokens\/s/)).toBeVisible();
});

test("deve renomear uma conversa", async ({ page }) => {
  // Arrange — conversa criada via UI (persistência real).
  await page.goto("/chat");
  await page.getByRole("button", { name: "Nova" }).click();

  // Act — renomear pelo botão do cabeçalho. O título é único por execução:
  // o banco persiste conversas entre runs e títulos fixos colidiriam na lista.
  const newTitle = `Conversa renomeada e2e ${uniqueSuffix()}`;
  await page.getByRole("button", { name: "Renomear conversa" }).click();
  const input = page.getByLabel("Título da conversa");
  await input.fill(newTitle);
  await page.getByRole("button", { name: "Salvar" }).click();

  // Assert — título no cabeçalho e na lista lateral.
  await expect(page.getByRole("heading", { name: newTitle })).toBeVisible();
  await expect(
    page.getByRole("navigation", { name: "Lista de conversas" }).getByText(newTitle),
  ).toBeVisible();
});

test("deve excluir uma conversa do chat", async ({ page }) => {
  await page.goto("/chat");

  const list = page.getByRole("navigation", { name: "Lista de conversas" });
  // Aguarda a lista carregar (conversa criada pelo teste será a primeira).
  await expect(list.locator("> div").first()).toBeVisible();
  const before = await list.locator("> div").count();

  // Act — cria uma conversa e a exclui pelo botão da linha (com confirmação).
  await page.getByRole("button", { name: "Nova" }).click();
  await expect(list.locator("> div")).toHaveCount(before + 1);

  page.once("dialog", (dialog) => {
    expect(dialog.type()).toBe("confirm");
    void dialog.accept();
  });
  await list
    .locator("> div")
    .first()
    .getByRole("button", { name: /^Excluir/ })
    .click();

  // Assert — a conversa some da lista e o restante permanece.
  await expect(list.locator("> div")).toHaveCount(before);
});
