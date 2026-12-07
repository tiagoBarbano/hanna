# HANNA — Escopo Bruto do Produto

**Versão:** 0.2  
**Tipo:** Assistente pessoal de IA  
**Nome:** HANNA  
**Personalidade:** Autonomous  
**Modelo de interação:** Mixed  
**Canal inicial:** Web

---

# 1. Visão do Produto

A HANNA é uma assistente pessoal de inteligência artificial projetada para atuar como uma central de inteligência, organização e execução de atividades pessoais, profissionais e técnicas.

Seu objetivo é compreender o contexto do usuário, manter memória persistente, acompanhar informações relevantes, identificar necessidades, sugerir iniciativas e executar tarefas por meio de ferramentas e agentes especializados.

A HANNA deve funcionar como uma assistente proativa, capaz de trabalhar continuamente em segundo plano, respeitando limites de autonomia e permissões previamente definidos.

A experiência deve combinar conversação natural com uma interface visual de acompanhamento, permitindo visualizar tarefas, projetos, informações, notícias, ideias, agentes e atividades em execução.

# 2. Objetivos

- Centralizar informações pessoais e profissionais.
- Oferecer uma interface única para interação com IA.
- Manter memória persistente e contextualizada.
- Acompanhar notícias, assuntos e fontes de interesse.
- Organizar tarefas, projetos, compromissos e ideias.
- Executar atividades por meio de agentes especializados.
- Realizar pesquisas e produzir resumos.
- Automatizar atividades recorrentes.
- Monitorar atividades e apresentar notificações relevantes.
- Permitir execução autônoma dentro de limites autorizados.
- Integrar modelos locais e serviços externos.

# 3. Personalidade e comportamento

## 3.1 Personalidade: Autonomous

A HANNA deve apresentar comportamento proativo e autônomo.

Características:

- Iniciativa própria.
- Capacidade de identificar oportunidades de ação.
- Memória de interações anteriores.
- Capacidade de planejar atividades.
- Execução de tarefas autorizadas.
- Monitoramento contínuo de atividades programadas.
- Comunicação transparente sobre ações e resultados.

A HANNA não deve depender exclusivamente de comandos explícitos. Quando identificar uma oportunidade relevante, poderá sugerir ou iniciar uma atividade dentro das permissões disponíveis.

## 3.2 Modelo de interação: Mixed

A interação deverá combinar:

- Conversação natural.
- Comandos objetivos.
- Solicitações de execução.
- Notificações proativas.
- Apresentação visual de informações.
- Acompanhamento de tarefas e agentes.

Exemplo:

"Pesquise as principais novidades sobre inteligência artificial e prepare um resumo para amanhã."

A HANNA deverá compreender a solicitação, planejar a execução, realizar a pesquisa e apresentar o resultado.

# 4. Público e contexto de utilização

A HANNA será inicialmente uma assistente de uso pessoal, com foco em três grandes contextos:

1. **Pessoal:** organização da rotina, informações, interesses e atividades.
2. **Profissional:** produtividade, pesquisas, projetos e acompanhamento de assuntos.
3. **Técnico:** desenvolvimento, infraestrutura, tecnologia, automações e pesquisas especializadas.

# 5. Módulos funcionais

## 5.1 Assistant Core

Núcleo central responsável pela inteligência e coordenação da HANNA.

Responsabilidades:

- Interpretar solicitações.
- Identificar intenções.
- Consultar memória.
- Planejar atividades.
- Selecionar agentes e ferramentas.
- Coordenar execuções.
- Gerenciar contexto.
- Consolidar resultados.
- Decidir quando solicitar autorização.

## 5.2 Agent Manager

Gerenciador de agentes especializados.

Responsabilidades:

- Registrar agentes.
- Definir suas especialidades.
- Gerenciar instruções e configurações.
- Executar agentes individualmente.
- Coordenar múltiplos agentes.
- Acompanhar execuções.
- Registrar resultados e erros.
- Permitir execução independente sob demanda.

Agentes inicialmente previstos:

| Agente | Responsabilidade |
|---|---|
| Personal | Assistência pessoal e organização |
| Productivity | Tarefas e produtividade |
| News | Notícias e monitoramento |
| Research | Pesquisas e análises |
| Developer | Atividades técnicas e desenvolvimento |
| Security | Pesquisas e análises de segurança |
| Homelab | Infraestrutura e monitoramento técnico |

