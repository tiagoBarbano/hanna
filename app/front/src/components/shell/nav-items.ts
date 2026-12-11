import {
  Activity,
  Bot,
  Brain,
  Cable,
  CalendarClock,
  DatabaseBackup,
  Globe,
  LayoutDashboard,
  ListTodo,
  MessageSquare,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";

export interface ShellNavItem {
  href: string;
  label: string;
  icon: LucideIcon;
}

/** Itens de navegação da área autenticada (sidebar + drawer mobile). */
export const SHELL_NAV_ITEMS: ShellNavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/tasks", label: "Tarefas", icon: ListTodo },
  { href: "/schedules", label: "Agendamentos", icon: CalendarClock },
  // SDD: REQ-022 (sites-permitidos — plano §5.1).
  { href: "/external-sites", label: "Sites permitidos", icon: Globe },
  { href: "/memory", label: "Memória", icon: Brain },
  { href: "/agents", label: "Agentes", icon: Bot },
  { href: "/approvals", label: "Aprovações", icon: ShieldCheck },
  { href: "/activities", label: "Atividades", icon: Activity },
  // SDD: REQ-061..066 (integracoes-mcp — servidor MCP + conectores).
  { href: "/mcp", label: "MCP", icon: Cable },
  // SDD: REQ-059/REQ-060 (backup-restauracao — decisão E1 do plano).
  { href: "/backup", label: "Backup", icon: DatabaseBackup },
  { href: "/chat", label: "Chat", icon: MessageSquare },
];

/** Indica se `pathname` pertence à rota `href` (rota exata ou sub-rota). */
export function isActivePath(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}
