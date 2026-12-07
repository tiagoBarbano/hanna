# Checklist de Qualidade de Mensageria

Este documento define o checklist de qualidade para fluxos de mensageria assíncrona (RabbitMQ e Redis Pub/Sub) antes de liberar em produção.

---

## 1. RabbitMQ

- [ ] Exchange, fila, tipo, bindings e routing keys documentados;
- [ ] Topologia durável, reproduzível e idempotente;
- [ ] Contrato com identificador, tipo versionado, origem, timestamp e schema documentado;
- [ ] Publisher confirms e detecção de mensagens não roteadas;
- [ ] Persistência de mensagens que precisam sobreviver a reinício;
- [ ] Consumidor confirma somente após processamento durável;
- [ ] Idempotência cobre redelivery e replay;
- [ ] Prefetch, concorrência e limites de capacidade definidos;
- [ ] Retry limitado e sem requeue imediato;
- [ ] DLX/DLQ e procedimento de replay configurados e testados;
- [ ] Métricas, logs, tracing e alertas atendem ao SLA;
- [ ] Permissões, vhost, TLS e gestão de segredos;
- [ ] Testes unitários, de integração e de contrato passando;
- [ ] Outbox ou mecanismo equivalente avaliado;
- [ ] Requisitos de ordenação, retenção e recuperação documentados.

## 2. Redis Pub/Sub

- [ ] Canal, tipo de assinatura e padrão documentados;
- [ ] Topologia reproduzível e provisionada de forma idempotente;
- [ ] Contrato com identificador, tipo versionado, origem, timestamp e schema documentado;
- [ ] Publicador valida mensagens antes do envio e trata erros de publicação;
- [ ] Mensagens que precisam sobreviver a reinício usam Redis Streams ou mecanismo equivalente;
- [ ] Assinante confirma somente após processamento durável;
- [ ] Idempotência cobre redelivery e replay;
- [ ] Processamento limitado e sem consumo ilimitado por padrão;
- [ ] Retry limitado e sem requeue imediato;
- [ ] Descarte e procedimento de diagnóstico configurados e testados;
- [ ] Métricas, logs, tracing e alertas atendem ao SLA;
- [ ] Permissões, TLS e gestão de segredos;
- [ ] Testes unitários, de integração e de contrato passando;
- [ ] Requisitos de ordenação, retenção e recuperação documentados;
- [ ] Limitações de entrega do Pub/Sub avaliadas e documentadas.