Os agentes devem ser independentes, reutilizáveis e executáveis individualmente.

## 5.3 Memory System

Sistema de memória persistente.

Responsabilidades:

- Armazenar informações relevantes.
- Recuperar contexto de conversas anteriores.
- Identificar preferências.
- Registrar fatos e conhecimentos.
- Relacionar informações.
- Atualizar informações antigas.
- Evitar duplicidades.
- Permitir consulta e gerenciamento da memória.

Tipos de memória:

- Episódica: acontecimentos e interações.
- Semântica: fatos e conhecimentos.
- Preferências: escolhas e configurações.
- Operacional: tarefas, projetos e atividades.
- Contextual: informações relevantes para determinada atividade.

A memória deverá utilizar armazenamento relacional e busca semântica.

## 5.4 Planner

Responsável pelo planejamento e decomposição de solicitações.

Funcionalidades:

- Transformar solicitações em planos.
- Dividir atividades em etapas.
- Identificar dependências.
- Selecionar agentes.
- Definir prioridades.
- Acompanhar execução.
- Replanejar quando necessário.

## 5.5 Tasks Management

Gerenciamento de tarefas pessoais e operacionais.

Funcionalidades:

- Criar tarefas.
- Definir prioridades.
- Definir prazos.
- Organizar por categorias.
- Relacionar tarefas a projetos.
- Acompanhar status.
- Registrar histórico.
- Criar tarefas por meio de conversação.
- Permitir atualização por agentes autorizados.

## 5.6 Knowledge Base

Base central de conhecimento.

Funcionalidades:

- Armazenar documentos.
- Registrar referências.
- Indexar informações.
- Realizar pesquisas semânticas.
- Relacionar conhecimentos.
- Produzir resumos.
- Consultar informações armazenadas.

## 5.7 News & Monitoring

Monitoramento de informações externas.

Funcionalidades:

- Acompanhar fontes de notícias.
- Monitorar assuntos específicos.
- Identificar novidades relevantes.
- Produzir resumos.
- Agrupar notícias relacionadas.
- Evitar duplicidades.
- Apresentar fontes e referências.
- Criar notificações sobre acontecimentos importantes.

## 5.8 Tools & Integrations

Camada de integração com ferramentas externas.

Possíveis integrações:

- Navegação e pesquisa Web.
- RSS.
- APIs externas.
- Calendários.
- E-mail.
- Arquivos e documentos.
- Serviços de produtividade.
- MCP.
- Sistemas locais.
- Ferramentas de desenvolvimento.

As ferramentas deverão possuir permissões individuais e registro de utilização.

## 5.9 Automation Engine

Motor de automações.

Funcionalidades:

- Criar automações.
- Executar atividades recorrentes.
- Agendar tarefas.
- Monitorar condições.
- Acionar agentes.
- Executar fluxos de trabalho.
- Registrar resultados.
- Permitir pausas e cancelamentos.

## 5.10 Permissions & Approvals

Sistema de controle de autonomia.

Classificação inicial:

**Autonomia livre**

- Pesquisar informações.
- Consultar fontes.
- Produzir resumos.
- Organizar informações.
- Monitorar assuntos.
- Consultar dados autorizados.

**Autonomia condicionada**

- Criar compromissos.
- Alterar tarefas.
- Executar automações.
- Modificar arquivos.
- Interagir com serviços externos.

**Autonomia protegida**

- Enviar mensagens ou e-mails.
- Excluir dados.
- Executar comandos administrativos.
- Modificar infraestrutura.
- Realizar operações financeiras.
- Compartilhar informações pessoais.

As operações protegidas deverão exigir autorização explícita.

## 5.11 Notifications

Sistema de notificações.

Funcionalidades:

- Notificações de tarefas concluídas.
- Alertas de atividades.
- Resultados de pesquisas.
- Notícias relevantes.
- Solicitações de autorização.
- Falhas em automações.
- Resumos periódicos.

# 6. Interface Web

A interface será o canal inicial de interação com a HANNA.

## 6.1 Dashboard

Visão geral da assistente.

Elementos:

- Saudação contextual.
- Resumo do dia.
- Atividades em andamento.
- Tarefas prioritárias.
- Notificações.
- Resumos recentes.
- Notícias relevantes.
- Agentes ativos.

## 6.2 Chat

Interface de conversação.

Funcionalidades:

