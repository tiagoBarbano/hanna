import { DashboardView } from "@/features/dashboard/dashboard-view";

export const metadata = {
  title: "HANNA — Dashboard",
};

// Dashboard inicial (passo 12 — REQ-013/AC-014).
export default function DashboardPage() {
  return <DashboardView />;
}
