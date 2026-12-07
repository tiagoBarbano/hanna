# HANNA Frontend

Interface Web do assistente pessoal local HANNA (MVP) — única superfície de
interação (REQ-001).

## Stack

- Next.js (App Router) + TypeScript strict (sem `any`)
- Tailwind CSS + shadcn/ui (adição registrada na tensão T7 do plano)
- ESLint (regras do standard `frontend/nextjs-typescript.md` §10.1) + Prettier
- Zod para validação de respostas em runtime (`src/lib/http/`)

## Desenvolvimento local

```bash
npm install
npm run dev        # http://localhost:3000
npm run lint
npm run typecheck
npm run format:check
npm run build
```

A API é acessada via `NEXT_PUBLIC_API_BASE_URL` (default
`http://localhost:8001/api/v1` — o compose mapeia 8001->8000 no host).

## Estrutura (feature-first, plano §5.2)

```
src/
  app/              # rotas e layouts (composição; sem regra de negócio)
  features/<f>/     # componentes, hooks, schemas Zod, tipos
  lib/http/         # cliente HTTP central (validação runtime)
```

Autenticação: sessão mantida pelo backend em cookie HttpOnly; o front apenas
chama `POST /auth/login`, `GET /auth/session`, `POST /auth/logout`
(`src/features/auth/`).
