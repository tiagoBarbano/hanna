"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  Brain,
  Heart,
  History,
  Pencil,
  Save,
  Trash2,
  type LucideIcon,
} from "lucide-react";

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
  createMemory,
  deleteMemory,
  listMemories,
  updateMemory,
  type MemoryResponse,
} from "@/features/memory/memory.api";
import { ApiError } from "@/lib/http/client";

const KIND_LABEL: Record<MemoryResponse["kind"], string> = {
  fato: "Fato",
  preferencia: "Preferência",
  episodio: "Episódio",
};

const KIND_ICON: Record<MemoryResponse["kind"], LucideIcon> = {
  fato: BookOpen,
  preferencia: Heart,
  episodio: History,
};

const KIND_BADGE_VARIANT: Record<
  MemoryResponse["kind"],
  "default" | "secondary" | "info"
> = {
  fato: "default",
  preferencia: "secondary",
  episodio: "info",
};

/**
 * Controle de memória (REQ-006/AC-006): visualizar, criar, editar e
 * excluir memórias desde o MVP.
 */
export function MemoryView() {
  const router = useRouter();
  const [memories, setMemories] = useState<MemoryResponse[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [kind, setKind] = useState<MemoryResponse["kind"]>("fato");
  const [content, setContent] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editContent, setEditContent] = useState("");

  const load = useCallback(async () => {
    try {
      const response = await listMemories();
      setMemories(response.items);
      setError(null);
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError("Não foi possível carregar a memória.");
    }
  }, [router]);

  useEffect(() => {
    let active = true;
    listMemories()
      .then((response) => {
        if (active) {
          setMemories(response.items);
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
        setError("Não foi possível carregar a memória.");
      });
    return () => {
      active = false;
    };
  }, [router]);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = content.trim();
    if (trimmed === "") {
      return;
    }
    try {
      await createMemory(kind, trimmed);
      setContent("");
      await load();
    } catch {
      setError("Não foi possível salvar a memória.");
    }
  }

  async function handleUpdate(memoryId: string) {
    const trimmed = editContent.trim();
    if (trimmed === "") {
      return;
    }
    try {
      await updateMemory(memoryId, trimmed);
      setEditingId(null);
      await load();
    } catch {
      setError("Não foi possível editar a memória.");
    }
  }

  async function handleDelete(memoryId: string) {
    try {
      await deleteMemory(memoryId);
      await load();
    } catch {
      setError("Não foi possível excluir a memória.");
    }
  }

  return (
    <div className="mx-auto w-full max-w-4xl flex-1 space-y-5 p-4 md:p-6">
      <PageHeader
        title="Memória"
        description="O que a HANNA sabe sobre você: fatos, preferências e episódios registrados localmente."
      />

      {error !== null && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}

      <Card className="gap-0 py-0">
        <form
          onSubmit={handleSubmit}
          aria-label="Nova memória"
          className="flex flex-wrap items-end gap-3 p-4"
        >
          <div className="flex w-40 flex-col gap-1.5">
            <Label htmlFor="memory-kind">Tipo</Label>
            <Select
              id="memory-kind"
              value={kind}
              onChange={(event) =>
                setKind(event.target.value as MemoryResponse["kind"])
              }
            >
              <option value="fato">Fato</option>
              <option value="preferencia">Preferência</option>
              <option value="episodio">Episódio</option>
            </Select>
          </div>
          <div className="flex min-w-64 flex-1 flex-col gap-1.5">
            <Label htmlFor="memory-content">Conteúdo</Label>
            <Input
              id="memory-content"
              value={content}
              onChange={(event) => setContent(event.target.value)}
              placeholder="Ex.: prefiro relatórios curtos"
            />
          </div>
          <Button type="submit">
            <Save aria-hidden="true" />
            Salvar memória
          </Button>
        </form>
      </Card>

      <ul className="space-y-2" aria-label="Lista de memórias">
        {loading ? (
          <li aria-hidden="true">
            <Skeleton className="h-16" />
          </li>
        ) : memories.length === 0 ? (
          <li>
            <EmptyState
              icon={Brain}
              title="Nenhuma memória registrada"
              description="Tudo o que você registrar aqui fica armazenado na sua máquina e guia as respostas da HANNA."
            />
          </li>
        ) : (
          memories.map((memory) => {
            const KindIcon = KIND_ICON[memory.kind];
            return (
              <li key={memory.id}>
                <Card size="sm">
                  <CardContent className="flex items-start gap-3">
                    <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                      <KindIcon className="size-3.5" aria-hidden="true" />
                    </span>
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <Badge variant={KIND_BADGE_VARIANT[memory.kind]}>
                        {KIND_LABEL[memory.kind]}
                      </Badge>
                      {editingId === memory.id ? (
                        <div className="flex gap-2">
                          <Input
                            value={editContent}
                            onChange={(event) =>
                              setEditContent(event.target.value)
                            }
                            aria-label={`Novo conteúdo da memória ${memory.id}`}
                          />
                          <Button
                            size="xs"
                            onClick={() => void handleUpdate(memory.id)}
                          >
                            Salvar
                          </Button>
                          <Button
                            variant="ghost"
                            size="xs"
                            onClick={() => setEditingId(null)}
                          >
                            Cancelar
                          </Button>
                        </div>
                      ) : (
                        <p className="text-sm whitespace-pre-wrap">
                          {memory.content}
                        </p>
                      )}
                    </div>
                    {editingId !== memory.id && (
                      <div className="flex gap-1">
                        <Button
                          variant="outline"
                          size="xs"
                          onClick={() => {
                            setEditingId(memory.id);
                            setEditContent(memory.content);
                          }}
                        >
                          <Pencil aria-hidden="true" />
                          Editar
                        </Button>
                        <Button
                          variant="destructive"
                          size="xs"
                          onClick={() => void handleDelete(memory.id)}
                          aria-label={`Excluir memória ${memory.content}`}
                        >
                          <Trash2 aria-hidden="true" />
                          Excluir
                        </Button>
                      </div>
                    )}
                  </CardContent>
                </Card>
              </li>
            );
          })
        )}
      </ul>
    </div>
  );
}
