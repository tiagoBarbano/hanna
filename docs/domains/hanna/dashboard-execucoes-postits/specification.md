# Specification — Card "Últimas execuções" no estilo post-it

- **Run:** `dashboard-execucoes-postits`
- **Status:** aprovada (gate `specification`, Tiago Ventura, 2026-12-09)
- **Data:** 2026-12-09
- **Domínio:** hanna / dashboard
- **Relacionado:** refinamento visual da feature `dashboard-ultima-execucao`
  (REQ-028/029 já aprovadas — dados, contrato e navegação **não mudam**).

## 1. Contexto e origem

O PO viu o card "Últimas execuções" no dashboard e pediu: **"Gostaria de
ver o texto de forma mais moderna, no modelo de post its, é possível?"**
(2026-12-09).

## 2. Objetivo

Apresentar as últimas execuções como **post-its** (notas adesivas), mantendo
as mesmas informações e o mesmo comportamento (clique → `/schedules`).

## 3. Requisitos

### REQ-030 — Aparência de post-it

Cada execução é renderizada como um post-it com:

- **fundo pastel** escolhido ciclicamente entre uma paleta curta
  (amarelo, rosa, azul, verde — tons suaves coerentes com a direção
  visual "Aurora Ink" do projeto);
- **rotação leve e determinística** (ex.: -2°, +1.5°, -1°, +2° por índice —
  sem aleatoriedade em tempo de render, para evitar "pulos" entre renders);
- **sombra suave** e cantos levemente arredondados;
- **efeito de "fita adesiva"** (pequeno retângulo translúcido no topo
  central) — puramente decorativo;
- tipografia do corpo em fonte com aparência manuscrita **somente se já
  disponível no design system**; caso contrário, mantém-se a fonte padrão
  do projeto (sem introdução de dependência nova — ver fora de escopo).

### REQ-031 — Conteúdo e interação preservados

Cada post-it mantém: título do agendamento, resumo (truncado com tooltip)
e horário de conclusão; o clique continua navegando para `/schedules`
(REQ-029 da spec anterior). Estados de carregamento/vazio permanecem.

### REQ-032 — Acessibilidade e legibilidade

- Contraste suficiente do texto sobre os fundos pastéis (texto escuro);
- rotação não pode prejudicar leitura nem focagem por teclado (elemento
  focável mantém `data-testid` e comportamento de botão);
- respeitar `prefers-reduced-motion` (sem transições de hover que girarem).

## 4. Requisitos não funcionais

### RNF-008 — Sem mudança de contrato nem de dados

Nenhuma alteração em backend, API ou schemas zod; apenas apresentação no
componente `dashboard-view.tsx` (e CSS utilitário existente/Tailwind).

## 5. Critérios de aceitação

### AC-044

Dado o dashboard com execuções concluídas, quando o usuário o abre, então
cada execução aparece como post-it pastel com rotação leve, sombra e
resumo legível.

### AC-045

Dado um post-it, quando o usuário clica, então navega para `/schedules`
(comportamento idêntico ao atual).

### AC-046

Dado o dashboard com mais de 4 execuções, quando o usuário o abre, então
os fundos pastéis se repetem ciclicamente e a leitura permanece possível
(contraste preservado).

## 6. Fora de escopo

- Novas fontes/dependências (ex.: fonte manuscrita externa) — apenas se já
  existente no design system;
- Alterações de dados, contrato ou backend;
- Post-its para falhas (mantém-se decisão QO-012).

## 7. Questões em aberto

| ID | Questão | Responsável |
|----|---------|-------------|
| QO-013 | Paleta pastéis proposta (amarelo/rosa/azul/verde suaves) atende, ou o PO quer outra paleta? **Respondida:** PO pediu tons mais escuros/saturados ("a cor ficou muito clara", 2026-12-09) — paleta movida de `*-100` para `*-200`. | PO |

## 8. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Rascunho inicial a partir da demanda do PO | Agente SDD |
