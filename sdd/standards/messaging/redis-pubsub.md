# Padrão de Mensageria com Redis Pub/Sub

Este documento define os padrões obrigatórios para comunicação assíncrona usando Redis Pub/Sub. Aplica-se a publicadores, assinantes, canais e operações de mensageria do projeto.

O objetivo é garantir comunicação confiável, evolução segura dos contratos, isolamento entre domínios e operação observável. Os termos **DEVE**, **NÃO DEVE** e **PODE** indicam requisitos, proibições e opções, respectivamente.

---

## 1. Princípios

Toda integração via Redis Pub/Sub DEVE:

- definir claramente quem pública e quem assina cada canal;
- usar canais nomeados com convenção consistente e versionada;
- tolerar entrega duplicada e falhas temporárias de conexão;
- definir política finita de retry e tratamento de mensagens não processáveis;
- documentar o contrato, a topologia, a ordenação esperada e os requisitos operacionais;
- proteger credenciais e dados sensíveis.

Redis Pub/Sub oferece entrega **best-effort** sem garantias de entrega. Mensagens perdidas para assinantes desconectados ou com fila cheia são esperadas. **Redis Pub/Sub NÃO é um sistema de filas**; não oferece persistência, retry automático, dead-letter ou confirmação de consumo. Para requisitos de entrega confiável, considerar Redis Streams ou outro mecanismo adequado.

---

## 2. Topologia e nomenclatura

### Canais e padrões

