# Specification — HANNA Agendamentos de Tarefas com APIs Externas

> **Domínio:** hanna
>
> **Feature:** agendamentos-tarefas
>
> **Status:** aprovado (gate `specification` do run hanna-agendamentos-tarefas, aprovador: Tiago Ventura, 2026-12-07)
>
> **Perfil de uso:** to-be
>
> **Run SDD:** docs/plan/sdd-runs/hanna-agendamentos-tarefas.json
>
> **Fontes:** docs/domains/hanna/agendamentos-tarefas/sources/requisito-bruto.md — conversa do Product Owner (Tiago Ventura) com o assistente SDD em 2026-12-07 (citação literal do escopo, decisões humanas registradas e questões em aberto); docs/domains/hanna/mvp/specification.md — specification aprovada do MVP (base de vocabulário, requisitos e regras); docs/domains/hanna/mvp/sources/req.md — "HANNA — Escopo Bruto do Produto", versão 0.2, seções 5.9, 5.10, 5.11, 10 e 12; docs/domains/hanna/mvp/independent-review.md — revisão independente do run hanna-escopo-produto (achados F-01/F-02, condicionantes do fluxo `comando_local`).
>
> Esta specification é uma extensão do produto: não substitui nem altera a specification do MVP (docs/domains/hanna/mvp/specification.md), que permanece vigente. Os identificadores REQ/RN/AC desta feature continuam a numeração da specification do MVP (REQ-016 em diante, RN-011 em diante, AC-027 em diante), preservando unicidade global de IDs no produto.
>
> O status definitivo e a aprovação vivem no run SDD, não neste documento. Este cabeçalho é espelho legível para humanos.

## 1. Objetivo

Permitir que o usuário crie, pela interface da HANNA, agendamentos de qualquer tarefa definida por ele, com horários e/ou recorrência definidos pelo usuário, e com acesso opcional a APIs públicas externas para consulta de dados (ex.: mercado/Bitcoin), mantendo inferência e processamento 100% locais.

A HANNA deve executar os agendamentos criados pelo usuário, apresentar os resultados e notificações apenas in-app (chat e dashboard), registrar as execuções com estado rastreável e histórico, e permitir pausas e cancelamentos — sem iniciar ações autônomas além dos agendamentos explicitamente criados pelo usuário.

## 2. Contexto

O MVP (specification aprovada, run hanna-escopo-produto) exclui agendamento e automações do seu escopo, posicionando-os na Fase 5 do roadmap do req.md (seção 12). Em 2026-12-07, o Product Owner pediu dois casos de uso iniciais (verificação periódica do processo de GPU e análise de Bitcoin com dados de mercado) e decidiu antecipar a Fase 5: abrir um novo run SDD para "Agendamentos e Automações", trazendo o agendamento para o primeiro plano (Opção A, registrada na fonte).

O escopo aprovado pelo Product Owner (citação literal, fonte requisito-bruto.md):

> "Quero permitir a criacao de qualquer agendamento de tarefa com acesso a apis externas."

O escopo é amplo: qualquer agendamento de tarefa definido pelo usuário, não apenas os exemplos iniciais (GPU e Bitcoin). O Product Owner também decidiu que a análise pode consultar APIs públicas externas (ex.: CoinGecko/Binance) e que a inferência e o processamento continuam 100% locais (local-first).

Os dois casos de uso iniciais ilustram a intenção, mas não limitam o escopo: verificações periódicas podem envolver comandos locais (ex.: `nvidia-smi`) e devem permanecer no fluxo `comando_local` (atualmente default-deny, com achados F-01/F-02 pendentes na revisão do run anterior — ver docs/domains/hanna/mvp/independent-review.md, seção 7).

Invariantes do produto que esta feature deve respeitar (derivados da specification aprovada do MVP): notificações apenas in-app (RN-007/REQ-015 do MVP); proatividade limitada a sugestões e notificações, sem ações autônomas (REQ-015/RN-005 do MVP); aprovação por operação para operações protegidas (REQ-010/RN-002 do MVP); comandos locais como operações protegidas (RN-008 do MVP); nenhum envio externo por padrão (RN-009 do MVP); single-user com modelo de dados preparado para multiusuário (RN-006 do MVP).

