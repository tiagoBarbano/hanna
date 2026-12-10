import { z } from "zod";

import { createApiClient } from "@/lib/http/client";

/**
 * Contratos do estado e da restauração de backup (backend:
 * `features/backup/dto/models.py`).
 *
 * - `GET  /backups`         — estado das cópias + último resultado (REQ-060);
 * - `POST /backups/restore` — restauração **somente por ação humana**
 *   (RN-026): enfileira o job `backup_restore` (202, sem retry automático).
 *
 * SDD: REQ-059, REQ-060, RN-026, AC-071, AC-074
 */

export const backupCopyInfoSchema = z.object({
  name: z.string(),
  size_bytes: z.number(),
  modified_at: z.string(),
  /** ``verificada`` (registrada por execução do app) ou ``desconhecida`` (V-06). */
  verification: z.string(),
});

export type BackupCopyInfo = z.infer<typeof backupCopyInfoSchema>;

export const backupLastRunSchema = z.object({
  status: z.string(),
  summary: z.string(),
  updated_at: z.string().nullable(),
});

export type BackupLastRun = z.infer<typeof backupLastRunSchema>;

export const backupStatusResponseSchema = z.object({
  copies: z.array(backupCopyInfoSchema),
  last_run: backupLastRunSchema.nullable(),
});

export type BackupStatusResponse = z.infer<typeof backupStatusResponseSchema>;

export const restoreResponseSchema = z.object({
  job_id: z.string(),
  status: z.string(),
  artifact: z.string(),
});

export type RestoreResponse = z.infer<typeof restoreResponseSchema>;

const apiBaseUrl = process.env["NEXT_PUBLIC_API_BASE_URL"] ?? "/api/v1";
const client = createApiClient({ baseUrl: apiBaseUrl });

export function getBackupStatus(): Promise<BackupStatusResponse> {
  return client.get("/backups", backupStatusResponseSchema);
}

export function requestRestore(artifact: string): Promise<RestoreResponse> {
  return client.post("/backups/restore", restoreResponseSchema, { artifact });
}
