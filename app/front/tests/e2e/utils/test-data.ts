import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

/**
 * Dados determinísticos dos testes e2e (standard §23/§45).
 *
 * A senha do usuário único (RN-006) nunca é hardcoded: é lida da
 * variável de ambiente ou do `.env` da raiz do workspace (mesma fonte
 * usada pelo docker compose).
 */

function findRootEnvFile(): string | null {
  let dir = __dirname;
  for (let depth = 0; depth < 8; depth += 1) {
    const candidate = path.join(dir, ".env");
    if (existsSync(candidate)) {
      return candidate;
    }
    const parent = path.dirname(dir);
    if (parent === dir) {
      break;
    }
    dir = parent;
  }
  return null;
}

function rootEnvValue(key: string): string | undefined {
  const envFile = findRootEnvFile();
  if (envFile === null) {
    return undefined;
  }
  const content = readFileSync(envFile, "utf-8");
  for (const line of content.split("\n")) {
    const prefix = `${key}=`;
    if (line.startsWith(prefix)) {
      return line.slice(prefix.length).trim().replace(/^["']|["']$/g, "");
    }
  }
  return undefined;
}

/** Senha do usuário único para o fluxo de login e2e. */
export function e2ePassword(): string {
  const password =
    process.env["HANNA_E2E_PASSWORD"] ??
    process.env["HANNA_SINGLE_USER_PASSWORD"] ??
    rootEnvValue("HANNA_SINGLE_USER_PASSWORD");
  if (password === undefined || password === "") {
    throw new Error(
      "Defina HANNA_E2E_PASSWORD/HANNA_SINGLE_USER_PASSWORD (ou o .env da raiz) para executar os testes e2e.",
    );
  }
  return password;
}

/** Sufixo único por execução: isola os dados criados pelos testes. */
export function uniqueSuffix(): string {
  return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
}
