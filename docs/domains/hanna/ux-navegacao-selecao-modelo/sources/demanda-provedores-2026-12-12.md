# Demanda complementar do PO — cadastro de provedores (Copilot, Claude, ChatGPT, Qwen)

> **Data:** 2026-12-12
> **Origem:** conversa direta com o Product Owner (Tiago Ventura), durante a
> etapa `analysis` do run `ux-navegacao-selecao-modelo`
> **Classificação:** fonte de requisito bruto (expansão de escopo)

## Texto original do PO

> desejo: eu gostaria de poder cadastrar o copilot, claude, chatgpt ou usar o
> qwen apenas configurando

## Contexto

A specification vigente (`specification.md`, aprovada em 2026-12-12) define o
registry de modelos restrito ao contrato OpenAI-compatible (`chat/completions`),
com §3.2 excluindo explicitamente "novos provedores além do contrato
OpenAI-compatible já suportado". Esta demanda do PO amplia o escopo: o dono
deve poder cadastrar e usar provedores como GitHub Copilot, Claude (Anthropic),
ChatGPT (OpenAI) e Qwen "apenas configurando".

Esta fonte **altera o escopo aprovado** da specification e exige sua revisão
(novos requisitos de adaptadores/provedores) antes de o planejamento prosseguir
com o escopo antigo. Decisões de clarification a coletar antes de revisar a
spec: forma de autenticação de cada provedor (chaves próprias vs. login),
escopo exato de "Qwen" (local via llama-server já existente, DashScope/nuvem,
ou ambos), e se a expectativa é presets prontos por provedor ou cadastro
genérico com seleção de protocolo.
