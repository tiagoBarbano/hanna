# Specification — HANNA MVP

> **Domínio:** hanna
>
> **Feature:** mvp
>
> **Status:** aprovada
>
> **Perfil de uso:** to-be
>
> **Run SDD:** docs/plan/sdd-runs/hanna-escopo-produto.json
>
> **Fontes:** docs/domains/hanna/mvp/sources/req.md, "HANNA — Escopo Bruto do Produto", versão 0.2; decisões funcionais confirmadas pelo Product Owner em 2026-12-06, nesta conversa (decisões 1 a 5); decisões de escopo, prazos e questões em aberto confirmadas pelo Product Owner (Tiago Ventura) em 2026-12-06, nesta conversa.
>
> O status definitivo e a aprovação vivem no run SDD, não neste documento. Este cabeçalho é espelho legível para humanos.

## 1. Objetivo

Definir o comportamento do MVP da HANNA: uma assistente pessoal de IA, de uso pessoal, com interface Web, chat funcional, inferência local, histórico de conversas, memória persistente inicial, cadastro e execução de agentes, permissões básicas, gerenciamento de tarefas, dashboard inicial e registro de atividades.

O MVP deve permitir que o usuário interaja com a HANNA, acompanhe suas atividades e mantenha controle sobre suas informações, sem que a HANNA inicie ações autônomas por conta própria.

## 2. Contexto

A HANNA é descrita na fonte como uma assistente pessoal de inteligência artificial voltada à organização, informação e execução de atividades pessoais, profissionais e técnicas. O produto combina conversação natural com acompanhamento visual e deve funcionar, no MVP, como uma central local de interação e controle.

O público inicial é de uso pessoal, com foco nos contextos pessoal, profissional e técnico descritos na fonte. A interface Web é o canal inicial de interação. A inferência local e o funcionamento local-first são restrições de contexto da fonte; a escolha de modelo, biblioteca, banco, orquestração, fila, agendador, armazenamento e isolamento pertence a Analysis e ao Implementation Plan.

A fonte também descreve agentes especializados inicialmente previstos, como Personal, Productivity, News, Research, Developer, Security e Homelab. Essa lista é contexto de produto; esta specification não exige que todos esses agentes sejam cadastrados no MVP, mas exige a capacidade de cadastrar e executar agentes especializados.

As decisões humanas de 2026-12-06 esclarecem o perfil single-user, o alcance inicial da memória, a postura de proatividade apenas com sugestões e notificações, a obrigatoriedade de aprovação por operação para operações protegidas e o controle total do usuário sobre a memória desde o MVP.

## 3. Escopo

### 3.1 Incluído

- Interface Web como canal inicial de interação, acompanhamento e controle.
- Chat funcional com conversação contínua, histórico, contexto persistente, execução de comandos, exibição de atividades de agentes, aprovação de operações e apresentação de resultados.
- Integração com capacidade de inferência local.
- Histórico de conversas.
- Memória persistente inicial, cobrindo fatos, preferências e episódios, com busca semântica por embeddings.
- Controle do usuário sobre a memória: visualizar, buscar, editar e excluir.
- Cadastro e execução de agentes especializados, incluindo acompanhamento de execuções, resultados e erros.
- Sistema básico de permissões, com exigência de aprovação explícita para operações protegidas.
- Aprovação por operação para operações protegidas, com expiração; pendência expirada vira falha registrada no histórico.
- Gerenciamento de tarefas, incluindo criação, prioridades, prazos, categorias, relação com projetos, status, histórico, criação por conversação e atualização por agentes autorizados.
- Dashboard inicial como visão geral da assistente, com saudação contextual, atividades em andamento, tarefas prioritárias, notificações e agentes ativos.
- Registro de atividades, com estado rastreável, histórico e possibilidade de cancelamento quando aplicável.
- Sugestões e notificações proativas, sem execução autônoma de ações por iniciativa própria da HANNA.
- Registro de atividades e auditoria de operações, autenticação, controle de sessões, proteção de credenciais, criptografia em trânsito, backups protegidos, isolamento de execução de comandos e controle sobre informações enviadas a serviços externos, conforme a seção 9 da fonte.

### 3.2 Não incluído

- Aplicativo nativo.
- Telegram e WhatsApp.
- Interface por voz.
- Multiusuário como fluxo de produto no MVP.
- Fluxo de registro ou convites no MVP.
- Marketplace de agentes.
- Treinamento de modelos.
- Execução irrestrita de comandos.
- Integrações complexas com múltiplos serviços externos.
- Memória operacional e contextual avançadas; ficam para a Fase 2.
- Iniciativa autônoma da HANNA; fica para fases futuras.
- Projetos como módulo completo, Mural, Knowledge Base, News & Monitoring, Automation Engine, ferramentas externas complexas, MCP, agendamento e automações, conforme o roadmap da seção 12 da fonte, salvo quando explicitamente incluído na seção 11.

## 4. Atores

| Ator | Descrição |
|------|-----------|
| Usuário | Pessoa única que usa a HANNA no MVP, interage pelo chat, acompanha atividades, gerencia tarefas e controla a memória. |
| HANNA | Assistente pessoal de IA que interpreta solicitações, coordena capacidades internas, executa agentes autorizados, registra atividades e solicita aprovação quando necessário. |
| Agentes especializados | Capacidades executáveis individualmente, cadastradas com especialidade, instruções e configurações, cujas execuções são acompanhadas e registradas. |

## 5. Pré-condições

