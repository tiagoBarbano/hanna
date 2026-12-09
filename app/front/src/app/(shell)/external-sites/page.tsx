import { ExternalSitesView } from "@/features/external-sites/external-sites-view";

export const metadata = {
  title: "HANNA — Sites permitidos",
};

// Sites permitidos (sites-permitidos — plano §5.1): página da seção da
// allowlist de sites externos; sem regra de negócio (padrão das páginas
// do grupo `(shell)`).
export default function ExternalSitesPage() {
  return <ExternalSitesView />;
}