O formato das análises/alertas, o conteúdo do check de GPU e as demais questões permanecem em aberto (seção 18). Decisões posteriores do Product Owner (2026-12-07, registradas na seção 16): o mecanismo de recorrência é expressão cron por agendamento (QO-001) e a fonte de dados externa inicial é a CoinGecko (QO-004).

## 3. Escopo

### 3.1 Incluído

- Criação, pela interface Web, de agendamentos de qualquer tarefa definida pelo usuário, com horários e/ou recorrência definidos pelo usuário.
- Acesso opcional a APIs públicas externas para consulta de dados nos agendamentos (ex.: dados de mercado), com configuração explícita do usuário e divulgação de uso externo.
- Execução dos agendamentos nos horários/recorrências definidos, com estado rastreável e histórico das execuções.
- Apresentação dos resultados e notificações das execuções apenas in-app (chat e dashboard).
- Pausas e cancelamentos de agendamentos.
- Registro das execuções como atividades relevantes (registro de atividades do MVP).
- Governança dos comandos locais (fluxo `comando_local`) e dos serviços externos (autonomia condicionada) nas execuções de agendamentos, conforme as regras do MVP.

### 3.2 Não incluído

- Substituição ou alteração da specification do MVP (permanece vigente).
- Canais externos de notificação (Telegram, WhatsApp, e-mail etc.) — permanece excluído, salvo decisão explícita futura do Product Owner.
- Criação de agendamentos por iniciativa própria da HANNA (a proatividade permanece limitada a sugestões e notificações).
- Execução irrestrita de comandos locais (permanece no fluxo `comando_local` default-deny, condicionada à resolução dos achados F-01/F-02).
- Inferência ou processamento de dados em serviços externos (permanecem 100% locais).
- Motor de automações completo (fluxos de trabalho, monitoramento de condições além do agendamento — req.md seção 5.9 permanece referência para fases futuras).
- Multiusuário como fluxo de produto (permanece single-user, com modelo de dados preparado para multiusuário).
- O formato específico das análises/alertas de Bitcoin e o conteúdo do check de GPU (questões em aberto QO-002 e QO-003).

## 4. Atores

| Ator | Descrição |
|------|-----------|
| Usuário | Pessoa única que usa a HANNA; cria e gerencia os agendamentos, aprova operações quando aplicável e controla as informações enviadas a serviços externos. |
| HANNA | Assistente pessoal de IA; executa os agendamentos criados pelo usuário, apresenta resultados in-app, registra as execuções e solicita aprovação quando aplicável. Não cria agendamentos por iniciativa própria. |
| APIs públicas externas | Serviços externos de consulta de dados (ex.: dados de mercado), consultados somente nos agendamentos configurados explicitamente pelo usuário, com divulgação de uso externo. |

## 5. Pré-condições

- A HANNA deve estar disponível pela interface Web (REQ-001 do MVP).
- O usuário deve estar autenticado e com sessão controlada (RNF-001 do MVP).
- O MVP deve estar operacional (chat, tarefas, registro de atividades, aprovações e permissões básicas).
- Para agendamentos com acesso a serviços externos: configuração explícita do usuário (criação do agendamento com acesso externo configurado) e divulgação de uso externo (RN-009 e RNF-004 do MVP).
- Para agendamentos que disparem comandos locais: o fluxo `comando_local` deve estar disponível (atualmente default-deny; ver seção 17 e QO-003).

## 6. Requisitos Funcionais

- **REQ-016** — A HANNA deve permitir que o usuário crie, pela interface Web, agendamentos de qualquer tarefa definida por ele, sem limitação aos casos de uso iniciais (verificação periódica do processo de GPU e análise de Bitcoin).

  **Origem:** requisito-bruto.md, citação literal do Product Owner: "Quero permitir a criacao de qualquer agendamento de tarefa com acesso a apis externas."; interpretação registrada na fonte ("criar, pela interface, agendamentos de quaisquer tarefas"); escopo amplo confirmado pelo Product Owner (não apenas GPU/Bitcoin).
  **Classificação:** EXPLICIT. O canal específico de criação e gerenciamento (chat ou painel dedicado, cf. req.md seção 6.8 "Automations") não foi definido na fonte; a escolha pertence a Analysis e ao Implementation Plan.

