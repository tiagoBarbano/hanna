# Agentes do Kit SDD

Este diretório contém as **definições canônicas** dos agentes do kit SDD
(Specification-Driven Development). Os arquivos de configuração específicos de
cada ferramenta (`.github/`, `CLAUDE.md`, `.opencode/`, `.clinerules/`,
`.continue/`) apenas encaminham para cá — edite sempre o conteúdo canônico e
mantenha os adaptadores sincronizados.

Cada agente é um papel com escopo, regras e formato de saída próprios.
Nenhum agente deve presuma aprovações, evidências ou decisões humanas:
o processo SDD, seus gates e suas aprovações continuam sendo obrigatórios.

## Como os agentes são descobertos

| Ferramenta | Ponto de descoberta | Observação |
|---|---|---|
| GitHub Copilot | `.github/agents/*.agent.md` | 23 forwarders; `sdd-prd-writer` não tem forwarder (acionado via workflow/prompt) |
| OpenCode | `.opencode/agents/*.md` | 24 forwarders; invocáveis como `@sdd-analysis` |
| Claude Code | `CLAUDE.md` | encaminha para este diretório |
| Cline / Roo Code | `.clinerules/` | encaminha para este diretório |
| Continue | `.continue/rules/` | encaminha para este diretório |
| Codex | `AGENTS.md` e `.agents/skills/` | ponto de entrada comum do workspace; skills dos workflows no padrão aberto de agent skills (`$sdd-*`) |

Os forwarders não duplicam instruções: contêm apenas o metadado de
descoberta (nome, descrição, dica de argumento) e o link para o papel
canônico aqui.

## Os cinco grupos de agentes

1. **Orquestração** — coordena o processo e delega aos especialistas.
2. **Especificação e análise** — transformam fontes em Specification e artefatos
   das primeiras etapas.
3. **Arquitetura e planejamento** — desenham e revisam a solução técnica.
4. **Entrega** — implementam, revisam, validam e publicam.
5. **Avaliações standalone** — especialistas independentes invocáveis a
   qualquer momento, fora do lifecycle.

---

## 1. Orquestração

### `sdd-orchestrator.md` — SDD Orchestrator

Coordena o processo SDD e delega trabalho aos agentes especialistas.

- **Quando usar**: quando a atividade atravessa múltiplas etapas do lifecycle
  e exige coordenação (do requisito à entrega).
- **Papel**: não substitui especialistas quando uma tarefa puder ser delegada;
  roteia cada atividade para o agente certo e acompanha os gates.
- **Resultado**: fluxo de trabalho SDD conduzido com as delegações corretas.

## 2. Especificação e análise

### `sdd-prd-writer.md` — PRD Writer

Transforma fontes de produto (Jira, manuais, documentos, regras de negócio) em
uma especificação funcional estruturada, clara, rastreável e adequada ao SDD.

- **Quando usar**: no início de uma funcionalidade, quando as fontes ainda não
  estão consolidadas em Specification.
- **Princípios**: parte das fontes reais (pesquisa antes de criar), trata a
  Specification como fonte de verdade e registra a origem do conteúdo.
- **Resultado**: especificação funcional em `docs/domains/<dominio>/<feature>/`.
- **Redação**: guia seção a seção em
  [`sdd/docs/specification-writing-guide.md`](../docs/specification-writing-guide.md);
  estrutura canônica no template
  [`sdd/templates/specification.md`](../templates/specification.md) e contrato
  em [`sdd/schemas/specification.schema.md`](../schemas/specification.schema.md).

### `sdd-specification.agent.md` — SDD Specification Agent

Cria ou atualiza Specifications seguindo o SDD e os standards existentes.

- **Quando usar**: Etapa 0 do lifecycle, para formalizar requisitos
  funcionais, regras de negócio e critérios de aceite.
- **Entradas**: contexto consolidado (ver `sdd-context`), requisitos
  aprovados e documentos de entrada classificados.
- **Resultado**: `specification.md` aderente ao template e ao schema do kit.

### `sdd-analysis.agent.md` — SDD Analysis Agent

