import { ModelsView } from "@/features/models/models-view";

export const metadata = {
  title: "HANNA — Modelos",
};

// Registry de modelos de inferência (REQ-072/073 — ux-navegacao-selecao-modelo).
export default function ModelsPage() {
  return <ModelsView />;
}