- Conversação contínua.
- Histórico.
- Contexto persistente.
- Execução de comandos.
- Exibição de atividades dos agentes.
- Aprovação de operações.
- Apresentação de resultados.

## 6.3 Mural

Interface visual baseada em cartões e post-its.

Tipos de cartões:

- Ideias.
- Lembretes.
- Resumos.
- Notícias.
- Tarefas.
- Projetos.
- Pesquisas.
- Alertas.

Deverá permitir organização visual, movimentação, categorização e relacionamento entre cartões.

## 6.4 Tasks

Painel de tarefas.

Visualizações:

- Lista.
- Kanban.
- Calendário.
- Prioridades.
- Tarefas por projeto.

## 6.5 Projects

Organização de projetos pessoais e profissionais.

Funcionalidades:

- Cadastro de projetos.
- Objetivos.
- Tarefas relacionadas.
- Documentos.
- Histórico.
- Agentes associados.

## 6.6 Knowledge

Interface para consulta e gerenciamento da base de conhecimento.

## 6.7 Agents

Painel de agentes.

Funcionalidades:

- Listagem.
- Configuração.
- Execução manual.
- Histórico.
- Estado atual.
- Resultados.
- Logs de execução.

## 6.8 Automations

Interface para gerenciamento de automações.

## 6.9 Activity & Approvals

Histórico de atividades e central de autorizações.

## 6.10 Settings

Configurações gerais:

- Perfil.
- Preferências.
- Memória.
- Modelos.
- Integrações.
- Ferramentas.
- Permissões.
- Notificações.
- Segurança.

# 7. Arquitetura Técnica

## 7.1 Princípios arquiteturais

- Local-first.
- Modularidade.
- Independência dos agentes.
- Separação entre interface, inteligência e execução.
- Segurança por padrão.
- Observabilidade.
- Persistência centralizada.
- Evolução incremental.
- Integração com modelos locais e externos.

## 7.2 Stack tecnológica proposta

| Camada | Tecnologia |
|---|---|
| Frontend | Next.js + TypeScript |
| Interface | Tailwind CSS + shadcn/ui |
| Backend | Python + FastAPI |
| Serialização | msgspec |
| Banco de dados | PostgreSQL |
| Busca vetorial | pgvector |
| Persistência | SQL direto |
| Inferência inicial | Strata |
| Modelo inicial | Qwen |
| Orquestração de agentes | LangGraph (a avaliar) |
| Execução assíncrona | Workers Python |
| Agendamento | APScheduler ou equivalente |
| Observabilidade | Logs estruturados e Langfuse (a avaliar) |
| Infraestrutura | Docker |

A escolha definitiva das bibliotecas de orquestração, filas e observabilidade deverá considerar a compatibilidade com os modelos locais e a simplicidade operacional.

## 7.3 Banco de dados

O PostgreSQL será o banco de dados principal desde a primeira versão.

O pgvector será utilizado para armazenamento e recuperação de embeddings, permitindo busca semântica sem depender inicialmente de um banco vetorial separado.

Principais domínios de dados:

| Domínio | Entidades principais |
|---|---|
| Identidade | users, profiles, preferences |
| Conversação | conversations, messages |
| Memória | memories, memory_embeddings |
| Agentes | agents, agent_runs |
| Planejamento | plans, plan_steps |
| Tarefas | tasks, task_events |
| Conhecimento | knowledge_items, knowledge_sources |
| Notícias | news_items, news_sources |
| Automações | automations, automation_runs |
| Ferramentas | tools, tool_executions |
| Segurança | permissions, approvals, audit_logs |
| Interface | notes, projects, notifications |

Requisitos de persistência:

- Integridade referencial.
- Índices adequados.
- Uso de JSONB quando houver necessidade de estruturas flexíveis.
- Migrações versionadas.
- Backup e recuperação.
- Registro de operações relevantes.
- Controle de acesso.
- Suporte a transações.

O acesso aos dados deverá utilizar SQL explícito, evitando uma camada ORM pesada.

# 8. Infraestrutura

A primeira instalação deverá aproveitar a infraestrutura local disponível.

Componentes:

- Servidor Linux.
- GPU NVIDIA RTX 3060 12 GB.
- Modelo local via Strata.
- Backend Python.
- PostgreSQL com pgvector.
- Frontend Web.
- Workers para tarefas assíncronas.

A infraestrutura deverá permitir que o modelo de IA, o banco de dados e os serviços da HANNA funcionem localmente, com integrações externas opcionais.

