import { BackupView } from "@/features/backup/backup-view";

export const metadata = {
  title: "HANNA — Backup",
};

// Backup e restauração (backup-restauracao — plano §5.1/decisão E1):
// página dedicada com último resultado, cópias recentes e restauração
// por ação humana explícita (RN-026); sem regra de negócio (padrão das
// páginas do grupo `(shell)`).
//
// SDD: REQ-059, REQ-060, AC-071, AC-074
export default function BackupPage() {
  return <BackupView />;
}