- A HANNA deve estar disponível pela interface Web.
- O usuário deve estar autenticado e com sessão controlada, conforme RNF-001.
- Para operações protegidas, deve existir uma solicitação de aprovação válida e não expirada antes da execução.
- A capacidade de inferência local deve estar disponível para as interações que dependem de interpretação ou geração de resposta.

## 6. Requisitos Funcionais

- **REQ-001** — A HANNA deve oferecer uma interface Web como canal inicial de interação, acompanhamento e controle do produto.

  **Origem:** req.md, seções 1, 6, 11 e 14.
  **Classificação:** EXPLICIT

- **REQ-002** — A HANNA deve oferecer chat funcional com conversação contínua, comandos objetivos, solicitações de execução, apresentação de resultados e exibição de atividades dos agentes.

  **Origem:** req.md, seções 3.2, 6.2, 11 e 13.
  **Classificação:** EXPLICIT

- **REQ-003** — A HANNA deve integrar-se a uma capacidade de inferência local para interpretar solicitações e produzir respostas, sem que esta specification defina fornecedor, modelo ou mecanismo de integração.

  **Origem:** req.md, seções 2, 7, 8, 11 e 13; decisão humana 1 sobre inferência local no MVP.
  **Classificação:** EXPLICIT quanto à capacidade de inferência local; o item "Integração com Strata" da fonte é tratado como contexto técnico, não como requisito.

- **REQ-004** — A HANNA deve manter histórico de conversas e permitir a recuperação de informações anteriores para sustentar contexto persistente.

  **Origem:** req.md, seções 5.3, 6.2, 11 e 13.
  **Classificação:** EXPLICIT

- **REQ-005** — A HANNA deve manter memória persistente inicial cobrindo fatos, preferências e episódios, com busca semântica por embeddings.

  **Origem:** req.md, seções 5.3, 11 e 13; decisão humana 2 sobre o alcance inicial da memória.
  **Classificação:** EXPLICIT quanto aos tipos de memória e busca semântica; a decisão humana delimita o escopo inicial e adia memória operacional/contextual avançada para a Fase 2.

- **REQ-006** — O usuário deve ter controle total sobre a memória desde o MVP, podendo visualizar, buscar, editar e excluir informações de memória.

  **Origem:** decisão humana 5, registrada como requisito de controle pessoal e LGPD; req.md, seção 5.3.
  **Classificação:** EXPLICIT

- **REQ-007** — A HANNA deve permitir o cadastro de agentes especializados com definição de especialidade, instruções e configurações, mantendo os agentes independentes, reutilizáveis e executáveis individualmente.

  **Origem:** req.md, seções 5.2, 6.7 e 11.
  **Classificação:** EXPLICIT

- **REQ-008** — A HANNA deve permitir a execução individual de agentes sob demanda, acompanhando estado, resultados, erros e logs de execução.

  **Origem:** req.md, seções 5.2, 6.7, 10 e 13.
  **Classificação:** EXPLICIT

- **REQ-009** — A HANNA deve aplicar um sistema básico de permissões para governar ações e operações, sem permitir execução irrestrita de comandos no MVP.

  **Origem:** req.md, seções 5.10, 9 e 11.
  **Classificação:** EXPLICIT quanto à existência do sistema básico de permissões; os papéis, recursos e controles detalhados não foram definidos na fonte e não serão inventados.

- **REQ-010** — Antes de executar uma operação protegida, a HANNA deve solicitar autorização explícita ao usuário.

  **Origem:** req.md, seções 5.10, 6.2, 6.9 e 13; decisão humana 4 sobre aprovação por operação com expiração.
  **Classificação:** EXPLICIT

- **REQ-011** — A HANNA deve oferecer gerenciamento de tarefas com criação, definição de prioridades, definição de prazos, organização por categorias, relação com projetos, acompanhamento de status e registro de histórico. Prazos não podem ser definidos em datas passadas (a data atual é aceita como prazo).

  **Origem:** req.md, seções 5.5 e 11.
  **Classificação:** EXPLICIT; a permanência de tarefas no MVP decorre da seção 11, conforme conflito registrado em CONFLICT-001.

- **REQ-012** — A HANNA deve permitir a criação de tarefas por meio de conversação e a atualização de tarefas por agentes autorizados.

  **Origem:** req.md, seção 5.5.
  **Classificação:** EXPLICIT

- **REQ-013** — A HANNA deve oferecer um dashboard inicial como visão geral da assistente na interface Web, contendo saudação contextual, atividades em andamento, tarefas prioritárias, notificações e agentes ativos.

  **Origem:** req.md, seções 6.1 e 11; decisão do Product Owner em 2026-12-06 sobre a composição do dashboard inicial.
  **Classificação:** EXPLICIT quanto à existência e à seção 6.1 para os elementos candidatos; a seleção dos cinco elementos do MVP foi confirmada pelo Product Owner em 2026-12-06. Notícias, resumos recentes e resumo do dia ficam fora do dashboard inicial do MVP.

- **REQ-014** — A HANNA deve registrar atividades relevantes, incluindo execuções de agentes, com estado rastreável, histórico e possibilidade de cancelamento quando aplicável.

  **Origem:** req.md, seções 5.2, 9, 10 e 11.
  **Classificação:** EXPLICIT

- **REQ-015** — No MVP, a HANNA deve limitar sua proatividade a sugestões e notificações, sem iniciar ações autônomas por conta própria.

  **Origem:** decisão humana 3 sobre proatividade no MVP; req.md, seções 1, 3.1 e 10.
  **Classificação:** EXPLICIT; a decisão humana restringe a postura descrita na fonte para o MVP.

## 7. Requisitos Não Funcionais

