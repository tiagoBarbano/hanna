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
  /**
   * SDD: REQ-081, AC-099 — modo só-ícones (sidebar desktop recolhida).
   * O drawer mobile nunca usa este modo (spec §3.2).
   */
  collapsed?: boolean;
}

/**
 * Conteúdo da sidebar: marca, navegação principal e encerramento de
 * sessão. Compartilhado entre a sidebar desktop e o drawer mobile.
 */
export function SidebarContent({ onNavigate, collapsed = false }: SidebarContentProps) {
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
        aria-label="HANNA — painel"
        className={cn(
          "flex items-center pt-5 pb-4",
          collapsed ? "justify-center px-2" : "gap-2.5 px-4",
        )}
      >
        <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-linear-to-br from-violet-500 to-fuchsia-500 text-white shadow-md shadow-violet-500/25">
          <Sparkles className="size-4" aria-hidden="true" />
        </span>
        {!collapsed && (
          <span className="flex min-w-0 flex-col">
            <span className="truncate text-sm font-semibold tracking-tight">HANNA</span>
            <span className="truncate text-[11px] text-sidebar-foreground/60">
              assistente pessoal local
            </span>
          </span>
        )}
      </Link>

      <nav
        aria-label="Navegação principal"
        className="flex-1 space-y-3 overflow-y-auto px-3 py-2"
      >
        {/* Seções com títulos (REQ-071 — plano §1.1): o título é o
            cabeçalho semântico da seção (WCAG 2.1 AA). */}
        {SHELL_NAV_SECTIONS.map((section) => (
          <div key={section.title}>
            <h2
              className={cn(
                "text-[11px] font-semibold tracking-wide text-sidebar-foreground/50 uppercase",
                collapsed ? "sr-only" : "px-3 pb-1",
              )}
            >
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
                    aria-label={collapsed ? item.label : undefined}
                    title={collapsed ? item.label : undefined}
                    className={cn(
                      "relative flex items-center rounded-lg text-sm font-medium transition-colors",
                      collapsed ? "justify-center px-2 py-2" : "gap-2.5 px-3 py-2",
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
                    {!collapsed && <span>{item.label}</span>}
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
          aria-label={collapsed ? "Sair" : undefined}
          title={collapsed ? "Sair" : undefined}
          onClick={() => void handleLogout()}
          className={cn(
            "w-full text-sidebar-foreground/75 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
            collapsed ? "justify-center px-2" : "justify-start gap-2.5",
          )}
        >
          <LogOut className="size-4" aria-hidden="true" />
          {!collapsed && "Sair"}
        </Button>
      </div>
    </>
  );
}
