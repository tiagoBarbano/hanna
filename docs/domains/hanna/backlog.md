# Backlog de features — HANNA

Registro de ideias priorizadas pelo Product Owner (Tiago Ventura,
2026-12-09) após a entrega das features até `codeReview`. Este documento
é o ponto de partida para novos runs SDD; cada feature escolhida vira um
run com specification própria (o backlog não as aprova).

## Em andamento

(nenhuma — `deployment` de `digest-diario-mural` bloqueado até as specs
do minipc/benchmark; próximo run depende de escolha do PO)

## Entregues (até `codeReview`)

- **`digest-diario-mural`** — digest diário no mural gerado por inferência
  local (concluído em 2026-12-10; commits `a3de401`..`4f03a51`; gate
  `deployment` bloqueado até as specs do minipc/benchmark).
- **`consulta-web-agente`** — consulta à internet pelo agente com aprovação
  por domínio, Opção B (concluído em 2026-12-10; commits `ad91341`..`5144195`).
- **`chat-que-age`** — chat propõe ações estruturadas com aprovação explícita
  (concluído em 2026-12-10; commit `31dce56`).
- `agendamentos-tarefas`, `sites-permitidos`, `dashboard-ultima-execucao`,
  `dashboard-execucoes-postits`, `dashboard-mural-postits`,
  `sites-conteudo-livre`, MVP.

## Backlog priorizado (próximo após `consulta-web-agente`)

| # | Feature | Justificativa | Esforço estimado |
|---|---------|---------------|------------------|
| 1 | ~~**Digest diário no mural**~~ | Entregue em `digest-diario-mural` (2026-12-10) | — |
| 2 | **`comando_local` ativado** | Infraestrutura já existe (CommandService com permissão + aprovação + `tool_executions`), dormente até resolução de F-01/F-02 (sandbox GPU/segurança) e seed da ferramenta | Médio-alto |
| 3 | **Monitoramento de pastas/arquivos** | HANNA observa pasta local, indexa documentos com os embeddings existentes (pgvector) e responde perguntas sobre os arquivos | Médio |
| 4 | **Gatilhos além de cron** | Agendamentos por evento: arquivo novo; página mudou (reusa o gateway de conteúdo livre de `sites-conteudo-livre` para vigilância) | Médio |
| 5 | **Backup e restauração** | Backup agendado de banco + memória + configurações, com verificação; pré-requisito prático de produção/deployment | Baixo-médio |
| 6 | **Gestão de modelos no app** | Baixar/trocar modelos e benchmark de inferência pela UI (alimenta o passo 6 do plano do MVP e o deployment) | Médio |
| 7 | **Voz local (STT/TTS)** | Falar com a HANNA com whisper.cpp + piper; coerente com local-first, porém mais infra | Alto |
| 8 | **PWA / notificações push** | Instalar como app com Web Push; complementa as notificações in-app | Médio |
| 9 | **Exportação de relatórios** | Execuções e resumos em Markdown/PDF baixáveis | Baixo |

## Já coberto (não re-registrar)

- **Memória ativa no chat (RAG)** — já entregue no MVP (REQ-004/005):
  busca semântica por embeddings com injeção no prompt
  (`conversations/service.py::build_context`).

## Critérios de entrada no backlog

Uma ideia entra aqui quando o PO a considerar; a priorização final e o
início de cada run dependem de decisão explícita do PO (gate
`specification` de cada feature).

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Backlog inicial após roadmap de features; `chat-que-age` em andamento | Agente SDD (a pedido do PO) |
| 2026-12-10 | `chat-que-age` entregue até codeReview; nova feature `consulta-web-agente` registrada e em andamento (Opção B — aprovação por domínio, decidida pelo PO na conversa) | Agente SDD (a pedido do PO) |
| 2026-12-10 | `consulta-web-agente` entregue até codeReview (gates testing/codeReview aprovados por Tiago Ventura; commits `ad91341`..`5144195` pushados) | Agente SDD (a pedido do PO) |
