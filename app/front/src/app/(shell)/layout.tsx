import { AppShell } from "@/components/shell/app-shell";

/**
 * Layout da área autenticada: aplica o shell (sidebar + topbar) a todas
 * as rotas do grupo `(shell)` sem alterar a URL das páginas.
 */
export default function AuthenticatedLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <AppShell>{children}</AppShell>;
}
