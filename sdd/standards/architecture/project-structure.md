# Arquitetura e Estrutura do Projeto

Este documento define a arquitetura padrão, as responsabilidades das camadas, as regras de dependência e os princípios arquiteturais obrigatórios para projetos Java 21+ utilizando Spring Boot.

---

## 1. Plataforma

### Linguagem

- Java 21 ou superior

### Framework

- Spring Boot 4+
- Spring MVC
- Spring Data
- Spring Validation
- Spring Actuator

### Build

- Maven

### Persistência Sql

- JPA/Hibernate
- PostgreSQL (preferencial)
- Flyway para versionamento do 

### Persistência NoSql

- MongoDB
- MongoDB Driver / Repository
- Migrations para versionamento de schema, índices e dados

---

## 2. Princípios Arquiteturais

A arquitetura deve seguir os princípios:

- SOLID
- Clean Code
- Separation of Concerns
- Dependency Inversion
- Composition over Inheritance
- Domain Driven Design (quando aplicável)
- Fail Fast
- Imutabilidade sempre que possível

---

## 3. Arquitetura

O projeto utiliza uma arquitetura em camadas (Layered Architecture).

```
Cliente
    │
    ▼
Controller
    │
    ▼
Service
    │
    ▼
Repository
    │
    ▼
Banco de Dados
```

O fluxo sempre deve ocorrer nesta direção.

Uma camada nunca deve acessar outra "pulando" níveis.

Exemplos proibidos:

```
Controller → Repository
```

```
Controller → EntityManager
```

```
Controller → JDBC
```

```
Service → HTTP Request
```

---

## 4. Organização de Pacotes

Padrão oficial do projeto: **Feature-First com camadas internas**.

Cada domínio funcional (ex.: oferta, experimento) deve agrupar seus artefatos técnicos em um pacote de feature.

Componentes transversais permanecem em pacotes compartilhados no nível raiz.

```
src/main/java
└── com.company.project

    ├── config
    ├── exception
    ├── telemetry
    ├── security
    ├── util
    └── feature
         ├── oferta
         │    ├── controller
         │    ├── service
         │    ├── repository
         │    ├── domain
         │    │    ├── entity
         │    │    ├── valueobject
         │    │    ├── enums
         │    │    └── event
         │    ├── dto
         │    │    ├── request
         │    │    └── response
         │    ├── mapper
         │    ├── validation
         │    └── integration
         └── experimento
              ├── controller
              ├── service
              ├── repository
              ├── domain
              ├── dto
              │    ├── request
              │    └── response
              ├── mapper
              ├── validation
              └── integration
```

A organização deve permanecer consistente entre todos os projetos.

Regras complementares:

- não criar `controller`, `service`, `repository` no nível raiz do módulo;
- novas capacidades devem nascer dentro de `feature/<nome-da-feature>`;
- código compartilhado entre features deve ficar em pacotes transversais (ex.: `config`, `exception`, `telemetry`) ou em módulo comum dedicado quando houver maturidade para extracao.

---

## 5. Responsabilidade das Camadas

### Controller

Responsável apenas por:

- receber requisições;
- validar entrada;
- chamar Services;
- devolver Responses.

Não deve conter:

- regras de negócio;
- acesso ao banco;
- chamadas HTTP;
- cálculos.

---

### Service

Responsável por:

- regras de negócio;
- orquestração;
- transações;
- integração entre componentes.

Não deve conhecer detalhes de HTTP.

---

### Repository

Responsável apenas pelo acesso aos dados.

Não deve conter:

- regras de negócio;
- validações;
- chamadas externas.

---

### Domain

Contém:

- entidades;
- value objects;
- enums;
- eventos;
- regras de domínio.

Deve possuir o mínimo possível de dependências externas.

---

### Integration

Responsável por comunicação com:

- APIs REST;
- SOAP;
- Kafka;
- RabbitMQ;
- Redis;
- serviços externos.

Toda integração externa deve estar isolada nesta camada.

---

## 6. DTOs

Toda comunicação externa deve utilizar DTOs.

Nunca retornar entidades JPA diretamente.

Sempre utilizar:

```
Request DTO

↓

Service

↓

Response DTO
```

Preferir `record`.

---

## 7. Entidades

As entidades representam o domínio.

Devem conter:

- comportamento;
- invariantes;
- regras do domínio.

