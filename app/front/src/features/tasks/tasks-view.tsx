"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Check, ListTodo, Play, Plus, Trash2, X } from "lucide-react";

import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createTask,
  deleteTask,
  listTasks,
  updateTask,
  type TaskResponse,
} from "@/features/tasks/tasks.api";
import { ApiError } from "@/lib/http/client";
import { cn } from "cn";

const STATUS_LABEL: Record<TaskResponse["status"], string> = {
  ABERTA: "Aberta",
  EM_ANDAMENTO: "Em andamento",
  CONCLUIDA: "Concluída",
  CANCELADA: "Cancelada",
};

const STATUS_BADGE_VARIANT: Record<
  TaskResponse["status"],
  "secondary" | "info" | "success" | "outline"
> = {
  ABERTA: "secondary",
  EM_ANDAMENTO: "info",
  CONCLUIDA: "success",
  CANCELADA: "outline",
};

const PRIORITY_DOT: Record<TaskResponse["priority"], string> = {
  alta: "bg-destructive",
  media: "bg-warning",
  baixa: "bg-muted-foreground/40",
};

/**
 * Data atual no fuso local do usuário, em ISO (YYYY-MM-DD). Usada na
 * validação do prazo no envio do formulário (REQ-011: prazo não pode ser
 * data passada). Chamar apenas em handlers de evento: o Next.js 16.3+
 * proíbe `new Date()` inline durante o render de Client Components
 * (docs/messages/blocking-prerender-current-time-client.md).
 */