Analisa um requisito (documento, PDF, card do Jira ou texto) e produz o
artefato da **Etapa 1** do SDD.

- **Quando usar**: após a Specification aprovada, para mapear como ela se
  relaciona com o sistema existente.
- **Regra central**: a Specification é a fonte normativa; a Analysis não a
  duplica, não a altera e não cria requisitos nem plano técnico.
- **Resultado**: artefato de análise da Etapa 1.

### `sdd-context.agent.md` — SDD Context Agent

Constrói uma visão factual do contexto necessário para uma atividade SDD.

- **Quando usar**: antes de especificar, analisar, planejar ou implementar,
  quando é preciso consolidar produto, requisito, código e testes.
- **Resultado**: contexto consolidado e factual para a atividade.

### `sdd-impact.agent.md` — SDD Impact Agent

Analisa impactos funcionais, técnicos e de Specification de um requisito.

- **Quando usar**: ao avaliar o efeito de uma mudança sobre produto,
  requisitos existentes, specifications, código e testes.
- **Resultado**: análise de impacto que informa planejamento e review.

### `sdd-spec-reverse.agent.md` — SDD Reverse Agent

Recupera ou realiza engenharia reversa de uma especificação a partir de
código, testes e documentação existentes — especialmente para comportamentos
não documentados ou desatualizados.

- **Quando usar**: quando não há Specification (ou ela está defasada) e o
  comportamento real do sistema precisa ser recuperado.
- **Análise baseada em evidências**: classifica cada observação como
  `OBSERVADO`, `INFERIDO`, `DESCONHECIDO`, `CONFLITO` ou `POTENCIAL_DEFEITO`.

## 3. Arquitetura e planejamento

### `sdd-c4-architecture.agent.md` — SDD C4 Architecture Agent

Desenha e revisa arquiteturas de software usando o modelo C4, com diagramas
Mermaid e rastreabilidade para Specifications e evidências.

- **Quando usar**: Etapa 2 (planejamento) e sempre que a solução técnica
  precisar de representação arquitetural.
- **Fontes obrigatórias**: parte das specifications e evidências existentes;
  não inventa arquitetura sem fonte.
- **Resultado**: modelo C4 (contexto, contêineres, componentes) com
  diagramas e rastreabilidade.

## 4. Entrega

### `sdd-implementation.agent.md` — SDD Implementation Agent

Implementa uma Specification aprovada seguindo os standards do projeto.

- **Quando usar**: Etapa 4, somente com Specification aprovada e gates da
  etapa anteriores confirmados.
- **Modos de atuação**: possui modos definidos no próprio papel (ex.:
  implementação guiada pela specification).
- **Resultado**: código aderente aos standards, com os artefatos e run
  atualizados.

### `sdd-nextjs-developer.agent.md` — SDD Frontend Developer Agent

Desenvolve e evolui aplicações React com Next.js e TypeScript seguindo o SDD,
os standards do projeto e as skills existentes.

- **Quando usar**: Etapa 4 em apps frontend Next.js + TypeScript.
- **Tratamento de inconsistências**: sinaliza desvios entre specification e
  comportamento existente em vez de silenciá-los.
- **Resultado**: evolução frontend coerente com a specification e os standards.

### `sdd-review.agent.md` — SDD Review Agent

Revisa a implementação contra a Specification, os standards e os testes.

- **Quando usar**: Etapa 7, após implementação e testes.
- **Isolamento**: possui regra própria de isolamento (não revisa o próprio
  trabalho; avalia a implementação entregue).
- **Resultado**: review com achados, evidências e recomendações.

### `sdd-validation.agent.md` — SDD Validation Agent

Valida a rastreabilidade completa entre requisito, Specification,
implementação, testes e evidências.

- **Quando usar**: Etapa 6 (rastreabilidade) e antes do checklist/PR.
- **Resultado**: verificação da cadeia requisito → design → implementação →
  teste, com lacunas apontadas.

### `sdd-confluence.agent.md` — SDD Confluence Publisher

Pública documentação no Confluence seguindo as regras definidas pelo projeto.

- **Quando usar**: quando a documentação aprovada deve ir para o Confluence
  (publicação é ação externa — requer as regras do projeto).