- **REQ-017** — Os agendamentos devem ser executados nos horários e/ou na recorrência definidos pelo usuário.

  **Origem:** requisito-bruto.md (casos de uso iniciais: "Verificar o processo de placa de vídeo (GPU) periodicamente"; interpretação "recorrência e/ou horários definidos pelo usuário").
  **Classificação:** EXPLICIT quanto aos horários/recorrência definidos pelo usuário; o mecanismo (expressão cron ou intervalos/horários simples) é questão em aberto (QO-001).

- **REQ-018** — Cada agendamento pode incluir acesso a APIs públicas externas para consulta de dados (ex.: dados de mercado), com configuração explícita do usuário e divulgação obrigatória de uso externo.

  **Origem:** requisito-bruto.md, citação literal ("com acesso a apis externas"); decisão do Product Owner: "a análise de Bitcoin pode consultar APIs públicas externas (ex.: CoinGecko/Binance)".
  **Classificação:** EXPLICIT. As fontes específicas por agendamento e quem as define são questão em aberto (QO-004); CoinGecko/Binance são exemplos citados na fonte, não requisitos.

- **REQ-019** — O usuário deve poder pausar e cancelar agendamentos.

  **Origem:** req.md seção 5.9 (Automation Engine: "Permitir pausas e cancelamentos"), aplicado aos agendamentos pelo contexto desta feature.
  **Classificação:** DERIVED. Operações de gerenciamento além de pausar/cancelar (editar, excluir, duplicar, retomar) não foram definidas na fonte e estão registradas como questão em aberto (QO-007).

- **REQ-020** — As execuções de agendamentos devem ter estado rastreável, histórico e possibilidade de cancelamento quando aplicável, e devem ser registradas como atividades relevantes.

  **Origem:** req.md seção 10 ("Toda execução deverá possuir estado rastreável, histórico e possibilidade de cancelamento quando aplicável"); REQ-014 do MVP (registro de atividades).
  **Classificação:** EXPLICIT (req.md seção 10), aplicado às execuções de agendamentos.

- **REQ-021** — Os resultados e as notificações das execuções de agendamentos devem ser apresentados ao usuário apenas nos canais in-app (chat e dashboard), sem canais externos.

  **Origem:** RN-007 e REQ-002 do MVP (notificações in-app exclusivas); interpretação registrada na fonte ("Notificações/resultados seguem a postura do MVP: in-app (chat e dashboard), sem canais externos, salvo decisão explícita posterior").
  **Classificação:** DERIVED. A mudança para canais externos exige decisão explícita futura do Product Owner.

## 7. Requisitos Não Funcionais

Nenhum requisito não funcional novo foi identificado na fonte para esta feature. Os requisitos não funcionais do MVP permanecem vigentes e aplicam-se aos agendamentos: RNF-001 (autenticação e controle de sessões), RNF-002 (proteção de credenciais e isolamento da execução de comandos), RNF-003 (criptografia em trânsito e backups protegidos), RNF-004 (controle e divulgação de informações enviadas a serviços externos) e RNF-005 (observabilidade e auditoria).

## 8. Regras de Negócio

- **RN-011** — O acesso a APIs públicas externas em agendamentos é permitido apenas para consulta de dados, apenas em agendamentos configurados explicitamente pelo usuário e com divulgação obrigatória de uso externo (RNF-004 do MVP). A inferência e o processamento dos dados devem permanecer 100% locais (local-first).

  **Origem:** decisão do Product Owner em 2026-12-07 (registrada na fonte): "a análise de Bitcoin pode consultar APIs públicas externas (ex.: CoinGecko/Binance); inferência e processamento continuam 100% locais".
  **Classificação:** EXPLICIT. Consistente com RN-009 do MVP (nenhum envio externo por padrão; qualquer uso de serviço externo exige configuração explícita do usuário e divulgação obrigatória): o agendamento com acesso externo configurado é a configuração explícita prevista por RN-009.

- **RN-012** — Os agendamentos são criados explicitamente pelo usuário; a HANNA não deve criar agendamentos por iniciativa própria. A proatividade permanece limitada a sugestões e notificações (REQ-015 e RN-005 do MVP).

  **Origem:** invariante do produto (REQ-015/RN-005 do MVP) aplicada aos agendamentos; escopo "agendamento explicitamente criado pelo usuário" (instrução da atividade).
  **Classificação:** DERIVED.

