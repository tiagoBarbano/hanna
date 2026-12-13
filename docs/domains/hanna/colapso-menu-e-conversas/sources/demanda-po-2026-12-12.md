# Demanda do PO — Recolhimento (collapse) do menu e das conversas

> **Data:** 2026-12-12
> **Origem:** conversa direta com o Product Owner (Tiago Ventura), após a
> conclusão do run `ux-navegacao-selecao-modelo`
> **Classificação:** fonte de requisito bruto (não é specification)

## Texto original do PO

> Gostaria de fazer um ajuste no visual antes de seguir.
> Preciso adicionar no menu principal um recolhimento/collapse, bem como
> dentro do chat para as conversar.

## Decisões coletadas em clarificação (mesma data)

1. **Menu principal:** botão de recolhimento que alterna a sidebar entre modo
   expandido (rótulos) e modo só-ícones (largura reduzida + tooltip/rótulo
   acessível); itens permanecem navegáveis.
2. **Painel de conversas do chat:** toggle que oculta/restaura o painel,
   deixando a conversa ativa em tela cheia; conversa selecionada inalterada.
3. **Persistência:** estado de cada painel persiste em `localStorage` e é
   restaurado ao carregar; indisponibilidade de `localStorage` → estado
   padrão expandido, sem erro.
