# Requisito bruto — Sites permitidos para acesso externo

## Fonte

Conversa com o Product Owner (Tiago Ventura) em 2026-12-07, após a entrega
da feature `agendamentos-tarefas` e do exemplo de agendamento a cada 5
minutos.

## Citações literais

> "gostaria q esse agendamente pudesse acessar a internet sem selecionar o site."

Ao ser questionado sobre o desenho atual (registro fechado de provedores,
hoje apenas CoinGecko) e sobre as alternativas, o Product Owner respondeu:

> "Poderia existir um lugar para cadastrar os sites permitidos."

## Contexto da conversa

- O desenho atual (`hanna-agendamentos-tarefas`) impede URLs arbitrárias de
  propósito: registro fechado de provedores no código + opt-in duplo
  (`HANNA_EXTERNAL_ENABLED` + `external_provider` por agendamento) — decisão
  registrada na analysis/plano (V-03) para mitigar SSRF e exfiltração.
- O exemplo de agendamento "Teste a cada 5 minutos" (id `63ef7464`) foi
  criado sem acesso externo.
- O Product Owner deseja poder acessar sites da internet nos agendamentos,
  gerenciando ele mesmo a lista de sites permitidos (cadastro), em vez de
  depender de lista fixa no código.

## Observações para a triagem

- A solicitação é uma mudança de specification: amplia o modelo de acesso
  externo atual (de registro fechado em código para allowlist gerenciada).
- Não foi definido se o cadastro é de URLs completas, domínios ou padrões;
  nem se o agendamento escolhe o site ou se qualquer site permitido pode ser
  usado; nem detalhes de SSRF (IPs privados), autenticação em sites, ou
  limites (tamnhao de página, formato JSON vs HTML).
- Questões em aberto serão formalizadas na specification (QO-008 em diante).
