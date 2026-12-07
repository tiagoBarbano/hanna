"use client";

import { Moon, Sun } from "lucide-react";

import { Button } from "@/components/ui/button";

/**
 * Alterna o tema claro/escuro da aplicação (classe `.dark` no `<html>`),
 * persistindo a escolha em `localStorage`. Os ícones usam variantes `dark:`
 * para evitar dessincronização de hidratação.
 */
export function ThemeToggle() {
  function toggleTheme() {
    const root = document.documentElement;
    const nextIsDark = !root.classList.contains("dark");
    root.classList.toggle("dark", nextIsDark);
    try {
      localStorage.setItem("hanna-theme", nextIsDark ? "dark" : "light");
    } catch {
      // localStorage indisponível: o tema continua valendo para a sessão.
    }
  }

  return (
    <Button
      type="button"
      variant="ghost"
      size="icon-sm"
      onClick={toggleTheme}
      aria-label="Alternar tema claro ou escuro"
      title="Alternar tema"
    >
      <Sun className="size-4 dark:hidden" aria-hidden="true" />
      <Moon className="hidden size-4 dark:block" aria-hidden="true" />
    </Button>
  );
}