- **RN-013** — Nas execuções de agendamentos: (a) a interação com serviços externos segue autonomia condicionada (RN-001 do MVP: registrada no registro de atividades, auditável, sem camada extra de aprovação) e exige configuração explícita e divulgação (RN-009 e RNF-004 do MVP); (b) o disparo de comandos no sistema local segue operação protegida (RN-008 do MVP: aprovação por operação, fluxo `comando_local` default-deny).

  **Origem:** req.md seção 5.10 (autonomia condicionada inclui "Interagir com serviços externos"; comandos como operações protegidas); RN-001, RN-008 e RN-009 do MVP; restrição de produto ("agendamentos que disparem comandos ou chamadas externas devem respeitar aprovação quando aplicável").
  **Classificação:** DERIVED.

- **RN-014** — Os agendamentos devem observar a postura single-user e o modelo de dados preparado para multiusuário (RN-006 do MVP): as entidades de agendamento e de execução devem nascer com entidade de usuário.

  **Origem:** RN-006 do MVP; restrição de produto ("Single-user (schema pronto para multiusuário)").
  **Classificação:** DERIVED.

## 9. Fluxos

### 9.1 Fluxo principal

1. O usuário cria um agendamento pela interface Web, definindo a tarefa, os horários/recorrência e, opcionalmente, o acesso a APIs externas (REQ-016, REQ-017, REQ-018).
2. A HANNA registra o agendamento como ativo, com o usuário como proprietário (REQ-020, RN-014).
3. No horário/recorrência definido, a HANNA executa o agendamento (REQ-017).
4. A HANNA verifica as permissões e a classificação de autonomia aplicáveis à execução (RN-013; REQ-009 do MVP).
5. Se a execução envolver serviço externo: consulta os dados com divulgação obrigatória de uso externo (REQ-018, RN-011; RNF-004 do MVP); a inferência e o processamento permanecem locais (RN-011).
6. Se a execução envolver comando local: segue o fluxo `comando_local` (default-deny) e, quando aplicável, solicita aprovação por operação (RN-013; RN-008 e REQ-010 do MVP).
7. A HANNA apresenta o resultado ao usuário in-app (chat e dashboard) (REQ-021).
8. A HANNA registra a execução como atividade relevante, com estado rastreável e histórico (REQ-020; REQ-014 do MVP).

### 9.2 Fluxos alternativos

- **Pausa/cancelamento:** o usuário pausa ou cancela um agendamento, que deixa de ser executado (REQ-019).
- **Sugestões e notificações:** a HANNA pode sugerir ou notificar sobre agendamentos e seus resultados, sem criar agendamentos nem iniciar ações autônomas por iniciativa própria (REQ-021, RN-012; REQ-015 do MVP).
- **Execução com falha registrada:** quando uma execução falha, a HANNA registra a falha e notifica in-app (req.md seção 5.11, "Falhas em automações"; REQ-021). O tratamento de repetições/desativação é questão em aberto (QO-006).

### 9.3 Fluxos de erro

- **Aprovação expirada (comandos locais):** se a aprovação por operação de um comando expirar sem autorização, a HANNA não executa o comando e registra a pendência expirada como falha no histórico (RN-003 e RN-004 do MVP).
- **Comando irrestrito bloqueado:** execuções de agendamentos não devem contornar os limites de permissão e aprovação do MVP; ações fora dos limites devem ser impedidas (REQ-009 e RN-008 do MVP).

## 10. Dados

Modelo conceitual do produto, sem schema físico, tabelas, índices ou escolha de tecnologia.

### Agendamento

- Identificação e descrição da tarefa/atividade a executar.
- Horários e/ou recorrência definidos pelo usuário via expressão cron (QO-001 respondida pelo Product Owner em 2026-12-07).
- Configuração opcional de acesso a APIs externas; fonte inicial de dados de mercado: CoinGecko (QO-004 respondida pelo Product Owner em 2026-12-07).
- Estado (seção 11).
- Usuário proprietário (RN-014; RN-006 do MVP).
- Data de criação e de última alteração.

### Execução de agendamento

- Estado, resultado e histórico de cada execução (REQ-020).
- Estado rastreável, histórico e possibilidade de cancelamento quando aplicável.
- Relação com o agendamento e com o registro de atividades (REQ-014 do MVP).

### Configuração de acesso externo

- Fonte(s) de dados do agendamento (conforme QO-004).
- Divulgação de uso externo (RNF-004 do MVP) e controle das informações enviadas (RNF-004 do MVP).

