"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Menu, PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import { cn } from "cn";

// O drawer fecha pela navegação (onNavigate em SidebarContent) e por
// Escape; não é preciso sincronizar com o pathname via effect.

import { Button } from "@/components/ui/button";
import { ThemeToggle } from "@/components/shell/theme-toggle";
import { SidebarContent } from "@/components/shell/sidebar-content";
import { findNavItem } from "@/components/shell/nav-items";
import { usePersistentState } from "@/hooks/use-persistent-state";

export interface AppShellProps {
  children: React.ReactNode;
}

/**
 * Shell da área autenticada: sidebar fixa em desktop, drawer em mobile,
 * topbar com título da seção e troca de tema. O conteúdo é renderizado
 * dentro de `<main>` com rolagem própria.
 */
export function AppShell({ children }: AppShellProps) {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  // SDD: REQ-081, AC-099, REQ-083, AC-101 — recolhimento da sidebar
  // desktop, persistido entre sessões (fallback: expandido).
  const [sidebarCollapsed, setSidebarCollapsed] = usePersistentState(
    "hanna.sidebar.collapsed",
    false,
  );

  // Tecla Escape fecha o drawer mobile.
  useEffect(() => {
    if (!menuOpen) {
      return;
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMenuOpen(false);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [menuOpen]);

  // Busca rota→item sobre a estrutura agrupada (REQ-071 — título da topbar).
  const currentPage = findNavItem(pathname);

  return (
    <div className="flex h-dvh overflow-hidden">
      <aside
        id="sidebar-principal"
        className={cn(
          "hidden shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-[width] duration-200 md:flex",
          sidebarCollapsed ? "w-14" : "w-60",
        )}
      >
        {/* SDD: REQ-081, AC-099 — controle de recolhimento (modo só-ícones). */}
        <div
          className={cn(
            "flex shrink-0 items-center border-b border-sidebar-border",
            sidebarCollapsed ? "justify-center p-2" : "justify-end p-2",
          )}
        >
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            aria-label={
              sidebarCollapsed ? "Expandir menu de navegação" : "Recolher menu de navegação"
            }
            aria-expanded={!sidebarCollapsed}
            aria-controls="sidebar-principal"
            onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
            className="text-sidebar-foreground/70 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
          >
            {sidebarCollapsed ? (
              <PanelLeftOpen className="size-4" aria-hidden="true" />
            ) : (
              <PanelLeftClose className="size-4" aria-hidden="true" />
            )}
          </Button>
        </div>
        <SidebarContent collapsed={sidebarCollapsed} />
      </aside>

      {menuOpen && (
        <div className="fixed inset-0 z-50 md:hidden">
          <button
            type="button"
            aria-label="Fechar menu de navegação"
            onClick={() => setMenuOpen(false)}
            className="absolute inset-0 bg-black/50"
          />
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Menu de navegação"
            className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col bg-sidebar text-sidebar-foreground shadow-2xl"
          >
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-label="Fechar menu"
              onClick={() => setMenuOpen(false)}
              className="absolute top-3 right-3 text-sidebar-foreground/70 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
            >
              <X className="size-4" aria-hidden="true" />
            </Button>
            <SidebarContent onNavigate={() => setMenuOpen(false)} />
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-2 border-b bg-background/80 px-3 backdrop-blur md:px-6">
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            className="md:hidden"
            aria-label="Abrir menu de navegação"
            onClick={() => setMenuOpen(true)}
          >
            <Menu className="size-4" aria-hidden="true" />
          </Button>
          <span className="truncate text-sm font-medium text-muted-foreground">
            {currentPage?.label ?? "HANNA"}
          </span>
          <div className="ml-auto flex items-center gap-1">
            <ThemeToggle />
          </div>
        </header>

        <main className="flex min-h-0 flex-1 flex-col overflow-y-auto">{children}</main>
      </div>
    </div>
  );
}
