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
`docs/domains/hanna/mvp/` (specification aprovada; analysis aprovada; run
`docs/plan/sdd-runs/hanna-escopo-produto.json`).

**Responsabilidade:**
Construir o MVP da HANNA conforme a specification aprovada pelo Product Owner.

**Tecnologia:**
Conforme stack proposta no req.md §7.2 (a confirmar no Implementation Plan):
frontend Web (Next.js/TypeScript), backend Python (FastAPI), PostgreSQL +
pgvector. Diretórios de aplicação criados em 2026-12-06 por decisão do
Product Owner (Tiago Ventura); o conteúdo será criado apenas após aprovação
do plano (gates `implementationPlan` e `planValidation`).

**Ambientes (decisão do Product Owner, 2026-12-06):**
- **Desenvolvimento:** máquina local (WSL, NVIDIA RTX 4060 Laptop 8 GB,
  Docker 28.x) — apenas para desenvolvimento; não é alvo de produção.
- **Produção/hospedagem:** minipc (especificações a confirmar no benchmark
  de inferência — passo 6 do Implementation Plan). O modelo de inferência
  confirmado (Qwen 7–8B instruct Q4_K_M via llama.cpp, embeddings MiniLM
  384 dims) foi dimensionado para 12 GB (req.md §8); se o minipc não
  sustentar, reavaliar com o Product Owner.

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