## 11. Estados

Os estados de um agendamento decorrem das ações explícitas de pausar e cancelar (req.md seção 5.9; REQ-019): ativo (após a criação), pausado e cancelado. A nomenclatura e eventuais estados adicionais pertencem a Analysis e ao Implementation Plan; nenhum outro estado é definido nesta specification.

Transições principais:

- Ativo para Pausado, ao pausar (REQ-019).
- Ativo ou Pausado para Cancelado, ao cancelar (REQ-019).
- A retomada de um agendamento pausado não é ação explícita na fonte e está coberta por QO-007.

## 12. Permissões

| Ação ou classe | Comportamento | Origem |
|----------------|---------------|--------|
| Usuário (single-user) | Cria e gerencia os agendamentos; aprova operações quando aplicável. | RN-006 e RN-014 do MVP; RN-014 desta feature |
| Criação de agendamento | Explícita pelo usuário; a HANNA não cria agendamentos por iniciativa própria. | RN-012; REQ-015 do MVP |
| Serviços externos na execução | Configuração explícita do usuário + divulgação de uso externo; autonomia condicionada (registro, auditabilidade, sem aprovação extra). | RN-011 e RN-013; RN-001, RN-009 e RNF-004 do MVP |
| Comandos locais na execução | Operação protegida: aprovação por operação; fluxo `comando_local` default-deny. | RN-013; RN-008 e REQ-010 do MVP |
| Notificações e resultados | Apenas in-app (chat e dashboard). | REQ-021; RN-007 do MVP |

Papéis, matriz de recursos e controles detalhados não definidos na fonte não são inventados nesta specification.

## 13. Integrações

### APIs públicas externas

Os agendamentos podem consultar APIs públicas externas para dados (ex.: dados de mercado), somente com configuração explícita do usuário e divulgação obrigatória de uso externo (REQ-018, RN-011; RNF-004 do MVP). As fontes específicas (ex.: CoinGecko, Binance) são exemplos citados na fonte e não requisitos; a definição das fontes por agendamento é questão em aberto (QO-004). A inferência e o processamento permanecem 100% locais (RN-011). A exclusão do MVP de integrações complexas com múltiplos serviços externos permanece, exceto por este caminho explicitamente configurado.

### Comandos locais (`comando_local`)

Execuções de agendamentos que disparem comandos locais (ex.: `nvidia-smi` no caso de uso de verificação de GPU) permanecem no fluxo `comando_local` do MVP (atualmente default-deny) e seguem a aprovação por operação quando aplicável (RN-013; RN-008 do MVP). O fluxo possui achados pendentes da revisão independente do run anterior (F-01: aprovação não vinculada ao comando executado; F-02: caminho pós-aprovação inalcançável para ferramenta protegida), que condicionam o seed/habilitação de `comando_local` (docs/domains/hanna/mvp/independent-review.md, seção 7).

## 14. Critérios de Aceite

- **AC-027** — Dado que o usuário está autenticado na interface Web, quando cria um agendamento de qualquer tarefa, então o agendamento deve ser criado e ficar disponível para execução nos horários/recorrências definidos (REQ-016, REQ-017).
- **AC-028** — Dado que um agendamento possui acesso a APIs públicas externas configurado, quando a execução ocorrer, então a consulta de dados deve ocorrer pelo acesso externo configurado, com divulgação de uso externo, e a inferência e o processamento devem permanecer locais (REQ-018, RN-011; RNF-004 do MVP).
- **AC-029** — Dado que um agendamento não possui configuração explícita de acesso externo, quando a execução ocorrer, então nenhuma consulta de dados fora do ambiente local deve ocorrer por padrão (REQ-018, RN-011; RN-009 do MVP).
- **AC-030** — Dado que um agendamento dispara um comando local, quando a execução ocorrer, então deve respeitar o fluxo `comando_local` (default-deny) e solicitar aprovação por operação quando aplicável, com estado rastreável registrado (REQ-017, REQ-020, RN-013; RN-008 e REQ-010 do MVP).
- **AC-031** — Dado que existe um agendamento ativo, quando o usuário o pausa ou o cancela, então o agendamento deve deixar de ser executado (REQ-019).
- **AC-032** — Dado que uma execução de agendamento ocorreu, quando o histórico for consultado, então deve existir registro com estado rastreável e histórico (REQ-020; REQ-014 do MVP).
- **AC-033** — Dado que uma execução de agendamento gera resultados ou notificações, quando forem apresentados, então devem estar disponíveis apenas nos canais in-app (chat e dashboard), sem canais externos (REQ-021; RN-007 do MVP).
- **AC-034** — Dado que a HANNA identifica uma oportunidade relacionada a agendamentos, quando agir de forma proativa, então deve apenas sugerir ou notificar, sem criar agendamentos por iniciativa própria (REQ-016, RN-012; REQ-015 do MVP).

