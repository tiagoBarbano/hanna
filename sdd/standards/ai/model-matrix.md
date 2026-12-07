# Modelos de Agentes

Matriz de modelo principal e substituto por agente SDD.

| Agent                            | Modelo principal    | Substituto          | Motivo                                             |
| -------------------------------- | ------------------- | ------------------- | -------------------------------------------------- |
| **SDD Orchestrator**             | `gpt-6-sol`         | `claude-sonnet-5.5` | Orquestração e tomada de decisão entre agentes     |
| **SDD Analysis Agent**           | `gpt-6-sol`         | `claude-sonnet-5.5` | Análise de requisitos e regras                     |
| **SDD Context Agent**            | `gpt-6-luna`        | `claude-sonnet-5.5` | Leitura e consolidação de contexto                 |
| **SDD Impact Agent**             | `claude-opus-5.5`   | `gpt-6-sol`         | Análise de impacto arquitetural e dependências     |
| **SDD Specification Agent**      | `gpt-6-sol`         | `claude-sonnet-5.5` | Transformar análise em especificação               |
| **SDD Implementation Agent**     | `claude-sonnet-5.5` | `gpt-6-sol`         | Implementação de código                            |
| **SDD Review Agent**             | `claude-opus-5.5`   | `gpt-6-sol`         | Revisão profunda contra SDD/arquitetura            |
| **SDD Validation Agent**         | `claude-sonnet-5.5` | `gpt-6-sol`         | Testes, critérios de aceite e validação            |
| **SDD Reverse Agent**            | `claude-opus-5.5`   | `gpt-6-sol`         | Engenharia reversa e reconstrução de comportamento |
| **SDD Frontend Developer Agent** | `claude-sonnet-5.5` | `gpt-5.6-sol`       | Implementação Next.js/TypeScript                   |
| **SDD Confluence Publisher**     | `gpt-6-luna`        | `claude-sonnet-5.5` | Publicação/documentação                            |
| **SDD Jira Workflow Agent**      | `gpt-6-luna`        | `gpt-6-sol`         | Operações estruturadas no Jira                     |