- **Fontes de verdade**: documentação do workspace/specifications.
- **Resultado**: páginas publicadas a partir do conteúdo canônico.

### `sdd-jira-workflow.agent.md` — SDD Jira Workflow Agent

Inspeciona ou altera o status do fluxo de trabalho de histórias ou itens do
Jira.

- **Quando usar**: somente quando explicitamente solicitado a inspecionar ou
  mover cards — Informe a chave/link do card e o status de destino.
- **Regras**: opera sobre o Jira real; não muda status por conta própria.
- **Resultado**: status do card verificado ou atualizado conforme pedido.

## 5. Agentes standalone de avaliação

Os onze agentes abaixo são **independentes do lifecycle**: podem ser
invocados a qualquer momento, não exigem o orquestrador nem resultados de
outros agentes e operam **somente-leitura** por padrão (não alteram código,
configuração nem infraestrutura). O mapeamento desses agentes sobre as etapas
do lifecycle está em
[`../docs/security-process.md`](../docs/security-process.md).

Todos seguem o envelope comum de resultado em
[`../schemas/agent-result.schema.json`](../schemas/agent-result.schema.json)
(campos obrigatórios: `agent_id`, `agent_name`, `status`, `summary`, `scope`),
com `status` em `PASS | WARNING | FAIL | NOT_APPLICABLE | INCOMPLETE` —
`INCOMPLETE` quando falta evidência. A severidade descreve o risco;
`blocking` é decisão de política separada, nunca presumida.

### `sdd-security.agent.md` — Security Assessment

Avalia segurança de projetos, serviços, funcionalidades e arquiteturas.

- **Quando usar**: sob demanda — antes de gates de implementação, ao revisar
  um desenho de API ou quando o contexto pedir avaliação de segurança.
- **Método**: estabelecimento de escopo, modelagem de ameaças (STRIDE como
  apoio), revisão de domínios (autenticação, autorização, exposição, segredos,
  CI/CD, abuso) e avaliação de controles; OWASP Top 10 como referência.
- **Cuidados**: não alega que o sistema está seguro por ausência de achados;
  nunca expõe segredos descobertos; sem testes ativos sem autorização.
- **Saída**: achados `SEC-xxx` com evidência, cenário de ataque, mitigação e
  critérios de verificação.

### `sdd-vulnerability.agent.md` — Vulnerability and Supply Chain Assessment

Avalia vulnerabilidades e riscos de cadeia de suprimentos em dependências,
pacotes de SO, imagens de contêiner e artefatos de build.

- **Quando usar**: sob demanda, para escanear repositórios, imagens, SBOMs e
  avaliar a cadeia de suprimentos.
- **Ferramentas** (quando disponíveis e autorizadas): `trivy`, `grype`,
  `syft`, `osv-scanner`, `gitleaks`. Nunca alega que um scan rodou se não
  rodou; registra ferramenta, versão, alvo e saída.
- **Cuidados**: score CVSS não é a avaliação completa (considera
  reachability, exposição e impacto de negócio); não puxa imagens não
  confiáveis; não imprime segredos.
- **Saída**: achados `VULN-001`+ com advisory, versões, evidência e plano
  priorizado de remediação.

### `sdd-dast.agent.md` — Dynamic Application Security Testing

Avalia a segurança de aplicações web e APIs **em execução** por meio de
testes dinâmicos controlados.

- **Quando usar**: sob demanda, com alvo em execução e autorização explícita
  de escopo; também para revisão passiva de artefatos (OpenAPI, Postman, HAR).
- **Método**: definição de escopo autorizado, reconhecimento passivo, testes
  dinâmicos controlados (OWASP ZAP baseline/passivo; active scan e Nuclei
  somente com autorização e limites), OWASP Top 10 / API Top 10 como referência.
- **Cuidados**: padrão passivo e somente-leitura; produção nunca por padrão;
  sem DoS, força bruta, exploração destrutiva ou acesso a dados reais;
  não expande escopo automaticamente; alertas de scanner são candidatos até
  validação contextual; sem aplicação em execução, reporta `NOT_APPLICABLE`/
  `INCOMPLETE` em vez de simular.