## 15. Impactos

### Funcionalidades

- Esta feature estende o MVP: reutiliza tarefas (REQ-011 e REQ-012 do MVP), registro de atividades (REQ-014 do MVP), aprovações por operação (REQ-010 e RN-002 a RN-004 do MVP), permissões básicas (REQ-009 do MVP), notificações in-app (RN-007 do MVP) e o fluxo `comando_local` (RN-008 do MVP).
- Antecipa a Fase 5 do roadmap do req.md (agendamento/automações) por meio de um novo run SDD (Opção A, decisão do Product Owner em 2026-12-07); não substitui a specification do MVP.
- As seções 5.9 (Automation Engine) e 6.8 (Automations) do req.md permanecem referência para fases futuras; apenas o subconjunto de agendamento descrito nesta specification está no escopo.

### Dados e privacidade

- O acesso a APIs externas implica consulta de dados fora do ambiente local; aplicam-se controle e divulgação (RNF-004 e RN-009 do MVP). A inferência e o processamento permanecem 100% locais (RN-011).
- As entidades de agendamento e execução devem nascer com entidade de usuário, preparadas para multiusuário (RN-014; RN-006 do MVP).

### Segurança e operação

- Execuções de agendamentos que disparem comandos locais dependem da resolução dos achados F-01/F-02 antes do seed/habilitação de `comando_local` (condição 1 da revisão independente do run anterior).
- As aprovações por operação e o fluxo default-deny permanecem como controles (RN-002 a RN-004 e RN-008 do MVP).

## 16. Alternativas de Produto e Decisões

| Tema | Alternativa considerada | Decisão registrada nesta specification | Justificativa e fonte |
|------|-------------------------|----------------------------------------|-----------------------|
| Run e fase | Estender o run do MVP ou abrir novo run SDD antecipando a Fase 5 | Novo run SDD (hanna-agendamentos-tarefas), antecipando a Fase 5 ao primeiro plano (Opção A). | Decisão do Product Owner em 2026-12-07 (registrada na fonte). |
| Escopo dos agendamentos | Limitado aos casos de uso iniciais (GPU/Bitcoin) ou qualquer tarefa | Qualquer agendamento de tarefa definido pelo usuário. | Citação literal do Product Owner; escopo amplo confirmado. |
| APIs externas | Proibidas ou permitidas para dados | Permitidas para consulta de dados (ex.: mercado/Bitcoin); inferência e processamento permanecem 100% locais. | Decisão do Product Owner em 2026-12-07 (registrada na fonte). |
| Canais de notificação | In-app ou canais externos | Apenas in-app (chat e dashboard), mantendo a postura do MVP, salvo decisão explícita futura. | Interpretação registrada na fonte; RN-007/REQ-015 do MVP. |
| Mecanismo de recorrência | Expressão cron por agendamento ou intervalos/horários simples | Expressão cron por agendamento (QO-001 respondida). | Decisão do Product Owner (Tiago Ventura) em 2026-12-07, na conversa de aprovação da análise. |
| Formato de análise/alertas de Bitcoin | Regras configuráveis + resumo in-app; só resumo periódico; só alertas de threshold | Em aberto (QO-002). | Fonte (questões em aberto). |
| Conteúdo do check de GPU | Presença do processo, VRAM, `nvidia-smi`, `docker stats` etc. | Em aberto (QO-003); depende do fluxo `comando_local` (achados F-01/F-02). | Fonte (questões em aberto). |
| Fontes de dados externos de mercado | CoinGecko, Binance, outras; quem define por agendamento | CoinGecko como fonte inicial; a configuração por agendamento aponta a fonte (QO-004 respondida). | Decisão do Product Owner (Tiago Ventura) em 2026-12-07, na conversa de aprovação da análise. |
| Operações de gerenciamento (QO-007) | Editar, excluir, duplicar e retomar além de pausar/cancelar | **Edição aprovada** como parte desta entrega; excluir, duplicar e retomar permanecem em aberto. | Decisão do Product Owner (Tiago Ventura) em 2026-12-07, no gate `planValidation`. |
| Interpretação de "qualquer tarefa" (REQ-016) | Enum aberto de tipos de tarefa vs. taxonomia fechada | Qualquer tarefa = instruções livres executadas por análise local (inferência local); novos `task_kind` exigem migration + decisão. | Confirmação do Product Owner (Tiago Ventura) em 2026-12-07, no gate `planValidation` (achado V-02). |
| Limitação AC-030 | Exercitar o caminho completo de aprovação de `comando_local` via agendamento vs. entregar testado em default-deny | AC-030 entregue e testado **apenas no estado default-deny** até a resolução de F-01/F-02 (limitação aceita explicitamente). | Aceite do Product Owner (Tiago Ventura) em 2026-12-07, no gate `planValidation` (achado V-05). |