- **RNF-001** — A HANNA deve exigir autenticação e manter controle de sessões.

  **Origem:** req.md, seção 9.
  **Classificação:** EXPLICIT

- **RNF-002** — A HANNA deve proteger credenciais e isolar a execução de comandos.

  **Origem:** req.md, seção 9.
  **Classificação:** EXPLICIT; o mecanismo de isolamento pertence a Analysis e ao Implementation Plan.

- **RNF-003** — A HANNA deve criptografar dados em trânsito e manter backups protegidos.

  **Origem:** req.md, seção 9.
  **Classificação:** EXPLICIT

- **RNF-004** — A HANNA deve controlar quais informações podem ser enviadas a serviços externos e deve informar quando uma operação utilizar serviços externos ou compartilhar informações fora do ambiente local.

  **Origem:** req.md, seções 9 e 11; decisão do Product Owner em 2026-12-06 sobre a política de dados externos (RN-009).
  **Classificação:** EXPLICIT quanto ao controle e à informação; a política de quais dados podem ser enviados foi confirmada pelo Product Owner em 2026-12-06.

- **RNF-005** — A HANNA deve manter observabilidade e auditoria de operações, permitindo o acompanhamento das atividades registradas.

  **Origem:** req.md, seções 7.1, 9 e 10.
  **Classificação:** EXPLICIT; nenhuma métrica de observabilidade foi definida na fonte.

## 8. Regras de Negócio

- **RN-001** — A fonte classifica a autonomia inicial em autonomia livre, autonomia condicionada e autonomia protegida. No MVP, ações de autonomia condicionada devem ser registradas no registro de atividades, ser reversíveis ou auditáveis, não exigir camada extra de aprovação (reservada a operações protegidas) e podem ter suas permissões revogadas pelo usuário por agente ou ferramenta.

  **Origem:** req.md, seção 5.10; decisão do Product Owner em 2026-12-06 sobre o controle da autonomia condicionada.
  **Classificação:** EXPLICIT quanto à classificação; o controle específico foi confirmado pelo Product Owner em 2026-12-06.

- **RN-002** — Operações protegidas exigem autorização explícita do usuário antes da execução.

  **Origem:** req.md, seção 5.10; decisão humana 4.
  **Classificação:** EXPLICIT

- **RN-003** — A autorização de uma operação protegida é válida apenas para aquela operação e expira 15 minutos após a criação da solicitação.

  **Origem:** decisão humana 4; duração confirmada pelo Product Owner em 2026-12-06.
  **Classificação:** EXPLICIT.

- **RN-004** — Se uma solicitação de aprovação de operação protegida expirar sem aprovação, a pendência deve se tornar uma falha registrada no histórico.

  **Origem:** decisão humana 4.
  **Classificação:** EXPLICIT

- **RN-005** — No MVP, a HANNA não deve iniciar ações autônomas por conta própria; deve apenas sugerir e notificar.

  **Origem:** decisão humana 3.
  **Classificação:** EXPLICIT

- **RN-006** — O MVP é single-user e não deve oferecer fluxo de registro ou convites; o modelo de dados deve nascer preparado para multiusuário com entidade de usuário desde o início.

  **Origem:** decisão humana 1.
  **Classificação:** EXPLICIT

- **RN-007** — No MVP, as notificações da HANNA devem ser exclusivamente in-app, disponíveis no chat e no dashboard, sem envio por canais externos.

  **Origem:** req.md, seções 5.11 e 11; decisão do Product Owner em 2026-12-06 sobre os canais de notificação.
  **Classificação:** EXPLICIT quanto à existência de notificações; o canal in-app exclusivo foi confirmado pelo Product Owner em 2026-12-06.

- **RN-008** — No MVP, toda execução de comando no sistema local deve ser tratada como operação protegida, exigindo aprovação por operação; ferramentas devem possuir permissão individual e registro de utilização.

  **Origem:** req.md, seções 5.8, 5.10 e 11; decisão do Product Owner em 2026-12-06 sobre limites de "Sistemas locais" e agente Developer.
  **Classificação:** DERIVED da exclusão de execução irrestrita de comandos e do controle de permissões individuais por ferramenta, ambos explícitos na fonte.

- **RN-009** — No MVP, nenhum dado deve ser enviado a serviços externos por padrão; qualquer uso de serviço externo exige configuração explícita do usuário e divulgação obrigatória, conforme RNF-004.

  **Origem:** req.md, seção 9; decisão do Product Owner em 2026-12-06 sobre a política de dados externos.
  **Classificação:** DERIVED do princípio local-first e do controle sobre informações enviadas a serviços externos, ambos explícitos na fonte.

- **RN-010** — Não há meta de latência mensurável para o chat no MVP; a meta de desempenho deve ser definida no Implementation Plan quando o modelo local for fixado.

  **Origem:** decisão do Product Owner em 2026-12-06 sobre a meta de latência.
  **Classificação:** EXPLICIT (decisão de ausência de meta mensurável no MVP).

## 9. Fluxos

### 9.1 Fluxo principal

1. O usuário envia uma solicitação pela interface Web, no chat (REQ-001, REQ-002).
2. A HANNA interpreta a solicitação por meio da capacidade de inferência local (REQ-003).
3. A HANNA recupera contexto de conversas anteriores e memória persistente aplicável (REQ-004, REQ-005).
4. A HANNA verifica as permissões aplicáveis à ação solicitada (REQ-009).
5. Se a ação não for protegida, a HANNA executa a capacidade autorizada aplicável e registra a atividade (REQ-014).
6. Se a ação for protegida, a HANNA cria uma solicitação de aprovação e aguarda autorização explícita (REQ-010, RN-002, RN-003).
7. Se a ação envolver um agente, a HANNA executa o agente e acompanha estado, resultados e erros (REQ-007, REQ-008).
8. A HANNA apresenta o resultado ao usuário no chat (REQ-002).
9. A HANNA registra a atividade relevante com estado rastreável e histórico (REQ-014).

