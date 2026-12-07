# Padrões Arquiteturais de Mensageria

Este documento descreve padrões arquiteturais relacionados à mensageria assíncrona (RabbitMQ e Redis Pub/Sub). Aplica-se a publicadores, consumidores/assinantes e operações de mensageria do projeto.

Os termos **DEVE**, **NÃO DEVE** e **PODE** indicam requisitos, proibições e opções, respectivamente.

---

## 1. Transactional Outbox (RabbitMQ)

- Publicação consistente com transação local.

## 2. Inbox / Idempotent Consumer

- Deduplicação e processamento seguro de mensagens repetidas.

## 3. Saga

- Coordenação de operações distribuídas com estados e compensações explícitos.
- RabbitMQ e Redis Pub/Sub não fornecem atomicidade distribuída entre consumidores/assinantes.

## 4. CQRS (Redis Pub/Sub)

- Pub/Sub é adequado para atualizar read models de forma assíncrona.
- Garantir idempotência e ordenação quando necessário.

## 5. Event Sourcing

- Não assumir que uma fila RabbitMQ ou um canal Pub/Sub é um log permanente.
- Se replay histórico for requisito, definir armazenamento e retenção adequados, como RabbitMQ Streams, Redis Streams ou um event store.

## 6. Request/Reply

- Usar somente quando necessário e com timeout, correlação e ciclo de vida da fila/canal de resposta definidos.