# 9. Segurança e privacidade

Requisitos iniciais:

- Autenticação.
- Controle de sessões.
- Gestão de permissões.
- Segregação de ferramentas.
- Registro de atividades.
- Auditoria de operações.
- Aprovação para ações sensíveis.
- Proteção de credenciais.
- Criptografia de dados em trânsito.
- Backups protegidos.
- Isolamento de execução de comandos.
- Controle sobre informações enviadas a serviços externos.

A HANNA deverá informar quando uma operação utilizar serviços externos ou compartilhar informações fora do ambiente local.

# 10. Autonomia e execução

A HANNA deverá possuir capacidade de execução em segundo plano.

Exemplos:

- Pesquisar notícias diariamente.
- Monitorar assuntos específicos.
- Preparar resumos periódicos.
- Acompanhar tarefas.
- Identificar atividades atrasadas.
- Executar agentes programados.
- Sugerir ações.
- Notificar sobre acontecimentos relevantes.

Toda execução deverá possuir estado rastreável, histórico e possibilidade de cancelamento quando aplicável.

# 11. Escopo do MVP

A primeira versão deverá priorizar a construção do núcleo funcional.

**Incluído no MVP:**

1. Interface Web.
2. Chat funcional.
3. Integração com Strata.
4. PostgreSQL.
5. pgvector.
6. Histórico de conversas.
7. Memória persistente inicial.
8. Cadastro e execução de agentes.
9. Sistema básico de permissões.
10. Gerenciamento de tarefas.
11. Dashboard inicial.
12. Registro de atividades.

**Fora do MVP:**

- Aplicativo nativo.
- Telegram e WhatsApp.
- Interface por voz.
- Multiusuário.
- Marketplace de agentes.
- Treinamento de modelos.
- Execução irrestrita de comandos.
- Integrações complexas com múltiplos serviços externos.

# 12. Evolução do Produto

## Fase 1 — Fundação

- Estrutura do projeto.
- Backend.
- Frontend.
- PostgreSQL e pgvector.
- Integração com Strata.
- Chat.
- Histórico.

## Fase 2 — Memória e agentes

- Sistema de memória.
- Recuperação contextual.
- Agent Manager.
- Agentes independentes.
- Execução assíncrona.
- Histórico de execuções.

## Fase 3 — Produtividade

- Tarefas.
- Projetos.
- Mural.
- Dashboard.
- Notificações.

## Fase 4 — Conhecimento e pesquisa

- Pesquisa Web.
- Notícias.
- Monitoramento.
- Base de conhecimento.
- Resumos automáticos.

## Fase 5 — Integrações e automações

- Ferramentas externas.
- MCP.
- Agendamento.
- Automações.
- Aprovações.

## Fase 6 — Autonomia avançada

- Planejamento proativo.
- Execução de fluxos complexos.
- Coordenação de múltiplos agentes.
- Monitoramento contínuo.
- Recomendações contextuais.

# 13. Critérios de sucesso

A HANNA deverá ser capaz de:

- Conversar naturalmente pela interface Web.
- Utilizar modelos locais.
- Manter memória entre conversas.
- Recuperar informações anteriores.
- Executar agentes individualmente.
- Coordenar agentes especializados.
- Organizar tarefas e projetos.
- Produzir pesquisas com referências.
- Executar atividades em segundo plano.
- Apresentar resultados no dashboard e no mural.
- Solicitar autorização antes de operações protegidas.
- Registrar suas atividades.
- Permitir ao usuário acompanhar e controlar sua autonomia.

# 14. Diretriz arquitetural final

A HANNA deverá começar como um **monólito modular com workers independentes**, evitando complexidade prematura de microsserviços.

O PostgreSQL será a fonte central de persistência, incluindo dados relacionais, metadados flexíveis e embeddings vetoriais por meio do pgvector.

O núcleo de inteligência será responsável por interpretar solicitações e coordenar agentes, enquanto os workers executarão atividades assíncronas.

A interface Web será o ponto central de interação, acompanhamento e controle.

A arquitetura deverá permitir evolução gradual, sem exigir reestruturação completa quando novos agentes, ferramentas ou canais forem incorporados.

---

**Resultado esperado:** uma assistente pessoal autônoma, extensível e local-first, capaz de compreender contexto, organizar informações, pesquisar, planejar e executar atividades autorizadas em um ambiente integrado.