import { Cpu, Lock, ShieldCheck, Sparkles } from "lucide-react";

import { LoginForm } from "@/features/auth/login-form";

export const metadata = {
  title: "HANNA — Login",
};

export default function LoginPage() {
  return (
    <main className="grid min-h-dvh lg:grid-cols-2">
      {/* Hero institucional (somente desktop) */}
      <section className="relative hidden overflow-hidden bg-sidebar p-12 text-sidebar-foreground lg:flex lg:flex-col lg:justify-between">
        <div
          aria-hidden="true"
          className="absolute -top-24 -left-24 size-96 rounded-full bg-violet-600/30 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="absolute -right-24 -bottom-24 size-96 rounded-full bg-fuchsia-600/20 blur-3xl"
        />
        <div className="relative flex items-center gap-2.5">
          <span className="flex size-9 items-center justify-center rounded-xl bg-linear-to-br from-violet-500 to-fuchsia-500 text-white shadow-lg shadow-violet-500/30">
            <Sparkles className="size-4" aria-hidden="true" />
          </span>
          <span className="text-lg font-semibold tracking-tight">HANNA</span>
        </div>
        <div className="relative max-w-md space-y-6">
          <p className="text-3xl font-semibold tracking-tight text-balance">
            Sua assistente pessoal, 100% local.
          </p>
          <ul className="space-y-3 text-sm text-sidebar-foreground/80">
            <li className="flex items-center gap-2.5">
              <Lock className="size-4 shrink-0 text-sidebar-primary" aria-hidden="true" />
              Dados e memória ficam na sua máquina.
            </li>
            <li className="flex items-center gap-2.5">
              <Cpu className="size-4 shrink-0 text-sidebar-primary" aria-hidden="true" />
              Inferência executada na sua própria GPU.
            </li>
            <li className="flex items-center gap-2.5">
              <ShieldCheck className="size-4 shrink-0 text-sidebar-primary" aria-hidden="true" />
              Operações sensíveis exigem a sua aprovação.
            </li>
          </ul>
        </div>
        <p className="relative text-xs text-sidebar-foreground/50">
          HANNA — MVP single-user
        </p>
      </section>

      {/* Coluna do formulário */}
      <section className="flex items-center justify-center bg-background p-6">
        <div className="w-full max-w-sm space-y-6">
          <div className="space-y-1.5 text-center lg:text-left">
            <h1 className="text-2xl font-semibold tracking-tight">HANNA</h1>
            <p className="text-sm text-muted-foreground">
              Entre com a senha do usuário único para acessar sua área de
              trabalho.
            </p>
          </div>
          <LoginForm />
        </div>
      </section>
    </main>
  );
}