### 9.2 Fluxos alternativos

- **Recuperação de contexto anterior:** o usuário retoma uma conversa e a HANNA utiliza o histórico de conversas e a memória persistente para sustentar o contexto (REQ-004, REQ-005).
- **Criação de tarefa por conversação:** o usuário solicita a criação de uma tarefa em linguagem natural e a HANNA registra a tarefa com as informações disponíveis (REQ-012).
- **Atualização de tarefa por agente autorizado:** um agente autorizado atualiza uma tarefa e a atualização é registrada (REQ-012, REQ-014).
- **Sugestão proativa:** a HANNA identifica uma oportunidade relevante e apenas sugere uma ação ou envia uma notificação, sem executá-la por conta própria (REQ-015, RN-005).

### 9.3 Fluxos de erro

- **Aprovação expirada:** se a solicitação de aprovação de uma operação protegida expirar sem aprovação, a HANNA não executa a operação e registra a pendência expirada como falha no histórico (RN-003, RN-004).
- **Execução irrestrita bloqueada:** o MVP não deve permitir execução irrestrita de comandos; ações fora dos limites de permissão e aprovação devem ser impedidas (REQ-009, RN-002).

## 10. Dados

Esta seção descreve o modelo conceitual do produto, sem schema físico, tabelas, índices, entidades de persistência ou escolha de tecnologia.

### Usuário

- Representa a pessoa única usuária do MVP.
- O modelo de dados deve nascer preparado para multiusuário, com entidade de usuário desde o início (RN-006).
- Não há fluxo de registro ou convites no MVP.

### Conversa e mensagem

- Conversa: sequência de interação do usuário com a HANNA.
- Mensagem: entrada ou saída associada a uma conversa.
- Conversas e mensagens devem permitir histórico e recuperação de contexto (REQ-004).

### Memória

- Fatos e conhecimentos.
- Preferências e escolhas do usuário.
- Episódios, acontecimentos e interações.
- Itens de memória devem suportar busca semântica por embeddings e controle do usuário para visualizar, buscar, editar e excluir (REQ-005, REQ-006).
- Memória operacional e contextual avançada não faz parte do MVP (REQ-005, decisão humana 2).

### Agente e execução de agente

- Agente: especialidade, instruções e configurações.
- Execução de agente: estado, resultado, erro e log de execução quando aplicável (REQ-007, REQ-008, REQ-014).

### Tarefa

- Tarefa com prioridade, prazo, categoria, projetos relacionados, status e histórico.
- Tarefas podem ser criadas por conversação e atualizadas por agentes autorizados (REQ-011, REQ-012).

### Solicitação de aprovação

- Operação protegida solicitada.
- Estado da solicitação.
- Expiração de 15 minutos após a criação da solicitação (RN-003).
- Resultado de expiração como falha registrada no histórico (RN-003, RN-004).

### Registro de atividade

- Atividade relevante executada pela HANNA ou por agente.
- Estado rastreável e histórico.
- Registro de atividades e auditoria de operações (REQ-014, RNF-005).

## 11. Estados

### Solicitação de aprovação de operação protegida

| Estado | Descrição |
|--------|-----------|
| Pendente | Solicitação criada e aguardando autorização explícita. |
| Aprovada | Autorização explícita concedida antes da expiração; a autorização vale apenas para aquela operação. |
| Expirada | Prazo de aprovação atingido sem autorização; a pendência se torna falha registrada no histórico. |

Transições principais:

- Pendente para Aprovada, quando houver autorização explícita antes da expiração (RN-002, RN-003).
- Pendente para Expirada, quando a aprovação não ocorrer antes da expiração; a operação não é executada e a falha é registrada no histórico (RN-004).

### Execução de agente

A fonte exige estado rastreável, histórico e possibilidade de cancelamento quando aplicável, mas não define nomes de estados. Nenhum estado será inventado nesta specification; a nomeação e o ciclo completo pertencem a Analysis e ao Implementation Plan (REQ-008, REQ-014).

### Tarefa

A fonte exige acompanhamento de status e histórico, mas não define a lista de estados nem transições. Nenhum estado será inventado nesta specification (REQ-011).

## 12. Permissões

| Ação ou classe | Comportamento no MVP | Origem |
|----------------|----------------------|--------|
| Usuário único | O MVP é single-user e não possui registro ou convites; o modelo de dados deve estar preparado para multiusuário. | Decisão humana 1; RN-006 |
| Sistema básico de permissões | A HANNA deve aplicar permissões básicas para governar ações e operações, sem permitir execução irrestrita de comandos. | req.md, seções 5.10, 9 e 11; REQ-009 |
| Operação protegida | Exige autorização explícita por operação, com expiração; expiração vira falha registrada no histórico. | req.md, seção 5.10; decisão humana 4; RN-002, RN-003, RN-004 |
| Autonomia condicionada | Ações registradas no registro de atividades, reversíveis ou auditáveis, sem camada extra de aprovação; permissões revogáveis pelo usuário por agente ou ferramenta. | req.md, seção 5.10; decisão do Product Owner em 2026-12-06; RN-001 |
| Comando em sistema local | Operação protegida no MVP: aprovação por operação; ferramentas com permissão individual e registro de utilização. | req.md, seções 5.8 e 5.10; decisão do Product Owner em 2026-12-06; RN-008 |
| Sugestões e notificações | A HANNA pode sugerir e notificar, mas não inicia ações autônomas por conta própria. | Decisão humana 3; REQ-015; RN-005 |