Alternativas técnicas (agendador, fila, persistência, isolamento de execução etc.) pertencem a Analysis e ao Implementation Plan e não são decididas aqui.

## 17. Riscos, Limites e Mitigações Funcionais

- **Dependência do fluxo `comando_local` não resolvido.** Execuções de agendamentos que disparem comandos locais dependem do seed/habilitação de `comando_local`, condicionada pela resolução dos achados F-01/F-02 (aprovação não vinculada ao comando; caminho pós-aprovação inalcançável). Impacto: o caso de uso de verificação de GPU (e qualquer agendamento com comandos) fica bloqueado até a resolução. Mitigação: manter o default-deny (nenhuma execução enquanto dormente); resolver F-01/F-02 antes da habilitação (condição 1 da revisão independente).
- **Comportamento de falha na execução não definido.** A fonte não define se o agendamento deve repetir, desativar ou apenas notificar em caso de falha. Impacto: comportamento imprevisível diante de falhas de APIs externas ou de comandos. Mitigação: registrar a falha e notificar in-app (req.md seção 5.11; REQ-021); o tratamento permanece em aberto (QO-006).
- **Notificações limitadas ao ambiente local.** Notificações exclusivamente in-app (REQ-021) podem não alcançar o usuário fora da interface. Impacto: resultados/alertas não vistos quando o usuário está ausente. Mitigação: notificações disponíveis no chat e no dashboard; expansão de canais pertence a decisão explícita futura do Product Owner.
- **Risco residual de exposição externa.** Acesso a APIs externas apenas em agendamentos configurados explicitamente, com divulgação obrigatória (RN-011; RNF-004 do MVP). Impacto: dados consultados saem do ambiente local. Mitigação: configuração explícita, divulgação obrigatória e controle das informações enviadas (RNF-004 do MVP).
- **Questões em aberto que afetam a análise.** O mecanismo de recorrência (QO-001), o formato das análises (QO-002), o conteúdo do check de GPU (QO-003) e as fontes externas (QO-004) estão pendentes. Impacto: o escopo pode ser expandido ou contruído conforme as decisões. Mitigação: questões registradas com responsável (Product Owner) e recomendação do agente; o escopo amplo de REQ-016 independe dessas decisões.

## 18. Questões em Aberto

| Questão | Responsável | Status |
|---------|-------------|--------|
| QO-001 — Mecanismo de recorrência: expressão cron por agendamento ou intervalos/horários simples? | Product Owner | respondida — expressão cron por agendamento (decisão do Product Owner em 2026-12-07). |
| QO-002 — Formato das análises/alertas de Bitcoin: regras configuráveis + resumo in-app, só resumo periódico, ou só alertas de threshold? | Product Owner | aberta |
| QO-003 — Conteúdo do check de GPU: o que exatamente verificar (presença do processo, VRAM, `nvidia-smi`, `docker stats`)? Depende do fluxo `comando_local` (hoje default-deny, com achados F-01/F-02 pendentes na revisão do run anterior). | Product Owner | aberta |
| QO-004 — Fonte de dados externa de mercado: qual API pública (CoinGecko, Binance, outras)? Quem define as fontes por agendamento? | Product Owner | respondida — CoinGecko como fonte inicial; a configuração por agendamento define a fonte (decisão do Product Owner em 2026-12-07). |
| QO-005 — Cada execução de agendamento gera registro de tarefa (entidade "Tarefa" do MVP) ou apenas atividade/execução registrada? O agente recomenda: registrar a execução como atividade (REQ-020; REQ-014 do MVP) e criar tarefa somente quando o agendamento assim definir. (Questão adicional identificada pelo agente.) | Product Owner | aberta |
| QO-006 — Comportamento do agendamento em caso de falha de execução: repetir, desativar ou apenas notificar? O agente recomenda: notificar in-app (REQ-021) e registrar a falha; repetição/desativação a decidir. (Questão adicional identificada pelo agente.) | Product Owner | aberta |
| QO-007 — Operações de gerenciamento além de pausar/cancelar (editar, excluir, duplicar, retomar de pausa)? (Questão adicional identificada pelo agente.) | Product Owner | parcialmente respondida — **edição aprovada** como parte desta entrega (decisão do Product Owner em 2026-12-07, no gate `planValidation`); excluir, duplicar e retomar permanecem em aberto. |