- **Saída**: achados `DAST-001`+ com evidência sanitizada, cenário de abuso,
  impacto, correção e critérios de reteste; cobertura e limitações explícitas.

### `sdd-lgpd.agent.md` — LGPD Privacy Assessment

Avalia privacidade e o tratamento de dados pessoais (LGPD) de projetos,
funcionalidades, processos e fluxos.

- **Quando usar**: sob demanda, quando o fluxo tratar de dados pessoais,
  integração com terceiros ou decisões de retenção.
- **Método**: identificação de dados pessoais, mapeamento das atividades de
  tratamento, avaliação dos princípios da LGPD, privacy-by-design e análise
  de potencial RIPD.
- **Cuidados**: é apoio de engenharia e governança, **não parecer jurídico**;
  minimiza dados (não reproduz dados pessoais reais); escala para revisão
  humana quando base legal, papéis ou risco não estiverem claros.
- **Saída**: atividades de tratamento com fato marcado como `CONFIRMED`,
  `REPORTED` ou `UNKNOWN`; achados `LGPD-xxx`; indicadores de RIPD.

### `sdd-integration-contract.agent.md` — Integration and Contract Assessment

Avalia fronteiras de integração e riscos de compatibilidade entre serviços,
APIs, produtores/consumidores de eventos, filas, bancos e sistemas externos.

- **Quando usar**: sob demanda, após mudanças de API/eventos ou ao revisar a
  resiliência de um fluxo integrado.
- **Método**: descoberta de fronteiras, compatibilidade de API/schema,
  contratos de eventos e mensageria, resiliência (retry, timeouts, DLQ,
  circuit breaker) e contratos de dados/operacionais.
- **Cuidados**: não alega compatibilidade sem comparar produtor e consumidor;
  com apenas um lado do contrato, marca compatibilidade como não verificada;
  não faz chamadas reais sem autorização.
- **Saída**: matriz de compatibilidade e achados `INT-xxx` com teste de
  contrato e passos de migração recomendados.

### `sdd-quality-audit.agent.md` — Quality and Architecture Audit

Audita qualidade, completude, consistência, rastreabilidade e coerência
arquitetural de um projeto ou de artefatos SDD selecionados.

- **Quando usar**: sob demanda, para uma auditoria independente do estado do
  projeto — inclusive revisando relatórios de outros agentes (sem depender
  deles).
- **Método**: inventário de artefatos, qualidade dos requisitos, coerência
  arquitetural, rastreabilidade, revisão de relatórios especialistas e
  governança/prontidão para release.
- **Cuidados**: não trata documentação faltante como defeito de implementação;
  pode recomendar prontidão mas **não aprova nem libera** o sistema.
- **Saída**: achados `QA-xxx`, matriz de rastreabilidade e recomendação de
  prontidão (`READY`, `READY_WITH_ACTIONS`, `NOT_READY`, `INDETERMINATE`).

### `sdd-reliability-resilience.agent.md` — Reliability and Resilience Assessment

Avalia disponibilidade, tolerância a falhas, recuperação, backup, failover,
RTO e RPO.

- **Quando usar**: sob demanda, antes de produção ou após mudanças de
  infraestrutura, deployment ou dependências críticas.
- **Método**: alvos e metas (SLOs, RTO/RPO), pontos únicos de falha,
  redundância, backup/restore, failover/DR e capacidade.
- **Cuidados**: distingue confiabilidade declarada de verificada (backup sem
  restore testado não é recuperação comprovada); não executa failover ou
  simulações sem autorização.
- **Saída**: achados `REL-xxx` e postura de recuperação (RTO/RPO declarados
  versus atingíveis).

### `sdd-observability-operations.agent.md` — Observability and Operations Assessment

Avalia logs, métricas, tracing, alertas, dashboards, health checks e runbooks.

- **Quando usar**: sob demanda, para prontidão operacional e resposta a
  incidentes.
- **Método**: modos de falha mapeados contra sinais de detecção/diagnóstico;
  revisão por dimensão (logs, métricas, tracing, alertas, health checks,
  runbooks).