Papéis, recursos, matriz de autorização e controles detalhados não foram definidos na fonte e não serão inventados.

## 13. Integrações

### Inferência local

A HANNA deve integrar-se à capacidade de inferência local necessária para interpretar solicitações e produzir respostas (REQ-003). A fonte menciona Strata, modelo local e infraestrutura local como contexto técnico; essa escolha pertence a Analysis e ao Implementation Plan.

### Serviços externos

O MVP exclui integrações complexas com múltiplos serviços externos. Nenhum dado deve ser enviado a serviços externos por padrão; o uso exige configuração explícita do usuário e divulgação obrigatória (RN-009, RNF-004).

Nenhuma outra integração externa específica é requisito do MVP nesta specification.

## 14. Critérios de Aceite

- **AC-001** — Dado que o usuário acessa o canal inicial, quando abre a interface Web, então a interface deve estar disponível para interação, acompanhamento e controle (REQ-001).
- **AC-002** — Dado que o usuário está no chat, quando envia uma solicitação de conversação ou comando, então a HANNA deve responder no chat e apresentar o resultado, exibindo atividades de agentes quando aplicável (REQ-002).
- **AC-003** — Dado que o usuário envia uma solicitação ao chat, quando a HANNA processa a solicitação, então a interpretação e a resposta devem utilizar a capacidade de inferência local disponível (REQ-003).
- **AC-004** — Dado que já existiram conversas anteriores, quando o usuário retoma o contexto, então a HANNA deve manter o histórico e recuperar informações anteriores aplicáveis (REQ-004).
- **AC-005** — Dado que a memória contenha fatos, preferências ou episódios, quando o usuário ou a HANNA consultar informações relevantes, então a memória inicial deve permitir busca semântica por embeddings (REQ-005).
- **AC-006** — Dado que a memória contenha informações pessoais, quando o usuário visualizar, buscar, editar ou excluir memória, então a operação de controle deve estar disponível desde o MVP (REQ-006).
- **AC-007** — Dado que o usuário cadastre um agente, quando informar especialidade, instruções e configurações, então o agente deve ficar disponível como agente independente, reutilizável e executável individualmente (REQ-007).
- **AC-008** — Dado que um agente cadastrado seja executado sob demanda, quando a execução ocorrer, então a HANNA deve acompanhar estado, resultados, erros e logs de execução (REQ-008).
- **AC-009** — Dado que uma ação solicitada pelo usuário esteja sujeita a permissões, quando a HANNA verificar as permissões básicas, então a ação deve ser governada pelas permissões aplicáveis e a execução irrestrita de comandos deve ser impedida (REQ-009).
- **AC-010** — Dado que o usuário solicite uma operação protegida, quando a HANNA identificar a operação como protegida, então a HANNA deve solicitar autorização explícita antes da execução (REQ-010, RN-002).
- **AC-011** — Dado que uma operação protegida tenha aprovação válida apenas para aquela operação, quando a mesma autorização tentar ser aplicada a outra operação, então a HANNA deve solicitar nova autorização (REQ-010, RN-003).
- **AC-012** — Dado que o usuário gerencie tarefas, quando criar, priorizar, prazos, categorizar, relacionar a projetos, acompanhar status ou consultar histórico, então o gerenciamento de tarefas deve estar disponível (REQ-011).
- **AC-013** — Dado que o usuário crie uma tarefa por conversação ou que um agente autorizado atualize uma tarefa, quando a ação for concluída, então a tarefa deve refletir a criação ou atualização e o evento deve ser registrado (REQ-012, REQ-014).
- **AC-014** — Dado que o usuário acesse a interface Web, quando abrir o dashboard inicial, então a HANNA deve apresentar saudação contextual, atividades em andamento, tarefas prioritárias, notificações e agentes ativos (REQ-013).
- **AC-015** — Dado que a HANNA execute uma atividade relevante ou um agente, quando a atividade ocorrer, então deve existir registro com estado rastreável, histórico e possibilidade de cancelamento quando aplicável (REQ-014, RNF-005).
- **AC-016** — Dado que a HANNA identifique uma oportunidade relevante, quando agir de forma proativa no MVP, então deve apenas sugerir ou notificar, sem iniciar ação autônoma por conta própria (REQ-015, RN-005).
- **AC-017** — Dado que o usuário acesse a HANNA, quando não houver autenticação e sessão controlada, então o acesso não deve ser liberado (RNF-001).
- **AC-018** — Dado que a HANNA manipule credenciais ou execute comandos, quando houver execução, então as credenciais devem estar protegidas e a execução de comandos deve estar isolada (RNF-002).
- **AC-019** — Dado que dados trafeguem entre componentes ou serviços, quando houver trânsito de dados, então o tráfego deve estar criptografado e os backups devem estar protegidos (RNF-003).
- **AC-020** — Dado que uma operação utilize serviço externo ou compartilhe informações fora do ambiente local, quando a operação ocorrer, então a HANNA deve informar o uso externo e aplicar o controle de informações enviadas (RNF-004).
- **AC-021** — Dado que uma operação da HANNA seja relevante para auditoria, quando o registro de atividades for consultado, então o produto deve permitir acompanhamento da operação por meio de observabilidade e auditoria (RNF-005).
- **AC-022** — Dado que uma solicitação de aprovação de operação protegida tenha sido criada, quando 15 minutos se passarem sem autorização explícita, então a solicitação deve expirar, a operação não deve ser executada e a falha deve ser registrada no histórico (REQ-010, RN-003, RN-004).
- **AC-023** — Dado que a HANNA precise notificar o usuário no MVP, quando a notificação for emitida, então ela deve estar disponível apenas em canais in-app (chat e dashboard), sem envio por canais externos (RN-007, REQ-015).
- **AC-024** — Dado que um agente autorizado execute uma ação de autonomia condicionada, quando a ação ocorrer, então a ação deve estar registrada no registro de atividades e as permissões do agente devem poder ser revogadas pelo usuário (RN-001, REQ-014).
- **AC-025** — Dado que uma operação implique execução de comando no sistema local, quando for solicitada, então a HANNA deve tratá-la como operação protegida e solicitar aprovação por operação antes da execução (RN-008, REQ-010).
- **AC-026** — Dado que o MVP esteja em operação sem configuração explícita de serviço externo, quando uma operação depender do envio de dados fora do ambiente local, então o envio não deve ocorrer por padrão (RN-009, RNF-004).

