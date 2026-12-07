import { ChatView } from "@/features/chat/chat-view";

export const metadata = {
  title: "HANNA — Chat",
};

// Página de chat do MVP (passo 7 — REQ-002): shell estático no servidor;
// toda a interatividade (stream SSE, envio) vive no Client Component.
export default function ChatPage() {
  return <ChatView />;
}