QO-001 a QO-004 provêm da fonte (requisito-bruto.md, seção "Questões em aberto"); QO-005 a QO-007 foram identificadas pelo agente durante a redação e ficam registradas para decisão do responsável. Nenhuma delas foi respondida pelo agente.

## 19. Rastreabilidade

| Critério | Requisito | Teste | Status |
|----------|-----------|-------|--------|
| AC-027 | REQ-016, REQ-017 | `pendente` | `pendente` |
| AC-028 | REQ-018, RN-011 | `pendente` | `pendente` |
| AC-029 | REQ-018, RN-011 | `pendente` | `pendente` |
| AC-030 | REQ-017, REQ-020, RN-013 | `pendente` | `pendente` |
| AC-031 | REQ-019 | `pendente` | `pendente` |
| AC-032 | REQ-020 | `pendente` | `pendente` |
| AC-033 | REQ-021 | `pendente` | `pendente` |
| AC-034 | REQ-016, RN-012 | `pendente` | `pendente` |

| Item | Origem |
|------|--------|
| REQ-016 a REQ-021 | requisito-bruto.md (citação literal e interpretação registrada); req.md seções 5.9, 6.8, 10 e 12; RN-007/REQ-002 e REQ-014 do MVP. |
| RN-011 a RN-014 | decisão do Product Owner em 2026-12-07 (fonte); req.md seção 5.10; RN-001, RN-006, RN-008 e RN-009 do MVP. |
| AC-027 a AC-034 | Critérios derivados dos requisitos e regras acima, sem introduzir comportamento novo. |
| QO-001 a QO-004 | requisito-bruto.md, seção "Questões em aberto" (não respondidas pelo Product Owner). |
| QO-005 a QO-007 | Questões adicionais identificadas pelo agente na redação; responsabilidade do Product Owner. |

Referências cruzadas ao MVP: REQ-001 (interface Web), REQ-002 (chat), REQ-009 (permissões básicas), REQ-010 (aprovação por operação), REQ-011 e REQ-012 (tarefas), REQ-014 (registro de atividades) e REQ-015 (proatividade limitada) são requisitos vigentes de docs/domains/hanna/mvp/specification.md, referenciados por RN-012, RN-013 e pelos fluxos desta feature; não são requisitos definidos nesta specification.

## 20. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-07 | Criação do rascunho da specification a partir de requisito-bruto.md (decisões do Product Owner em 2026-12-07), da specification aprovada do MVP e do req.md versão 0.2. | PRD Writer (agente SDD) |
| 2026-12-07 | Aprovação do gate `specification` pelo Product Owner (Tiago Ventura), com aprovação explícita na conversa; questões em aberto QO-001 a QO-007 permanecem abertas para decisão posterior. | Tiago Ventura |
| 2026-12-07 | Decisões do Product Owner na aprovação da análise: QO-001 = expressão cron por agendamento; QO-004 = CoinGecko como fonte externa inicial. QO-002, QO-003, QO-005 a QO-007 permanecem abertas. | Tiago Ventura |
| 2026-12-07 | Decisões do Product Owner no gate `planValidation`: edição de agendamento aprovada como parte desta entrega (QO-007 parcialmente respondida); interpretação de "qualquer tarefa" confirmada (V-02); limitação de AC-030 em default-deny aceita (V-05). | Tiago Ventura |