## 15. Impactos

### Funcionalidades

- Não foi localizada specification existente para o domínio `hanna` ou feature `mvp`; esta specification é a primeira baseline funcional `to-be` localizada para o MVP.
- O MVP estabelece a base de chat, memória, agentes, tarefas, permissões, dashboard e atividades.
- Projetos, Mural, Knowledge Base, News & Monitoring, automações, agendamento e integrações complexas não são impactados como requisitos do MVP.

### Dados e privacidade

- A memória inicial contém fatos, preferências e episódios e pode conter dados pessoais; por isso o controle total do usuário é requisito desde o MVP (REQ-006).
- O modelo de dados deve nascer com entidade de usuário para suportar evolução multiusuário, sem abrir registro ou convites no MVP (RN-006).

### Segurança e operação

- Autenticação, controle de sessões, proteção de credenciais, criptografia em trânsito, backups protegidos, isolamento de execução, controle de serviços externos e auditoria passam a ser restrições do produto (RNF-001 a RNF-005).
- Operações protegidas dependem de aprovação por operação com expiração (REQ-010, RN-002 a RN-004).

## 16. Alternativas de Produto e Decisões

| Tema | Alternativa considerada | Decisão registrada nesta specification | Justificativa e fonte |
|------|-------------------------|----------------------------------------|-----------------------|
| Perfil de usuário | Produto multiusuário desde o MVP ou produto single-user preparado para multiusuário. | Single-user no MVP, com entidade de usuário desde o início e sem registro ou convites. | Decisão humana 1, confirmada pelo Product Owner em 2026-12-06. |
| Memória do MVP | Memória completa com todos os tipos ou memória inicial limitada a fatos, preferências e episódios. | Memória inicial com fatos, preferências e episódios e busca semântica por embeddings; tipos operacionais/contextuais avançados ficam para a Fase 2. | Decisão humana 2; req.md, seção 5.3. |
| Proatividade | HANNA pode iniciar ações autônomas dentro de permissões ou apenas sugerir e notificar. | No MVP, apenas sugestões e notificações; iniciativa autônoma fica para fases futuras. | Decisão humana 3; req.md, seções 1, 3.1 e 10. |
| Aprovações | Autorização única, autorização sem expiração ou aprovação por operação com expiração. | Operação protegida exige aprovação por operação, com expiração; pendência expirada vira falha registrada no histórico. Duração da expiração permanece em aberto. | Decisão humana 4; req.md, seção 5.10. |
| Controle da memória | Memória somente de leitura ou memória controlável pelo usuário. | Usuário pode visualizar, buscar, editar e excluir memória desde o MVP, como requisito LGPD para dados pessoais. | Decisão humana 5; req.md, seção 5.3. |
| Escopo de tarefas, permissões e dashboard | Seguir a seção 11 "Incluído no MVP" ou o roadmap da seção 12. | Esta specification segue a seção 11 para o escopo do MVP; o conflito com a seção 12 foi registrado em CONFLICT-001 e resolvido em 2026-12-06. | Instrução da atividade; decisão do Product Owner (Tiago Ventura) em 2026-12-06; req.md, seções 11 e 12. |
| Duração da expiração de aprovações | Sem expiração, prazo curto ou prazo moderado. | 15 minutos por solicitação de aprovação de operação protegida. | Decisão do Product Owner (Tiago Ventura) em 2026-12-06. |
| Canais de notificação do MVP | In-app ou com canais externos. | Apenas in-app (chat e dashboard). | Decisão do Product Owner em 2026-12-06; req.md, seções 5.11 e 11. |
| Composição do dashboard inicial | Todos os elementos da seção 6.1 ou subconjunto do MVP. | Saudação contextual, atividades em andamento, tarefas prioritárias, notificações e agentes ativos. | Decisão do Product Owner em 2026-12-06; req.md, seção 6.1. |
| Meta de latência do chat | Meta mensurável no MVP ou postergação. | Sem meta mensurável no MVP; meta definida no Implementation Plan junto com a fixação do modelo local. | Decisão do Product Owner em 2026-12-06. |
| Controle da autonomia condicionada | Camada extra de aprovação ou registro e reversibilidade. | Registro no log de atividades, auditabilidade e revogação por agente ou ferramenta, sem aprovação extra. | Decisão do Product Owner em 2026-12-06. |
| Comandos em sistema local | Autonomia condicionada ou sempre protegidos. | Operação protegida no MVP, com aprovação por operação e permissão individual por ferramenta. | Decisão do Product Owner em 2026-12-06; req.md, seções 5.8 e 5.10. |
| Dados enviados a serviços externos | Envio por padrão ou opt-in explícito. | Nenhum envio por padrão no MVP; configuração explícita do usuário com divulgação obrigatória. | Decisão do Product Owner em 2026-12-06; req.md, seção 9. |
| Fuso horário e critérios de notícias | Decisão imediata ou postergação. | Adiados: fuso horário na Fase 5 (automações, usando o fuso do perfil do usuário); relevância e frequência de notícias na Fase 4 (News & Monitoring, fora do MVP). | Decisão do Product Owner em 2026-12-06. |
| Prazo de tarefa em data passada | Permitir qualquer data ou bloquear datas passadas. | Prazos não podem ser datas passadas; a data atual é aceita. Validação no backend (criação e atualização) e na interface. Comparação pela data do servidor (fuso do perfil fica para a Fase 5). | Decisão do Product Owner (Tiago Ventura) em 2026-12-07, nesta conversa. |
| Métricas de geração no chat | Exibir ou não desempenho da inferência no chat. | Exibir tokens/s sob cada resposta do assistente (com tokens gerados no tooltip); métricas persistem na mensagem (coluna ``metrics``, migration V010) e viajam no SSE. Velocidade preferencialmente medida pelo servidor (timings do llama.cpp). | Decisão do Product Owner (Tiago Ventura) em 2026-12-07, nesta conversa. |
| Título das conversas | Conversas sem título exibindo apenas "Conversa sem título". | Título automático a partir da primeira mensagem do usuário (primeira linha, truncada em 60 caracteres) quando a conversa foi criada sem título; renomeação manual pelo usuário (endpoint ``PATCH /conversations/{id}``, título de 1 a 300 caracteres). | Decisão do Product Owner (Tiago Ventura) em 2026-12-07, nesta conversa. |

