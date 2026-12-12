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
  MonitorCog,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";

export interface ShellNavItem {
  href: string;
  label: string;
  icon: LucideIcon;
}

/** Seção do menu agrupado com título e itens (REQ-071). */
export interface NavSection {
  title: string;
  items: ShellNavItem[];
}

/**
 * Menu da área autenticada agrupado em seções com títulos (REQ-071 —
 * plano §1.1): fonte única de sidebar desktop, drawer mobile e título
 * da topbar. A ordem e os itens são exatos de REQ-071 (AC-085).
 */
// SDD: REQ-071, AC-085
export const SHELL_NAV_SECTIONS: NavSection[] = [
  {
    title: "Principal",
    items: [
      { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
      { href: "/chat", label: "Chat", icon: MessageSquare },
    ],
  },
  {
    title: "Operação",
    items: [
      { href: "/tasks", label: "Tarefas", icon: ListTodo },
      { href: "/schedules", label: "Agendamentos", icon: CalendarClock },
      { href: "/approvals", label: "Aprovações", icon: ShieldCheck },
      { href: "/activities", label: "Atividades", icon: Activity },
    ],
  },
  {
    title: "Dados & Agentes",
    items: [
      { href: "/memory", label: "Memória", icon: Brain },
      { href: "/agents", label: "Agentes", icon: Bot },
    ],
  },
  {
    title: "Integrações",
    items: [
      // SDD: REQ-061..066 (integracoes-mcp — servidor MCP + conectores).
      { href: "/mcp", label: "MCP", icon: Cable },
      // SDD: REQ-022 (sites-permitidos — plano §5.1).
      { href: "/external-sites", label: "Sites permitidos", icon: Globe },
    ],
  },
  {
    title: "Sistema",
    items: [
      // SDD: REQ-059/REQ-060 (backup-restauracao — decisão E1 do plano).
      { href: "/backup", label: "Backup", icon: DatabaseBackup },
      // SDD: REQ-071/REQ-072 (registry de modelos — ux-navegacao-selecao-modelo).
      { href: "/models", label: "Modelos", icon: MonitorCog },
    ],
  },
];

/** Itens achatados (ordem das seções) — busca rota→item e contagens. */
export const SHELL_NAV_ITEMS: ShellNavItem[] = SHELL_NAV_SECTIONS.flatMap(
  (section) => section.items,
);

/** Busca o item de navegação ativo para um pathname (topbar — AC-085). */
export function findNavItem(pathname: string): ShellNavItem | undefined {
  return SHELL_NAV_ITEMS.find((item) => isActivePath(pathname, item.href));
}

/** Indica se `pathname` pertence à rota `href` (rota exata ou sub-rota). */
export function isActivePath(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}
