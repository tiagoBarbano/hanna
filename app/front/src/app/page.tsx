import Link from "next/link";
import { Brain, Lock, ShieldCheck, Sparkles } from "lucide-react";

import { buttonVariants } from "@/components/ui/button";
import { cn } from "cn";

// Portal de acesso à área autenticada (passo 2 do plano §7).
export default function Home() {
  return (
    <main className="relative flex min-h-dvh flex-col items-center justify-center overflow-hidden p-6 text-center">
      <div
        aria-hidden="true"
        className="absolute -top-32 left-1/2 h-96 w-[42rem] -translate-x-1/2 rounded-full bg-violet-500/15 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="absolute -right-20 -bottom-40 size-96 rounded-full bg-fuchsia-500/10 blur-3xl"
      />

      <div className="relative flex flex-col items-center gap-6">
        <span className="flex size-14 items-center justify-center rounded-2xl bg-linear-to-br from-violet-500 to-fuchsia-500 text-white shadow-lg shadow-violet-500/30">
          <Sparkles className="size-6" aria-hidden="true" />
        </span>

        <div className="space-y-3">
          <h1 className="text-4xl font-semibold tracking-tight">HANNA</h1>
          <p className="mx-auto max-w-md text-balance text-muted-foreground">
            Assistente pessoal local. Seus dados, conversas e memória — tudo
            rodando na sua própria máquina.
          </p>
        </div>

        <ul className="flex flex-wrap items-center justify-center gap-2 text-xs text-muted-foreground">
          <li className="flex items-center gap-1.5 rounded-full border bg-card px-3 py-1.5">
            <Lock className="size-3.5" aria-hidden="true" />
            Local-first
          </li>
          <li className="flex items-center gap-1.5 rounded-full border bg-card px-3 py-1.5">
            <Brain className="size-3.5" aria-hidden="true" />
            Memória persistente
          </li>
          <li className="flex items-center gap-1.5 rounded-full border bg-card px-3 py-1.5">
            <ShieldCheck className="size-3.5" aria-hidden="true" />
            Aprovações por operação
          </li>
        </ul>

        <Link
          href="/login"
          className={cn(buttonVariants({ size: "lg" }), "h-11 gap-2 px-6")}
        >
          Ir para o login
        </Link>
      </div>
    </main>
  );
}
