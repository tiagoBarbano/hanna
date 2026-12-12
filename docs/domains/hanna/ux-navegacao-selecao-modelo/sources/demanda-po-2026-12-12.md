# Demanda do PO — Navegação agrupada e seleção de agente/modelo no chat

> **Data:** 2026-12-12
> **Origem:** conversa direta com o Product Owner (Tiago Ventura)
> **Classificação:** fonte de requisito bruto (não é specification)

## Texto original do PO

> gostaria de melhorar a parte visual.
> 1 - O menu poderia ser organizador por sessao: ex.: dashboard, chat, MCP,
> settings. Agrupar de forma logica
> 2 - na pagina do chat poderia permitir selecionar um agente e o modelo
> cadastrado. neste ultimo caso hj está fixo um, mas seria possivel cadastrar?

## Decisões coletadas em clarificação (mesma data)

1. **Agrupamento do menu:** proposta base aprovada pelo PO — 5 seções com os
   itens existentes (sem criar/remover rotas):
   - **Principal:** Dashboard, Chat
   - **Operação:** Tarefas, Agendamentos, Aprovações, Atividades
   - **Dados & Agentes:** Memória, Agentes
   - **Integrações:** MCP, Sites permitidos
   - **Sistema:** Backup
2. **Cadastro de modelos:** *registry completo* — modelos cadastrados no
   produto com nome, endpoint (base_url OpenAI-compatible), chave de API
   opcional e flag "default". Permite alternar entre endpoints (ex.: Strata
   remoto na LAN e llama-server local) por conversa.
3. **Agente no chat:** *persona da conversa* — o agente escolhido molda as
   respostas do assistente naquela conversa (nome, especialidade e
   instruções do cadastro de agentes existente); seleção por conversa,
   persistida. Sem seletor = comportamento atual.
4. **Onde ficam os seletores:** no cabeçalho da conversa ativa no chat
   (dois selects: agente + modelo), aplicando àquela conversa.
