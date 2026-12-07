# Testes de Mensageria

Este documento define os padrões de testes para mensageria assíncrona (RabbitMQ e Redis Pub/Sub). Aplica-se a publicadores, consumidores/assinantes e operações de mensageria do projeto.

Os termos **DEVE**, **NÃO DEVE** e **PODE** indicam requisitos, proibições e opções, respectivamente.

---

## 1. Testes unitários

- Testar lógica do produtor/consumidor (RabbitMQ) ou do publicador/assinante (Redis Pub/Sub).
- Validar o contrato de mensagens.
- Testar tratamento de falhas sem depender do broker.

## 2. Testes de integração

- Testar exchanges, filas, bindings, publisher confirms, roteamento, acknowledgement, retry e DLQ (RabbitMQ) ou canais, assinaturas, publicação, consumo, reconexão e descarte (Redis Pub/Sub) com broker real, preferencialmente via Testcontainers.

## 3. Testes de contrato

- Validar schemas e compatibilidade entre versões de publicadores e consumidores/assinantes.

## 4. Testes de resiliência

- Testar reconexão, publicação não roteada/falha, redelivery, duplicidade e indisponibilidade temporária quando o risco justificar.

## 5. Requisitos obrigatórios

- Testes DEVEM verificar que mensagens inválidas não entram em ciclos infinitos de retry.
- Testes DEVEM verificar que efeitos do consumidor/assinante não são aplicados duas vezes em redelivery.
