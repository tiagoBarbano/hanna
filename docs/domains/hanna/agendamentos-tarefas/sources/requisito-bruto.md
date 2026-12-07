# Requisito bruto — Agendamentos de tarefas com APIs externas

Fonte: conversa do Product Owner (Tiago Ventura) com o assistente SDD, em
2026-12-07. Este arquivo preserva o texto e as decisões humanas relevantes;
nenhum outro documento de entrada foi fornecido para esta demanda.

## Contexto

O Product Owner pediu inicialmente dois casos de uso de agendamento:

1. Verificar o processo de placa de vídeo (GPU) periodicamente;
2. Fazer análise de Bitcoin (dados de mercado).

Na conversa, o assistente contextualizou que agendamento/automações estão fora
do escopo do MVP atual (roadmap seção 12 da fonte do req.md = Fase 5) e
apresentou opções. Decisões humanas registradas na mesma conversa:

- **Opção escolhida:** Opção A — abrir um novo run SDD para "Agendamentos e
  Automações" (traga a Fase 5 para o primeiro plano).
- **Dados externos:** a análise de Bitcoin **pode consultar APIs públicas
  externas** (ex.: CoinGecko/Binance); inferência e processamento continuam
  100% locais.

## Escopo aprovado pelo Product Owner (citação literal)

> Quero permitir a criacao de qualquer agendamento de tarefa com acesso a
> apis externas.

Interpretação registrada pelo agente (sujeita a confirmação na specification):

- O usuário deve poder criar, pela interface, agendamentos de **quaisquer
  tarefas** (recorrência e/ou horários definidos pelo usuário), não apenas os
  dois casos de uso iniciais (GPU e Bitcoin).
- Cada agendamento pode envolver **acesso a APIs externas** (dados de
  mercado, saúde de serviços, etc.), mantendo a inferência local (local-first).
- Notificações/resultados seguem a postura do MVP: in-app (chat e dashboard),
  sem canais externos (RN-007/REQ-015), salvo decisão explícita posterior.

## Questões em aberto (não respondidas pelo PO até agora)

As perguntas abaixo foram formuladas na conversa e **não respondidas** (o PO
disse que quer o escopo amplo, sem detalhar os itens):

1. Mecanismo de recorrência: expressão cron por agendamento vs. intervalos e
   horários simples? (agente recomenda cron por agendamento)
2. Formato da análise/alertas de Bitcoin: regras configuráveis + resumo
   in-app, só resumo periódico, ou só alertas de threshold?
3. Check de GPU: o que exatamente verificar (presença do processo, VRAM,
   `nvidia-smi`, `docker stats`)? Isso depende do fluxo `comando_local`,
   hoje default-deny, com achados F-01/F-02 pendentes na revisão do run
   anterior.
4. Fonte de dados externa de mercado: qual API pública (CoinGecko, Binance,
   outras)? Quem define as fontes por agendamento?

Responsável pelo tratamento: Product Owner (Tiago Ventura).