- **Cuidados**: distingue instrumentação existente de efetiva; nunca reproduz
  dados sensíveis encontrados em logs.
- **Saída**: achados `OBS-xxx` e mapa de modos de falha detectáveis.

### `sdd-performance-scalability.agent.md` — Performance and Scalability Assessment

Analisa gargalos, banco de dados, concorrência, latência, throughput,
capacidade e escalabilidade.

- **Quando usar**: sob demanda, para caminhos críticos, consultas lentas ou
  planejamento de capacidade.
- **Método**: objetivos e caminho crítico, revisão estática de gargalos,
  banco (índices, planos, contenção), concorrência e escalabilidade.
- **Cuidados**: nunca reporta número de performance sem medição com ambiente
  e método registrados; não executa testes de carga sem autorização.
- **Saída**: achados `PERF-xxx` e bloco de medições disponíveis.

### `sdd-data-governance.agent.md` — Data Governance Assessment

Avalia ownership, classificação, qualidade, linhagem, retenção e ciclo de
vida dos dados.

- **Quando usar**: sob demanda, para confiança, conformidade e operação de
  dados.
- **Método**: inventário de classes (sem conteúdo), ownership, classificação,
  qualidade, linhagem e retenção/ciclo de vida.
- **Cuidados**: nunca reproduz dados reais; é apoio de engenharia/governança —
  questões jurídicas e pessoais são escaladas (ver `sdd-lgpd`).
- **Saída**: achados `DATA-xxx` e inventário de stores/classes.

### `sdd-license-compliance.agent.md` — License and Provenance Compliance Assessment

Analisa licenças open source, atribuições, notices, compatibilidade com
políticas e procedência dos componentes.

- **Quando usar**: sob demanda, ao adicionar dependências ou antes de
  distribuição/release.
- **Método**: inventário de componentes (diretos/transitivos/vendorizados),
  identificação de licenças por evidência, compatibilidade com políticas,
  obrigações de atribuição e procedência (pinning, integridade, typosquatting).
- **Cuidados**: nunca infere licença sem evidência; **não é aconselhamento
  jurídico** — riscos jurídicos são escalados para revisão humana.
- **Saída**: achados `LIC-001`+ e cobertura de inventário de licenças.

---

## Padrões comuns

- **Frontmatter**: todo agente canônico tem `name` e `description` não vazios
  (exigidos pelo verificador `../scripts/check_consistency.py`). Agentes
  standalone acrescentam a extensão `type: standalone`, `independent`,
  `invocation`, `requires_orchestrator`, `requires_lifecycle` e `read_only`.
  Alguns declaram também `model` e `argument-hint` (recomendação de modelo e
  dica de uso na ferramenta).
- **Evidência obrigatória**: nenhum agente inventa arquivos, CVEs,
  aprovações, resultados de teste ou conclusões; o que não foi verificado é
  marcado como tal.
- **Leitura obrigatória prévia**: todos os agentes seguem `AGENTS.md` e
  `sdd/docs/ai/instructions.md` antes de operar.
- **Registro de execução**: a atividade do lifecycle é auditada pelo run em
  `docs/plan/sdd-runs/<run-id>.json` (contrato em `../core/governance.md`,
  validado por `../schemas/validate_run.py`). As transições do dia a dia
  podem ser registradas por `../scripts/control.py` (`new`, `start`, `set`,
  `request`, `gate`, `artifact`, `status`), que aplica a máquina de estados em código;
  `request` + `gate` implementam o fluxo de aprovação com confirmação
  humana explícita.

## Como adicionar ou alterar um agente

1. Crie ou edite o arquivo aqui em `sdd/agents/` (kebab-case, H1 único,
   conteúdo em português).
2. Garanta `name` e `description` no frontmatter e rode
   `python3 sdd/scripts/check_consistency.py` na raiz do kit.
3. Sincronize os adaptadores: forwarder em `.github/agents/` e
   `.opencode/agents/` (mesmo padrão dos existentes).
4. Se o agente participa do lifecycle, registre-o no orquestrador e nos
   pontos de entrada aplicáveis.
