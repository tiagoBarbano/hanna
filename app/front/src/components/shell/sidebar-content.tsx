"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { LogOut, Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";
import { logout } from "@/features/auth/auth.api";
import { cn } from "cn";
import { isActivePath, SHELL_NAV_SECTIONS } from "./nav-items";

export interface SidebarContentProps {
  /** Fecha o drawer mobile ao navegar (informativo; a rota também fecha). */
  onNavigate?: () => void;
}

/**
 * Conteúdo da sidebar: marca, navegação principal e encerramento de
 * sessão. Compartilhado entre a sidebar desktop e o drawer mobile.
 */
export function SidebarContent({ onNavigate }: SidebarContentProps) {
  const pathname = usePathname();
  const router = useRouter();

  async function handleLogout() {
    try {
      await logout();
    } finally {
      router.replace("/login");
      router.refresh();
    }
  }

  return (
    <>
      <Link
        href="/dashboard"
        onClick={onNavigate}
        className="flex items-center gap-2.5 px-4 pt-5 pb-4"
      >
        <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-linear-to-br from-violet-500 to-fuchsia-500 text-white shadow-md shadow-violet-500/25">
          <Sparkles className="size-4" aria-hidden="true" />
        </span>
        <span className="flex min-w-0 flex-col">
          <span className="truncate text-sm font-semibold tracking-tight">HANNA</span>
          <span className="truncate text-[11px] text-sidebar-foreground/60">
            assistente pessoal local
          </span>
        </span>
      </Link>

      <nav
        aria-label="Navegação principal"
        className="flex-1 space-y-3 overflow-y-auto px-3 py-2"
      >
        {/* Seções com títulos (REQ-071 — plano §1.1): o título é o
            cabeçalho semântico da seção (WCAG 2.1 AA). */}
        {SHELL_NAV_SECTIONS.map((section) => (
          <div key={section.title}>
            <h2 className="px-3 pb-1 text-[11px] font-semibold tracking-wide text-sidebar-foreground/50 uppercase">
              {section.title}
            </h2>
            <div className="space-y-0.5">
              {section.items.map((item) => {
                const active = isActivePath(pathname, item.href);
                const Icon = item.icon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={onNavigate}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "relative flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                      active
                        ? "bg-sidebar-accent text-sidebar-accent-foreground"
                        : "text-sidebar-foreground/70 hover:bg-sidebar-accent/60 hover:text-sidebar-accent-foreground",
                    )}
                  >
                    {active && (
                      <span
                        aria-hidden="true"
                        className="absolute top-1/2 left-0 h-4 w-0.5 -translate-y-1/2 rounded-r-full bg-sidebar-primary"
                      />
                    )}
                    <Icon className="size-4" aria-hidden="true" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="border-t border-sidebar-border p-3">
        <Button
          type="button"
          variant="ghost"
          onClick={() => void handleLogout()}
          className="w-full justify-start gap-2.5 text-sidebar-foreground/75 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
        >
          <LogOut className="size-4" aria-hidden="true" />
          Sair
        </Button>
      </div>
    </>
  );
}
