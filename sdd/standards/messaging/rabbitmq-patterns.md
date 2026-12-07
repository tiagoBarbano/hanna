# Padrão de Mensageria com RabbitMQ

Este documento define os padrões obrigatórios para comunicação assíncrona usando RabbitMQ. Aplica-se a produtores, consumidores, topologias e operações de mensageria do projeto.

O objetivo é garantir entrega confiável, evolução segura dos contratos, isolamento entre serviços e operação observável. Os termos **DEVE**, **NÃO DEVE** e **PODE** indicam requisitos, proibições e opções, respectivamente.

---

## 1. Princípios

Toda integração via RabbitMQ DEVE:

- definir claramente quem pública e quem consome cada mensagem;
- usar exchanges e filas duráveis para fluxos de produção;
- tolerar entrega duplicada e falhas temporárias;
- definir política finita de retry e tratamento de mensagens não processáveis;
- documentar o contrato, a topologia, a ordenação esperada e os requisitos operacionais;
- proteger credenciais e dados sensíveis.

RabbitMQ fornece entrega **at-least-once** quando combinado com confirmações do produtor, mensagens persistentes e acknowledgements do consumidor. Isso pode gerar duplicatas. **Exactly-once não é garantido pelo broker**; efeitos de negócio devem ser idempotentes.

---

## 2. Topologia e nomenclatura

### Exchanges, filas e bindings

- Produtores DEVEM publicar em uma **exchange**, nunca diretamente em uma fila por meio da exchange default.
- A aplicação DEVE declarar ou provisionar exchanges, filas e bindings de forma reproduzível e idempotente.
- Fluxos de produção DEVEM usar exchanges e filas duráveis.
- Filas temporárias, exclusivas ou auto-delete SÓ DEVEM ser usadas para casos efêmeros, como respostas de RPC de curta duração.
- Exchanges do tipo `topic` DEVEM ser usadas para roteamento por padrões; `direct`, para roteamento exato; `fanout`, para broadcast. `headers` SÓ DEVE ser usado quando routing keys não forem apropriadas.
- Cada consumidor que precisa receber sua própria cópia de uma mensagem DEVE ter sua própria fila. Múltiplos consumidores na mesma fila competem por mensagens.
- Bindings DEVEM ser explícitos e versionados junto com a aplicação.

### Convenção de nomes

Usar nomes em minúsculas, separados por ponto, sem nomes de ambiente:

```text
<dominio>.<tipo>
<dominio>.<evento>.v<versao>
<servico>.<evento>.v<versao>
```

Exemplos:

```text
orders.events
orders.order.created.v1
billing.process-order-created.v1
billing.process-order-created.v1.dlq
```

Ambientes DEVEM ser isolados por vhost ou instância, não por sufixos de ambiente nos nomes. Exchanges, filas, routing keys e bindings DEVEM ser documentados no catálogo de mensageria do projeto.

### Tipos de fila

- Filas de produção DEVEM usar **quorum queues** como padrão para alta disponibilidade e replicação.
- Filas classic SÓ PODEM ser usadas com justificativa documentada e aprovação operacional.
- Streams DEVEM ser considerados quando o caso de uso exigir retenção longa, replay ou leitura independente por offsets; não devem ser usados como substituto automático de filas de trabalho.
- TTL, limite de tamanho e política de overflow DEVEM ser definidos conforme o requisito de negócio e capacidade operacional. Não configurar descarte silencioso de mensagens críticas.

---

## 3. Contrato e modelagem de mensagens

### Nome e versão

O tipo do evento DEVE ser explícito e estável, com versão:

```text
order.created.v1
order.payment.succeeded.v1
customer.address.updated.v1
```

Uma mudança incompatível exige uma nova versão do contrato. Consumidores e produtores DEVEM suportar uma estratégia de migração documentada, evitando mudanças coordenadas e indiscriminadas em todos os serviços.

### Envelope

Mensagens de evento DEVEM usar JSON UTF-8 e incluir um envelope consistente:

```json
{
  "id": "uuid",
  "type": "order.created.v1",
  "source": "orders",
  "time": "2026-01-15T10:30:00Z",
  "correlationId": "uuid",
  "data": {
    "orderId": "12345",
    "customerId": "67890"
  }
}
```

Campos obrigatórios:

| Campo | Descrição |
|---|---|
| `id` | Identificador único e estável da mensagem/evento |
| `type` | Tipo e versão do contrato |
| `source` | Serviço ou contexto que originou o evento |
| `time` | Instante de criação em formato RFC 3339/ISO 8601 UTC |
| `data` | Conteúdo específico do domínio |

`correlationId` DEVE ser propagado quando a mensagem fizer parte de uma operação distribuída. `causationId` DEVE ser incluído quando for necessário identificar a mensagem que causou o evento atual.

