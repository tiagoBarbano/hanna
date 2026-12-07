import { TasksView } from "@/features/tasks/tasks-view";

export const metadata = {
  title: "HANNA — Tarefas",
};

// Gerenciamento de tarefas (passo 12 — REQ-011/AC-012).
export default function TasksPage() {
  return <TasksView />;
}
