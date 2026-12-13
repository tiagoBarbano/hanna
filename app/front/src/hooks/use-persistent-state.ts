"use client";

import { useCallback, useSyncExternalStore } from "react";

/**
 * SDD: REQ-083, AC-101 — estado de UI persistido em `localStorage`.
 *
 * Implementado com `useSyncExternalStore` (evita `setState` em effect e
 * mismatch de hidratação):
 * - o snapshot do servidor é sempre o padrão (expandido);
 * - no cliente, a leitura ocorre do `localStorage`; valor ausente/
 *   corrompido ou storage indisponível mantém o padrão sem lançar erro
 *   (fallback exigido pela specification);
 * - cada alteração grava a chave e notifica os assinantes.
 */

type Listener = () => void;

const listeners = new Map<string, Set<Listener>>();

function subscribe(key: string, onChange: Listener): () => void {
  let set = listeners.get(key);
  if (!set) {
    set = new Set();
    listeners.set(key, set);
  }
  set.add(onChange);
  return () => {
    set.delete(onChange);
  };
}

function readStored(key: string, defaultValue: boolean): boolean {
  try {
    const stored = window.localStorage.getItem(key);
    if (stored === "true") {
      return true;
    }
    if (stored === "false") {
      return false;
    }
    return defaultValue;
  } catch {
    // localStorage indisponível (ex.: modo privado restrito): padrão.
    return defaultValue;
  }
}

export function usePersistentState(
  key: string,
  defaultValue: boolean,
): [boolean, (value: boolean) => void] {
  const value = useSyncExternalStore(
    useCallback((onChange: Listener) => subscribe(key, onChange), [key]),
    () => readStored(key, defaultValue),
    () => defaultValue,
  );

  const update = useCallback(
    (next: boolean) => {
      try {
        window.localStorage.setItem(key, next ? "true" : "false");
      } catch {
        // Sem persistência disponível: o estado segue apenas em memória.
      }
      listeners.get(key)?.forEach((listener) => listener());
    },
    [key],
  );

  return [value, update];
}