Metadados de transporte, como `content_type`, `message_id`, `correlation_id`, `type`, `timestamp` e `delivery_mode`, DEVEM ser preenchidos coerentemente com o envelope quando aplicável. Identificadores de tracing DEVEM ser propagados em headers compatíveis com OpenTelemetry/W3C Trace Context. Não duplicar payload de domínio em headers.

### Evolução do contrato

- Campos novos DEVEM ser opcionais ou ter valor padrão compatível com consumidores existentes.
- Consumidores DEVEM ignorar campos desconhecidos.
- Campos existentes NÃO DEVEM mudar de tipo, significado ou unidade.
- Campos obrigatórios NÃO DEVEM ser removidos ou renomeados dentro da mesma versão.
- Payloads DEVEM ser validados na fronteira do consumidor.
- Mensagens inválidas DEVEM ser rejeitadas e encaminhadas para dead-letter; não devem gerar ciclos de retry.

Schemas DEVEM ser mantidos junto à documentação do evento e validados em testes de contrato. JSON Schema PODE ser usado para validação; RabbitMQ não valida automaticamente o conteúdo das mensagens.

---

## 4. Publicação confiável

- Produtores DEVEM habilitar **publisher confirms** e tratar explicitamente confirmações negativas e retornos.
- Publicações destinadas a filas DEVEM usar `mandatory` ou mecanismo equivalente para detectar mensagens não roteadas. Mensagens retornadas DEVEM gerar erro observável e tratamento explícito; não podem ser descartadas silenciosamente.
- Mensagens que não podem ser reconstruídas a partir da fonte de dados DEVEM ser persistentes (`delivery_mode=2`).
- Produtores DEVEM tratar perda de conexão, timeout e confirmação incerta como resultado potencialmente duplicado e publicar novamente com o mesmo identificador de mensagem.
- Canais não DEVEM ser compartilhados concorrentemente sem suporte explícito da biblioteca cliente; conexões e canais DEVEM ser reutilizados conforme as recomendações do cliente usado.
- A aplicação DEVE recuperar conexões e canais após falhas, com backoff limitado e jitter. A estratégia não deve criar loops agressivos nem mascarar falha persistente.

### Transactional Outbox

Quando uma transação de negócio no banco de dados também exigir publicação de mensagem, DEVE ser usado o padrão **Transactional Outbox** ou mecanismo equivalente que assegure consistência entre a gravação do estado e a intenção de publicar.

O relay da outbox DEVE tolerar publicação repetida, usar publisher confirms e marcar o registro como publicado somente após confirmação. Consumidores continuam responsáveis por idempotência.

---

## 5. Consumo, acknowledgements e concorrência

- Consumidores DEVEM usar acknowledgement manual para confirmar mensagens somente depois que o processamento e os efeitos duráveis necessários forem concluídos.
- Uma mensagem NÃO DEVE ser confirmada antes da persistência do resultado de negócio.
- Falhas transitórias DEVEM seguir a política de retry definida para a fila. Falhas permanentes ou mensagens inválidas DEVEM ser rejeitadas sem requeue e enviadas à dead-letter queue.
- Evitar `requeue=true` em ciclos imediatos: isso pode causar consumo contínuo da mesma mensagem e prejudicar outras mensagens da fila.
- Consumidores DEVEM definir `prefetch` finito, dimensionado de acordo com o tempo de processamento, memória e paralelismo. Não usar prefetch ilimitado por padrão.
- Paralelismo e número de consumidores DEVEM respeitar os limites do serviço downstream e do broker.
- A ordem de entrega só é preservada sob condições específicas. Concorrência, redelivery e múltiplos consumidores podem alterar a ordem de conclusão. Se a ordem por entidade for requisito, definir uma estratégia explícita, como particionar por chave em filas dedicadas ou serializar o processamento por chave.
- Mensagens não devem ser usadas para RPC síncrono como padrão. Quando inevitável, definir timeout, correlação, fila de resposta temporária e comportamento em caso de resposta tardia.

---

## 6. Retry e dead-letter

### Retry

Todo consumidor DEVE documentar quais falhas são transitórias e quais são permanentes.

- Retry DEVE ter limite de tentativas, intervalo crescente e jitter.
- A configuração inicial recomendada é até **3 tentativas adicionais**, com atrasos aproximados de **1 s, 5 s e 30 s**; o serviço PODE ajustar esses valores com base no SLA e na natureza da falha.
- Retries DEVEM ocorrer por meio de filas de retry com TTL e dead-letter routing de volta à fila de origem, ou de mecanismo equivalente aprovado.
- O contador de tentativas DEVE ser preservado e limitado. Após o limite, a mensagem DEVE ser encaminhada à DLQ.
- Não usar `nack/reject` com requeue imediato como estratégia de retry.
- O plugin de delayed message exchange PODE ser usado somente se estiver instalado, suportado e aprovado para o ambiente.