- Publicadores DEVEM publicar em **canais** nomeados, nunca em canais genéricos ou sem versionamento.
- A aplicação DEVE declarar ou provisionar canais de forma reproduzível e idempotente quando aplicável.
- Fluxos de produção DEVEM usar canais com convenção de nomes clara e versionada.
- Canais com padrões (`*`, `#`) DEVEM ser usados com cautela e documentados; assinantes podem receber mensagens não destinadas a seu domínio.
- Cada assinante que precisa receber sua própria cópia de uma mensagem DEVE ter sua própria assinatura. Múltiplos assinantes no mesmo canal competem por mensagens (modelo pub/sub clássico).
- Canais DEVEM ser explícitos e versionados junto com a aplicação.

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
```

Ambientes DEVEM ser isolados por instância Redis ou prefixo de canal, não por sufixos de ambiente nos nomes. Canais DEVEM ser documentados no catálogo de mensageria do projeto.

### Tipos de assinatura

- Assinaturas regulares DEVEM ser usadas para comunicação em tempo real e notificações.
- Assinaturas com padrões (`PSUBSCRIBE`) DEVEM ser usadas somente quando necessário e com documentação clara do escopo.
- Redis Streams DEVEM ser considerados quando o caso de uso exigir retenção, replay, consumo persistente ou entrega garantida; não devem ser usados como substituto automático de Pub/Sub para notificações em tempo real.
- TTL e limites de memória DEVEM ser definidos conforme o requisito de negócio e capacidade operacional. Não configurar descarte silencioso de mensagens críticas sem procedimento documentado.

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

Metadados de transporte, como `content_type`, `message_id`, `correlation_id`, `type`, `timestamp`, DEVEM ser preenchidos coerentemente com o envelope quando aplicável. Identificadores de tracing DEVEM ser propagados em headers compatíveis com OpenTelemetry/W3C Trace Context. Não duplicar payload de domínio em headers.

### Evolução do contrato

- Campos novos DEVEM ser opcionais ou ter valor padrão compatível com consumidores existentes.
- Consumidores DEVEM ignorar campos desconhecidos.
- Campos existentes NÃO DEVEM mudar de tipo, significado ou unidade.
- Campos obrigatórios NÃO DEVEM ser removidos ou renomeados dentro da mesma versão.
- Payloads DEVEM ser validados na fronteira do consumidor.
- Mensagens inválidas DEVEM ser rejeitadas e descartadas; Pub/Sub não oferece DLQ nativa.

Schemas DEVEM ser mantidos junto à documentação do evento e validados em testes de contrato. JSON Schema PODE ser usado para validação; Redis não valida automaticamente o conteúdo das mensagens.

---

## 4. Publicação confiável

- Publicadores DEVEM tratar conexões perdidas, timeouts e erros de publicação como falha potencial e aplicar retry com backoff limitado e jitter.
- Publicações DEVEM ser validadas antes do envio; mensagens inválidas NÃO DEVEM ser publicadas.
- Publicadores DEVEM tratar perda de conexão, timeout e erro de publicação como resultado potencialmente duplicado e publicar novamente com o mesmo identificador de mensagem.
- Canais não DEVEM ser compartilhados concorrentemente sem suporte explícito da biblioteca cliente; conexões e canais DEVEM ser reutilizados conforme as recomendações do cliente usado.
- A aplicação DEVE recuperar conexões após falhas, com backoff limitado e jitter. A estratégia não deve criar loops agressivos nem mascarar falha persistente.

### Limitações de entrega

- Redis Pub/Sub **NÃO garante** que mensagens sejam entregues a assinantes desconectados.
- Redis Pub/Sub **NÃO oferece** confirmação de entrega ao publicador.
- Redis Pub/Sub **NÃO oferece** fila de dead-letter ou retry automático.
- Para requisitos de entrega confiável, usar Redis Streams ou outro mecanismo adequado.

---

## 5. Assinatura, consumo e concorrência

- Assinantes DEVEM usar conexão dedicada ou pool de conexões para Pub/Sub. Não compartilhar a mesma conexão Pub/Sub com operações que exigem resposta (como GET, SET) sem suporte explícito do cliente.
- Uma mensagem NÃO DEVE ser confirmada antes da persistência do resultado de negócio quando aplicável.
- Falhas transitórias DEVEM seguir a política de retry definida para o canal. Falhas permanentes ou mensagens inválidas DEVEM ser descartadas sem requeue; Pub/Sub não oferece mecanismo de requeue.
- Assinantes DEVEM definir `batchSize` finito, dimensionado de acordo com o tempo de processamento, memória e paralelismo. Não usar processamento ilimitado por padrão.
- Paralelismo e número de assinantes DEVEM respeitar os limites do serviço downstream e do broker.
- A ordem de entrega só é preservada sob condições específicas. Concorrência, redelivery e múltiplos assinantes podem alterar a ordem de conclusão. Se a ordem por entidade for requisito, definir uma estratégia explícita, como serializar o processamento por chave.
- Mensagens não devem ser usadas para RPC síncrono como padrão. Quando inevitável, definir timeout, correlação e comportamento em caso de resposta tardia.

---

## 6. Retry e descarte

### Retry

Todo assinante DEVE documentar quais falhas são transitórias e quais são permanentes.

- Retry DEVE ter limite de tentativas, intervalo crescente e jitter.
- A configuração inicial recomendada é até **3 tentativas adicionais**, com atrasos aproximados de **1 s, 5 s e 30 s**; o serviço PODE ajustar esses valores com base no SLA e na natureza da falha.
- Retries DEVEM ocorrer por meio de um canal de retry ou de mecanismo equivalente aprovado.
- O contador de tentativas DEVE ser preservado e limitado. Após o limite, a mensagem DEVE ser descartada ou encaminhada para armazenamento de diagnóstico.
- Não usar requeue imediato como estratégia de retry.

### Descarte e diagnóstico

- Pub/Sub **NÃO oferece DLQ nativa**. Mensagens não processáveis DEVEM ser registradas em sistema de diagnóstico externo (log, banco de dados, arquivo).
- O comportamento de descarte DEVE ser configurado de forma operacionalmente gerenciável, com procedimento documentado de análise e correção.
- Mensagens descartadas DEVEM gerar alerta e ter procedimento documentado de análise, correção e replay quando aplicável. Replay precisa ser controlado e idempotente.
- Mensagens não DEVEM ser removidas ou reenfileiradas manualmente sem registro da ação e autorização operacional.

---

## 7. Idempotência e consistência

Todo assinante DEVE ser idempotente. Como Redis Pub/Sub pode entregar uma mensagem mais de uma vez, o identificador estável do evento deve ser usado para deduplicação.

- A deduplicação DEVE ser atômica em relação aos efeitos de negócio, preferencialmente na mesma transação de banco de dados.
- A retenção dos registros de idempotência DEVE cobrir a janela máxima de redelivery e replay esperada.
- Cache isolado e volátil NÃO DEVE ser a única proteção contra duplicação de operações críticas.
- Assinantes DEVEM distinguir falhas ocorridas antes e depois de efeitos externos não transacionais e documentar como a repetição será tratada.

---

## 8. Observabilidade e operação

### Métricas e alertas

Monitorar por canal e instância Redis, conforme suporte do broker:

- taxa de publicação e erros de publicação;
- taxa de assinatura e tempo de processamento;
- assinantes conectados por canal;
- erros de conexão e reconexões;
- uso de memória, conexões e estado do cluster;
- mensagens descartadas e não processadas.

Alertas DEVEM considerar erros de publicação, ausência inesperada de assinantes, reconexões frequentes, uso de memória acima do esperado e mensagens descartadas.

### Logs e tracing

- Logs DEVEM incluir `messageId`, `correlationId`, tipo do evento e identificador do assinante, quando disponíveis.
- Propagar contexto de tracing em headers e instrumentar publicação e assinatura com OpenTelemetry quando suportado.
- Não registrar payloads completos por padrão. Dados pessoais, credenciais e segredos nunca devem ser incluídos em logs ou mensagens sem necessidade e proteção aprovadas.
- Erros DEVEM permitir distinguir falha de negócio, falha transitória, mensagem inválida e indisponibilidade do broker.

### Capacidade e disponibilidade

- Dimensionar memória, número de conexões, assinantes e capacidade de processamento para o volume esperado e picos documentados.
- Aplicar políticas de TTL, limites de tamanho e overflow de modo explícito e alinhado ao impacto de descarte.
- Atualizações de topologia e broker DEVEM ser planejadas, revisadas e testadas antes de produção.
- Aplicações DEVEM expor estado de readiness que leve em conta dependências necessárias para seu funcionamento, sem criar reinícios em cascata durante indisponibilidade temporária do broker.

---

## 9. Segurança

- Cada aplicação DEVE usar usuário próprio, com permissões mínimas e comandos necessários.
- Não usar o usuário `default` ou credenciais padrão em aplicações ou acessos remotos.
- Ambientes e domínios com requisitos de isolamento DEVEM usar instâncias Redis distintas ou ACLs separadas; ACLs não substituem controles de autorização.
- Conexões entre aplicação e broker DEVEM usar TLS em ambientes compartilhados ou de produção.
- Credenciais DEVEM ser obtidas de secret manager ou mecanismo seguro equivalente; nunca devem ser armazenadas no código, logs ou mensagens.
- Payloads DEVEM conter somente os dados necessários ao assinante. Dados sensíveis devem ser minimizados e protegidos conforme a classificação de dados do projeto.
- Comandos administrativos DEVEM ser restritos à rede e aos operadores autorizados.

---

---

### Referências

- Testes de mensageria: [messaging-testing.md](../testing/messaging-testing.md)
- Padrões arquiteturais de mensageria: [messaging-patterns.md](../architecture/messaging-patterns.md)
- Checklist de qualidade de mensageria: [messaging-checklist.md](../quality/messaging-checklist.md)