Alternativas técnicas, como modelo local na GPU de 12 GB, LangGraph, Langfuse, fila, agendador, armazenamento de documentos, mecanismo de autenticação e isolamento de execução, pertencem a Analysis e ao Implementation Plan e não são decididas aqui.

## 17. Riscos, Limites e Mitigações Funcionais

- **Escopo divergente entre seções da fonte — resolvido.** CONFLICT-001 foi resolvido em 2026-12-06: o MVP segue a seção 11 do req.md. Impacto residual: expectativa divergente de quem se guiar apenas pela seção 12. Mitigação: decisão registrada nesta specification, na seção de decisões e no histórico do run.
- **Dados pessoais em memória.** Fatos, preferências e episódios podem conter dados pessoais. Impacto: risco de tratamento inadequado de informações sensíveis ao usuário. Mitigação: controle total de visualizar, buscar, editar e excluir desde o MVP (REQ-006), conforme decisão humana 5.
- **Aprovações expiradas geram falhas no histórico.** Com expiração de 15 minutos (RN-003), operações solicitadas e não aprovadas no prazo não são executadas. Impacto: atividades dependentes de aprovação podem atrasar. Mitigação: expiração registrada como falha no histórico (RN-004), mantendo rastreabilidade e permitindo nova solicitação.
- **Notificações limitadas ao ambiente local.** Canais exclusivamente in-app (RN-007) podem não alcançar o usuário fora da interface. Impacto: alertas não vistos quando o usuário está ausente. Mitigação: notificações ficam disponíveis no chat e no dashboard; expansão de canais pertence à fase de integrações.
- **Risco residual de exposição externa.** Sem envio por padrão no MVP (RN-009), o risco existe quando o usuário habilita um serviço externo. Impacto: dados pessoais podem sair do ambiente local por configuração explícita. Mitigação: divulgação obrigatória de uso externo (RNF-004) e política detalhada na fase de integrações.
- **Dashboard inicial com escopo visual reduzido.** A composição foi fixada em cinco elementos (REQ-013). Impacto: elementos da seção 6.1 como notícias e resumos recentes não aparecem no MVP. Mitigação: composição confirmada pelo Product Owner; expansão segue o roadmap das fases.
- **Comandos locais elevam o risco operacional.** Todo comando no sistema local é operação protegida (RN-008), mas a superfície de risco permanece. Impacto: comandos indevidos podem afetar o ambiente local. Mitigação: aprovação por operação, permissão individual por ferramenta (req.md, seção 5.8) e isolamento pertencente ao Implementation Plan (RNF-002).
- **Desempenho do chat sem meta mensurável no MVP.** Decisão registrada: sem meta no MVP (RN-010). Impacto: expectativa de desempenho não verificável nesta entrega. Mitigação: meta será definida no Implementation Plan junto com a fixação do modelo local.

## 18. Questões em Aberto

**CONFLICT-001 — Escopo de tarefas, permissões básicas e dashboard inicial — RESOLVIDO**

**Fonte A — req.md, seção 11 "Escopo do MVP":** inclui "Sistema básico de permissões", "Gerenciamento de tarefas" e "Dashboard inicial" no MVP.

**Fonte B — req.md, seção 12 "Evolução do Produto":** posiciona Tarefas e Dashboard na Fase 3 e Aprovações na Fase 5, e não menciona explicitamente tarefas e dashboard nas Fases 1 e 2.

**Status:** RESOLVIDO em 2026-12-06.

**Decisão do Product Owner (Tiago Ventura):** o MVP segue a seção 11 do req.md; tarefas, permissões básicas e dashboard inicial permanecem no escopo do MVP. O roadmap da seção 12 permanece como orientação de fases futuras, sem remoção de escopo.

