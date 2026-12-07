# SDD Standards Kit

Esta pasta contém os standards reutilizáveis do kit SDD, organizados por categoria.

## 📂 Estrutura

| Categoria | Descrição |
|-----------|-----------|
| [ai/](./ai/) | Protocolos e configuração de agentes de IA |
| [architecture/](./architecture/) | Arquitetura e estrutura do projeto |
| [backend/](./backend/) | Padrões de código e APIs backend (Java e Python) |
| [cache/](./cache/) | Cache hardening e security rules |
| [database/](./database/) | Banco de dados SQL e NoSQL (Java e Python) |
| [documentation/](./documentation/) | Documentação do produto |
| [frontend/](./frontend/) | Padrões de desenvolvimento frontend |
| [messaging/](./messaging/) | Padrões de mensageria e event-driven |
| [quality/](./quality/) | Definition of Done, Code Review e complementos por stack |
| [testing/](./testing/) | Estratégias e padrões de testes |

## 📋 Convenção de nomes

Os arquivos seguem o padrão:

```
<categoria>/<stack>-<dominio>.md
```

- **Sem numeração no nome.** A ordem de leitura é definida pelo `README.md`
  de cada categoria, que é o índice canônico. Isso evita que reorganizações
  quebrem a sequência numérica.
- **Stack como prefixo** (`java-`, `python-`) quando o documento é específico
  de uma linguagem. Omita o prefixo quando o conteúdo for genérico ou já for
  unívoco pelo nome do domínio (ex.: `playwright-e2e.md`).

### Complementos por stack

Documentos que valem para qualquer stack ficam **sem** prefixo
(`definition-of-done.md`, `code-review.md`). Quando há critérios específicos de
linguagem ou framework, crie `<stack>-additions.md` na mesma categoria
(`java-additions.md`). O complemento nunca substitui o genérico — ele o
complementa, e um item só está satisfeito quando ambos forem atendidos.
- **Não repita o nome da categoria** no arquivo (use `nextjs-typescript.md`
  em `frontend/`, não `frontend-nextjs-standard.md`).
- **kebab-case estrito**, tudo em minúsculas.

## 📄 Convenção de conteúdo

Cada documento deve começar com um H1 sem numeração:

```markdown
# Título do Standard

> **Stack:** Java 21+, Spring Boot 4
> **Aplica-se a:** todo código backend entregue
```

Use `##` para as seções internas. Nunca use `#` além do título principal —
isso preserva a geração automática de índice e sumário.

## 📋 Como usar

Consulte e aplique os standards pertinentes à stack e ao escopo do projeto.
Cada `README.md` de categoria lista seus documentos em ordem de leitura
recomendada e aponta os relacionados.

Os requisitos gerais de interação, Definition of Done e revisão continuam
aplicáveis conforme definido em `sdd/core/quality-gates.md`.