Evitar entidades anêmicas quando possível.

Nunca utilizar entidades como objetos de transporte.

---

## 8. Regras de Dependência

Dependências entre camadas ou fronteiras arquiteturais devem depender de abstrações quando houver um contrato que precise permanecer estável independentemente da implementação, ou quando houver variação/substituição de implementação prevista. Nesses casos, consumidores devem receber o contrato por injeção de construtor, e não depender da classe concreta.

Services consumidos por outras camadas ou features devem expor uma interface quando esse contrato precisar ser independente da implementação ou houver implementações alternativas previstas. Não criar interfaces automaticamente, uma por classe, apenas para permitir mocks ou espelhar a implementação; sem uma fronteira de variação ou contrato independente, a classe concreta pode ser injetada.

### Permitido

```
Controller
    ↓
Service
    ↓
Repository
```

```
Service
    ↓
Integration
```

```
Service
    ↓
Mapper
```

---

### Proibido

```
Repository
    ↓
Controller
```

```
Repository
    ↓
Service
```

```
Controller
    ↓
Repository
```

```
Entity
    ↓
Controller
```

```
Entity
    ↓
DTO
```

---

## 9. Injeção de Dependências

Utilizar exclusivamente injeção por construtor.

Exemplo:

```java
@Service
public class CustomerService {

    private final CustomerRepository repository;

    public CustomerService(CustomerRepository repository) {
        this.repository = repository;
    }

}
```

Nunca utilizar:

```java
@Autowired
private CustomerRepository repository;
```

---

## 10. Transações

Transações pertencem à camada Service.

Nunca utilizar:

```
@Transactional
```

na camada Controller.

---

## 11. Integrações Externas

Toda chamada externa deve possuir:

- timeout;
- retry (quando apropriado);
- circuit breaker (quando necessário);
- logs;
- observabilidade.

Jamais espalhar chamadas HTTP pelo projeto.

---

## 12. Tratamento de Exceções

Utilizar:

```
@ControllerAdvice
```

como ponto central de tratamento.

Nunca capturar exceções apenas para imprimir stack trace.

---

## 13. Observabilidade

Toda aplicação deve possuir:

- OpenTelemetry;
- Micrometer;
- Prometheus;
- Health Checks;
- CorrelationId;
- TraceId;
- Logs estruturados.

---

## 14. Virtual Threads

Sempre utilizar Virtual Threads para operações bloqueantes de I/O.

Exemplos:

- banco de dados;
- HTTP;
- RabbitMQ;
- Kafka;
- Redis.

Evitar programação reativa quando o fluxo não exigir streaming.

---

## 15. Segurança

Toda API deve utilizar:

- Spring Security;
- autenticação centralizada;
- validação de entrada;
- proteção contra exposição de informações sensíveis.

Nunca retornar stack traces ao cliente.

---

## 16. Testes

Toda funcionalidade deve possuir:

- testes unitários;
- testes de integração quando necessário.

Controllers devem ser testados separadamente dos Services.

---

## 17. Convenções Gerais

Sempre:

- utilizar Java 21+;
- utilizar `record` para DTOs;
- utilizar Virtual Threads para I/O;
- utilizar injeção por construtor;
- utilizar imutabilidade;
- manter métodos pequenos;
- escrever código de fácil leitura;
- seguir responsabilidade única;
- evitar duplicação de código.
- evitar classes com mais de 300 linhas. neste cenário quebrar com base no domínio.
- as features não devem fazer integrações entre sí.

---

## 18. Regras para o GitHub Copilot

Ao gerar código Java, siga obrigatoriamente estas diretrizes:

- Organize o projeto conforme a estrutura de pacotes definida.
- Nunca coloque regras de negócio em Controllers.
- Nunca acesse o banco diretamente a partir dos Controllers.
- Utilize Services para orquestração das regras de negócio.
- Utilize Repositories apenas para persistência.
- Utilize `record` para DTOs.
- Utilize injeção por construtor.
- Nunca utilize `@Autowired` em atributos.
- Nunca exponha entidades JPA nas APIs.
- Utilize Virtual Threads para chamadas bloqueantes.
- Centralize integrações externas na camada `integration`.
- Centralize tratamento de erros em `@ControllerAdvice`.
- Gere código simples, desacoplado, testável e alinhado aos princípios SOLID.