| Questão | Responsável | Status |
|---------|-------------|--------|
| Qual a duração da expiração das aprovações de operações protegidas? | Product Owner | resolvida — 15 minutos (RN-003, AC-022) |
| Quais são os critérios de relevância e a frequência de notícias e monitoramento? | Product Owner | adiada — Fase 4 (News & Monitoring, fora do MVP) |
| Quais canais de notificação existem no MVP? | Product Owner | resolvida — apenas in-app, chat e dashboard (RN-007, AC-023) |
| Qual fuso horário deve ser usado em agendamentos e resumos periódicos? | Product Owner | adiada — Fase 5 (automações), usando o fuso do perfil do usuário |
| Quais dados podem ser enviados a serviços externos e sob quais condições? | Product Owner | resolvida — nenhum envio por padrão no MVP; configuração explícita + divulgação (RN-009, AC-026); política detalhada na fase de integrações |
| Quais limites de execução se aplicam a "Sistemas locais" e ao agente Developer? | Product Owner | resolvida — comando local é operação protegida com aprovação por operação (RN-008, AC-025); isolamento pertence ao Implementation Plan |
| Quais elementos do dashboard da seção 6.1 compõem o "dashboard inicial" do MVP? | Product Owner | resolvida — REQ-013, AC-014 |
| Qual é a meta de latência alvo do chat como RNF? | Product Owner | resolvida — sem meta mensurável no MVP (RN-010); meta no Implementation Plan |
| Qual controle se aplica à autonomia condicionada além da classificação inicial? | Product Owner | resolvida — registro no log de atividades, auditabilidade e revogação por agente/ferramenta (RN-001, AC-024) |

Itens exclusivamente técnicos, como escolha de modelo local na GPU de 12 GB, LangGraph, Langfuse, fila, agendador, armazenamento de documentos, mecanismo de autenticação e isolamento de execução, pertencem a Analysis e ao Implementation Plan e não são questões em aberto funcionais.

## 19. Rastreabilidade

| Critério | Requisito | Teste | Status |
|----------|-----------|-------|--------|
| AC-001 | REQ-001 | `pendente` | `pendente` |
| AC-002 | REQ-002 | `pendente` | `pendente` |
| AC-003 | REQ-003 | `pendente` | `pendente` |
| AC-004 | REQ-004 | `pendente` | `pendente` |
| AC-005 | REQ-005 | `pendente` | `pendente` |
| AC-006 | REQ-006 | `pendente` | `pendente` |
| AC-007 | REQ-007 | `pendente` | `pendente` |
| AC-008 | REQ-008 | `pendente` | `pendente` |
| AC-009 | REQ-009 | `pendente` | `pendente` |
| AC-010 | REQ-010, RN-002 | `pendente` | `pendente` |
| AC-011 | REQ-010, RN-003 | `pendente` | `pendente` |
| AC-012 | REQ-011 | `pendente` | `pendente` |
| AC-013 | REQ-012, REQ-014 | `pendente` | `pendente` |
| AC-014 | REQ-013 | `pendente` | `pendente` |
| AC-015 | REQ-014, RNF-005 | `pendente` | `pendente` |
| AC-016 | REQ-015, RN-005 | `pendente` | `pendente` |
| AC-017 | RNF-001 | `pendente` | `pendente` |
| AC-018 | RNF-002 | `pendente` | `pendente` |
| AC-019 | RNF-003 | `pendente` | `pendente` |
| AC-020 | RNF-004 | `pendente` | `pendente` |
| AC-021 | RNF-005 | `pendente` | `pendente` |
| AC-022 | REQ-010, RN-003, RN-004 | `pendente` | `pendente` |
| AC-023 | REQ-015, RN-007 | `pendente` | `pendente` |
| AC-024 | REQ-014, RN-001 | `pendente` | `pendente` |
| AC-025 | REQ-010, RN-008 | `pendente` | `pendente` |
| AC-026 | RNF-004, RN-009 | `pendente` | `pendente` |

| Item | Origem |
|------|--------|
| REQ-001 a REQ-015 | req.md, seções aplicáveis, e decisões humanas 1 a 5 quando aplicável. |
| RNF-001 a RNF-005 | req.md, seção 9, e seção 7.1. |
| RN-001 a RN-010 | req.md, seções 5.10, 5.3, 5.8, 5.11 e 9; decisões humanas 1, 3, 4 e 5; decisões do Product Owner em 2026-12-06. |
| AC-001 a AC-026 | Critérios derivados dos requisitos e regras acima, sem introduzir comportamento novo. |
| CONFLICT-001 | req.md, seções 11 e 12; resolvido por decisão do Product Owner (Tiago Ventura) em 2026-12-06. |
| Questões em aberto | Resolvidas ou adiadas por decisão do Product Owner (Tiago Ventura) em 2026-12-06; decisões registradas nesta specification. |

## 20. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-06 | Criação do rascunho da specification do MVP a partir de req.md versão 0.2 e das decisões humanas de 2026-12-06. | PRD Writer (agente SDD) |
| 2026-12-06 | Aprovação funcional do gate `specification` (run hanna-escopo-produto). | Tiago Ventura (Product Owner) |
| 2026-12-06 | Resolução do CONFLICT-001 e das questões em aberto conforme propostas confirmadas pelo Product Owner (Tiago Ventura); atualização de REQ-013, RN-001, RN-003, RNF-004, AC-014; adição de RN-007 a RN-010 e AC-022 a AC-026. | Agente SDD (decisões de Tiago Ventura) |
