import { MemoryView } from "@/features/memory/memory-view";

export const metadata = {
  title: "HANNA — Memória",
};

// Controle de memória (passo 12 — REQ-006/AC-006).
export default function MemoryPage() {
  return <MemoryView />;
}
