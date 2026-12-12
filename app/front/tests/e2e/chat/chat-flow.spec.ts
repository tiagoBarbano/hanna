import { expect, test } from "@playwright/test";

import { uniqueSuffix } from "../utils/test-data";

/** Base da API para chamadas diretas (mesma origem do webServer). */
const API_BASE = process.env["E2E_API_BASE_URL"] ?? "http://localhost:8001/api/v1";

/** Loopback: aceito sem opt-in (RN-034). */
const LOOPBACK_BASE_URL = "http://127.0.0.1:8080/v1";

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

/**
 * Seleção de modelo no cabeçalho da conversa (REQ-074 — AC-089): a
 * seleção persiste na conversa via PATCH e sobrevive a reload.
 *
 * SDD: REQ-074, AC-089
 */
test("seleção de modelo persiste após recarregar a página", async ({ page }) => {
  const suffix = uniqueSuffix();
  const modelName = `modelo-chat-${suffix}`;
  const modelDisplayName = `Modelo do chat ${suffix}`;
  const conversationTitle = `Conversa seleção ${suffix}`;

  // Arrange — modelo criado via API (request herda a sessão do storageState).
  const created = await page.request.post(`${API_BASE}/models`, {
    data: {
      name: modelName,
      display_name: modelDisplayName,
      base_url: LOOPBACK_BASE_URL,
    },
  });
  expect(created.ok()).toBeTruthy();
  const modelId: string = (await created.json())["id"];

  try {
    await page.goto("/chat");

    // Act — nova conversa com título único (robusto à ordenação da lista)
    // e seleção de modelo no cabeçalho.
    await page.getByRole("button", { name: "Nova" }).click();
    await page.getByRole("button", { name: "Renomear conversa" }).click();
    await page.getByLabel("Título da conversa").fill(conversationTitle);
    await page.getByRole("button", { name: "Salvar" }).click();

    const modelSelect = page.getByLabel("Modelo da conversa");
    await expect(modelSelect).toBeVisible();
    await modelSelect.selectOption(modelId);

    // Act — recarrega a página (persistência real no banco — AC-089).
    await page.reload();
    await page
      .getByRole("navigation", { name: "Lista de conversas" })
      .getByText(conversationTitle)
      .click();

    // Assert — a seleção continua aplicada após o reload.
    await expect(page.getByLabel("Modelo da conversa")).toHaveValue(modelId);
  } finally {
    await page.request.delete(`${API_BASE}/models/${modelId}`);
  }
});

/**
 * Seleção de agente/persona no cabeçalho da conversa (REQ-076 — AC-091):
 * a seleção persiste e sobrevive a reload; sem agente o comportamento é
 * o atual ("Sem agente").
 *
 * SDD: REQ-076, AC-091
 */
test("seleção de agente persiste após recarregar a página", async ({ page }) => {
  const suffix = uniqueSuffix();
  const agentName = `Agente persona ${suffix}`;
  const conversationTitle = `Conversa persona ${suffix}`;

  // Arrange — agente criado via API (request herda a sessão).
  const created = await page.request.post(`${API_BASE}/agents`, {
    data: {
      name: agentName,
      specialty: "testes e2e",
      instructions: "Responda de forma curta.",
      settings: {},
    },
  });
  expect(created.ok()).toBeTruthy();
  const agentId: string = (await created.json())["id"];

  try {
    await page.goto("/chat");

    // Act — nova conversa + seleção de agente no cabeçalho.
    await page.getByRole("button", { name: "Nova" }).click();
    await page.getByRole("button", { name: "Renomear conversa" }).click();
    await page.getByLabel("Título da conversa").fill(conversationTitle);
    await page.getByRole("button", { name: "Salvar" }).click();

    const agentSelect = page.getByLabel("Agente da conversa");
    await expect(agentSelect).toBeVisible();
    await agentSelect.selectOption(agentId);

    // Act — recarrega a página (persistência real no banco — AC-091).
    await page.reload();
    await page
      .getByRole("navigation", { name: "Lista de conversas" })
      .getByText(conversationTitle)
      .click();

    // Assert — a seleção continua aplicada após o reload.
    await expect(page.getByLabel("Agente da conversa")).toHaveValue(agentId);
  } finally {
    await page.request.delete(`${API_BASE}/agents/${agentId}`);
  }
});