### Dead-letter queue (DLQ)

- Toda fila de trabalho de produção DEVE ter dead-letter exchange (DLX) e uma DLQ durável.
- A política de dead-letter DEVE ser configurada de forma operacionalmente gerenciável, preferencialmente por policies do RabbitMQ em vez de argumentos imutáveis da fila quando aplicável.
- A DLQ DEVE preservar informações para diagnóstico, incluindo motivo de rejeição, origem e contador de tentativas.
- O comportamento de dead-lettering deve considerar as garantias do tipo de fila e da versão do RabbitMQ. Para quorum queues, configurar e validar dead-lettering com garantia **at-least-once** quando a perda de mensagens não for aceitável; o modo padrão pode não fornecer essa garantia.
- Mensagens da DLQ DEVEM gerar alerta e ter procedimento documentado de análise, correção e replay. Replay precisa ser controlado e idempotente.
- Mensagens não DEVEM ser removidas ou reenfileiradas manualmente sem registro da ação e autorização operacional.

---

## 7. Idempotência e consistência

Todo consumidor DEVE ser idempotente. Como RabbitMQ pode entregar uma mensagem mais de uma vez, o identificador estável do evento deve ser usado para deduplicação.

- A deduplicação DEVE ser atômica em relação aos efeitos de negócio, preferencialmente na mesma transação de banco de dados.
- A retenção dos registros de idempotência DEVE cobrir a janela máxima de redelivery e replay esperada.
- Cache isolado e volátil NÃO DEVE ser a única proteção contra duplicação de operações críticas.
- Consumidores DEVEM distinguir falhas ocorridas antes e depois de efeitos externos não transacionais e documentar como a repetição será tratada.

---

## 8. Observabilidade e operação

### Métricas e alertas

Monitorar por vhost, exchange e fila, conforme suporte do broker:

- taxa de publicação, confirmação, retorno e nack;
- taxa de consumo e tempo de processamento;
- mensagens prontas, não confirmadas e idade da mensagem mais antiga;
- redeliveries e mensagens encaminhadas a retry/DLQ;
- conexões, canais, consumidores e estado de nós;
- uso de memória e disco, alarmes de recursos e disponibilidade do cluster.

Alertas DEVEM considerar backlog crescente, idade acima do SLA, DLQ não vazia, ausência inesperada de consumidores, publicações não roteadas e alarmes de recursos.

### Logs e tracing

- Logs DEVEM incluir `messageId`, `correlationId`, tipo do evento e identificador do consumidor, quando disponíveis.
- Propagar contexto de tracing em headers e instrumentar publicação e consumo com OpenTelemetry quando suportado.
- Não registrar payloads completos por padrão. Dados pessoais, credenciais e segredos nunca devem ser incluídos em logs ou mensagens sem necessidade e proteção aprovadas.
- Erros DEVEM permitir distinguir falha de negócio, falha transitória, mensagem inválida e indisponibilidade do broker.

### Capacidade e disponibilidade

- Dimensionar filas, limites de disco/memória, número de réplicas e capacidade de consumidores para o volume esperado e picos documentados.
- Aplicar políticas de TTL, limites de tamanho e overflow de modo explícito e alinhado ao impacto de descarte.
- Atualizações de topologia e broker DEVEM ser planejadas, revisadas e testadas antes de produção.
- Aplicações DEVEM expor estado de readiness que leve em conta dependências necessárias para seu funcionamento, sem criar reinícios em cascata durante indisponibilidade temporária do broker.

---

## 9. Segurança

- Cada aplicação DEVE usar usuário próprio, com permissões mínimas por vhost e recursos necessários.
- Não usar o usuário `guest` em aplicações ou acessos remotos.
- Ambientes e domínios com requisitos de isolamento DEVEM usar vhosts distintos; vhosts não substituem controles de autorização.
- Conexões entre aplicação e broker DEVEM usar TLS em ambientes compartilhados ou de produção.
- Credenciais DEVEM ser obtidas de secret manager ou mecanismo seguro equivalente; nunca devem ser armazenadas no código, logs ou mensagens.
- Painel de gerenciamento e endpoints administrativos DEVEM ser restritos à rede e aos operadores autorizados.
- Payloads DEVEM conter somente os dados necessários ao consumidor. Dados sensíveis devem ser minimizados e protegidos conforme a classificação de dados do projeto.

---

---

### Referências

- Testes de mensageria: [messaging-testing.md](../testing/messaging-testing.md)
- Padrões arquiteturais de mensageria: [messaging-patterns.md](../architecture/messaging-patterns.md)
- Checklist de qualidade de mensageria: [messaging-checklist.md](../quality/messaging-checklist.md)