function todayISO(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

/**
 * Gerenciamento de tarefas (REQ-011/AC-012): criar com prioridade, prazo
 * e categoria; acompanhar status; cancelar/excluir.
 */
export function TasksView() {
  const router = useRouter();
  const [tasks, setTasks] = useState<TaskResponse[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [title, setTitle] = useState("");
  const [priority, setPriority] = useState<TaskResponse["priority"]>("media");
  const [category, setCategory] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    try {
      const response = await listTasks();
      setTasks(response.items);
      setError(null);
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError("Não foi possível carregar as tarefas.");
    }
  }, [router]);

  useEffect(() => {
    let active = true;
    listTasks()
      .then((response) => {
        if (active) {
          setTasks(response.items);
          setError(null);
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!active) {
          return;
        }
        if (err instanceof ApiError && err.status === 401) {
          router.replace("/login");
          return;
        }
        setLoading(false);
        setError("Não foi possível carregar as tarefas.");
      });
    return () => {
      active = false;
    };
  }, [router]);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = title.trim();
    if (trimmed === "" || submitting) {
      return;
    }
    if (dueDate !== "" && dueDate < todayISO()) {
      setError("O prazo não pode ser uma data passada.");
      return;
    }
    setSubmitting(true);
    try {
      await createTask({
        title: trimmed,
        description: description.trim() === "" ? null : description.trim(),
        priority,
        category: category.trim(),
        due_date: dueDate === "" ? null : dueDate,
      });
      setTitle("");
      setCategory("");
      setDueDate("");
      setDescription("");
      setPriority("media");
      await load();
    } catch (err: unknown) {
      // 422 do backend: regra de prazo no passado (fonte de verdade).
      if (err instanceof ApiError && err.status === 422) {
        setError("O prazo não pode ser uma data passada.");
        return;
      }
      setError("Não foi possível criar a tarefa.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleStatusChange(
    task: TaskResponse,
    status: TaskResponse["status"],
  ) {
    try {
      await updateTask(task.id, { status });
      await load();
    } catch {
      setError("Não foi possível atualizar o status.");
    }
  }

  async function handleDelete(taskId: string) {
    try {
      await deleteTask(taskId);
      await load();
    } catch {
      setError("Não foi possível excluir a tarefa.");
    }
  }

  return (
    <div className="mx-auto w-full max-w-4xl flex-1 space-y-5 p-4 md:p-6">
      <PageHeader
        title="Tarefas"
        description="Crie, acompanhe e organize suas tarefas por prioridade e prazo."
      />

      {error !== null && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}

      <Card className="gap-0 py-0">
        <form
          onSubmit={handleSubmit}
          aria-label="Nova tarefa"
          className="flex flex-wrap items-end gap-3 p-4"
        >
          <div className="flex min-w-56 flex-1 flex-col gap-1.5">
            <Label htmlFor="task-title">Título</Label>
            <Input
              id="task-title"
              name="title"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="Descreva a tarefa"
            />
          </div>
          <div className="flex w-32 flex-col gap-1.5">
            <Label htmlFor="task-priority">Prioridade</Label>
            <Select
              id="task-priority"
              value={priority}
              onChange={(event) =>
                setPriority(event.target.value as TaskResponse["priority"])
              }
            >
              <option value="baixa">Baixa</option>
              <option value="media">Média</option>
              <option value="alta">Alta</option>
            </Select>
          </div>
          <div className="flex w-36 flex-col gap-1.5">
            <Label htmlFor="task-category">Categoria</Label>
            <Input
              id="task-category"
              value={category}
              onChange={(event) => setCategory(event.target.value)}
              placeholder="Opcional"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="task-due">Prazo</Label>
            <Input
              id="task-due"
              type="date"
              value={dueDate}
              onChange={(event) => setDueDate(event.target.value)}
            />
          </div>
          <div className="flex w-full flex-col gap-1.5">
            <Label htmlFor="task-description">Detalhes</Label>
            <textarea
              id="task-description"
              name="description"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="Contexto opcional: o que precisa ser feito, critérios, links…"
              maxLength={5000}
              rows={2}
              className="w-full min-w-0 rounded-lg border border-input bg-transparent px-2.5 py-1.5 text-base transition-colors outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm dark:bg-input/30"
            />
          </div>
          <Button type="submit" disabled={submitting}>
            <Plus aria-hidden="true" />
            Criar tarefa
          </Button>
        </form>
      </Card>

      <ul className="space-y-2" aria-label="Lista de tarefas">
        {loading ? (
          <li aria-hidden="true">
            <Skeleton className="h-16" />
          </li>
        ) : tasks.length === 0 ? (
          <li>
            <EmptyState
              icon={ListTodo}
              title="Nenhuma tarefa por aqui"
              description="Cadastre a primeira tarefa no formulário acima para começar a organizar seu dia."
            />
          </li>
        ) : (
          tasks.map((task) => (
            <li key={task.id}>
              <Card size="sm">
                <CardContent className="flex items-center gap-3">
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex items-center gap-2">
                      <p className="truncate font-medium">{task.title}</p>
                      <Badge variant={STATUS_BADGE_VARIANT[task.status]}>
                        {STATUS_LABEL[task.status]}
                      </Badge>
                    </div>
                    <p className="truncate text-xs text-muted-foreground">
                      <span
                        className={cn(
                          "mr-1.5 inline-block size-1.5 rounded-full align-middle",
                          PRIORITY_DOT[task.priority],
                        )}
                        aria-hidden="true"
                      />
                      prioridade {task.priority}
                      {task.category !== "" && ` • ${task.category}`}
                      {task.due_date !== null && ` • prazo ${task.due_date}`}
                    </p>
                    {task.description !== null && task.description !== "" && (
                      <p className="line-clamp-2 text-xs text-muted-foreground/80">
                        {task.description}
                      </p>
                    )}
                  </div>
                  {task.status === "ABERTA" && (
                    <Button
                      variant="outline"
                      size="xs"
                      onClick={() => void handleStatusChange(task, "EM_ANDAMENTO")}
                    >
                      <Play aria-hidden="true" />
                      Iniciar
                    </Button>
                  )}
                  {task.status === "EM_ANDAMENTO" && (
                    <Button
                      variant="outline"
                      size="xs"
                      onClick={() => void handleStatusChange(task, "CONCLUIDA")}
                    >
                      <Check aria-hidden="true" />
                      Concluir
                    </Button>
                  )}
                  {(task.status === "ABERTA" || task.status === "EM_ANDAMENTO") && (
                    <Button
                      variant="ghost"
                      size="xs"
                      onClick={() => void handleStatusChange(task, "CANCELADA")}
                    >
                      <X aria-hidden="true" />
                      Cancelar
                    </Button>
                  )}
                  <Button
                    variant="destructive"
                    size="xs"
                    onClick={() => void handleDelete(task.id)}
                    aria-label={`Excluir tarefa ${task.title}`}
                  >
                    <Trash2 aria-hidden="true" />
                    Excluir
                  </Button>
                </CardContent>
              </Card>
            </li>
          ))
        )}
      </ul>
    </div>
  );
}
