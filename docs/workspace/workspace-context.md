# Workspace Context

> Contexto geral do workspace utilizado pelos agentes de IA.

---

## 1. Workspace

**Nome:**
`template-sdd`

**Descrição:**
Template reutilizável de Specification-Driven Development para orientar o
trabalho de desenvolvimento assistido por IA.

**Objetivo:**
Centralizar o processo SDD, seus papéis, workflows, standards e adaptadores
para ferramentas de desenvolvimento.

**Domínio:**
Engenharia de software e processo de desenvolvimento.

---

## 2.1 HANNA (aplicação em desenvolvimento)

**Diretório:**
`app/` — com `app/back/` (backend) e `app/front/` (frontend)

**Tipo:**
Aplicação de produto (assistente pessoal de IA local-first)

**Descrição:**
HANNA — assistente pessoal de IA local-first, single-user, com interface Web,
chat, inferência local (GPU NVIDIA RTX 3060 12 GB), memória persistente com
embeddings, agentes, permissões, aprovações por operação, tarefas e dashboard.

**Domínio/feature SDD:**
`docs/domains/hanna/mvp/` (specification, analysis, implementationPlan e
planValidation aprovados; MVP fechado em 2026-12-07; run
`docs/plan/sdd-runs/hanna-escopo-produto.json`). Novas features entram por
runs SDD próprios, a partir do backlog em `docs/domains/hanna/backlog.md`.

**Responsabilidade:**
Construir a HANNA conforme as specifications aprovadas pelo Product Owner.

**Tecnologia (implementada conforme o Implementation Plan aprovado):**

- Backend: Python (FastAPI), asyncpg, PostgreSQL + pgvector, worker de jobs
  (APScheduler), Alembic (migrations V001–V009).
- Frontend: Next.js/TypeScript (App Router), Tailwind CSS + shadcn/ui.
- Inferência: Strata — servidor local OpenAI-compatible servindo
  `qwen4-35b-a3b-ud-iq3_xxs` (RTX 3060 12 GB); embeddings MiniLM 384 dims.
  O llama-server (llama.cpp, profile `llama` do compose, GGUF Qwen2.5-7B/
  Qwen3-4B Q4_K_M) permanece disponível para rollback.
- Testes: pytest (unit/integração, testcontainers) e Playwright (e2e).
- Diretórios de aplicação criados em 2026-12-06 por decisão do Product Owner
  (Tiago Ventura); o conteúdo foi criado após aprovação do plano e o MVP
  fechado em 2026-12-07 (ver
  `docs/domains/hanna/mvp/implementation-summary.md`).

**Ambientes:**

- **Desenvolvimento:** máquina local (AMD Ryzen 9 5900HX, NVIDIA RTX 3060
  12 GB, 32 GB RAM, WSL, Docker 28.x) — onde todo o projeto foi construído,
  incluindo o agente de codificação (também servido via Strata); não é alvo
  de produção. A configuração anterior (RTX 4060 Laptop 8 GB) e o benchmark
  de 2026-12-07 permanecem registrados em
  `docs/domains/hanna/mvp/sources/benchmark-dev-2026-12-07.md`.
- **Inferência (decisão do Product Owner, 2026-12-12, registrada no run
  `integracoes-mcp`):** a inferência do chat passou a apontar para o endpoint
  Strata OpenAI-compatible na LAN (opt-in
  `HANNA_INFERENCE_ALLOW_NON_LOOPBACK=true`; o default `false` preserva a
  RN-009 de inferência exclusivamente loopback), com
  `HANNA_INFERENCE_API_KEY` opcional. Desvio da RN-009 registrado, testado e
  validado ao vivo; o llama-server local permanece para rollback.
- **Produção/hospedagem:** a confirmar — o benchmark de inferência RN-010 na
  máquina-alvo segue pendente e os gates de deployment dependem dele (ver
  `docs/domains/hanna/backlog.md`). O plano original (Qwen 7–8B Q4_K_M via
  llama.cpp dimensionado para 12 GB, req.md §8) foi superado pela decisão de
  2026-12-12 e deve ser reavaliado com o Product Owner.

## 2.2 SDD Template

**Diretório:**
`.`

**Tipo:**
Template e documentação de processo

**Descrição:**
Repositório com definições compartilhadas do processo SDD e integrações para
assistentes de desenvolvimento.

**Responsabilidade:**
Manter as definições canônicas do processo e os pontos de entrada das
ferramentas em um único workspace.

**Objetivo:**
Oferecer uma estrutura reutilizável para conduzir demandas de software desde a
specification até revisão e implantação.

**Tecnologia:**
Markdown, JSON e pacote de extensão VS Code.

### Jira

**Projeto/Key:**
Não configurado neste workspace.

### Confluence

**Espaço:**
Não configurado neste workspace.

### Relacionamentos

* A aplicação HANNA (seção 2.1) consome as definições canônicas deste workspace (kit SDD, standards e templates) e seus artefatos ficam em `docs/domains/hanna/mvp/`.
