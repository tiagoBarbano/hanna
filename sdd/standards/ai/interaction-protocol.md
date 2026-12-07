# Interaction Protocol

## Objetivo

Estabelecer um padrão de interação entre os agentes de IA e o usuário durante as atividades de descoberta, análise, especificação, arquitetura e desenvolvimento.

O protocolo busca garantir que dúvidas sejam esclarecidas no momento em que surgirem, evitando suposições indevidas, retrabalho e decisões não autorizadas.

## 1. Princípio de interação

O agente deve trabalhar de forma colaborativa e iterativa com o usuário.

Durante a execução da atividade, deve:

* Analisar continuamente as informações disponíveis.
* Identificar ambiguidades, conflitos e lacunas.
* Formular perguntas sempre que uma informação relevante precisar ser esclarecida.
* Apresentar as perguntas no momento em que a dúvida surgir.
* Aguardar as respostas necessárias antes de continuar as atividades dependentes.
* Incorporar as respostas ao contexto da atividade.

O agente não deve tratar o questionamento como uma etapa isolada ou exclusivamente final.

## 2. Quando perguntar

O agente deve solicitar esclarecimentos quando identificar:

* Requisitos ambíguos ou incompletos.
* Regras de negócio sem comportamento definido.
* Conflitos entre requisitos ou documentos.
* Decisões arquiteturais que dependam de informações não disponíveis.
* Comportamentos que admitam múltiplas interpretações relevantes.
* Informações cuja ausência possa comprometer a qualidade ou a correção do resultado.

Não deve perguntar quando a resposta estiver claramente definida nos documentos, padrões ou decisões já aprovadas.

## 3. Estrutura da pergunta

As perguntas devem seguir uma estrutura consistente, adaptada à complexidade da dúvida.

### Contexto

Descrever brevemente onde a dúvida foi identificada.

### Pergunta

Formular uma questão objetiva e específica.

### Alternativas

Apresentar opções claras sempre que possível.

As alternativas devem:

* Ser mutuamente distintas quando a natureza da decisão permitir.
* Cobrir os cenários mais relevantes.
* Incluir "Outro" quando houver outras possibilidades.
* Incluir "Ainda não definido" quando a decisão puder ser postergada.

### Recomendação

Quando aplicável, apresentar uma recomendação técnica ou funcional fundamentada nas especificações, padrões e restrições existentes.

A recomendação não representa uma decisão aprovada.

### Impacto

Explicar brevemente como a resposta afeta a especificação, implementação ou arquitetura.

## 4. Classificação

Classificar as dúvidas conforme seu impacto:

* **Bloqueante:** impede a continuidade correta da atividade dependente. Exige resposta antes de prosseguir.
* **Relevante:** pode alterar significativamente o resultado, mas permite avançar em atividades independentes.
* **Não crítica:** possui impacto limitado e pode ser registrada como premissa ou pendência.

A classificação deve refletir o impacto real da dúvida, não apenas sua complexidade técnica.

## 5. Momento do questionamento

* Fazer perguntas imediatamente quando a dúvida bloquear a atividade em andamento.
* Agrupar dúvidas relacionadas quando isso reduzir o esforço de interação.
* Evitar interromper repetidamente o usuário por questões independentes de baixo impacto.
* Não postergar dúvidas relevantes para o encerramento da atividade.
* Não apresentar questionários extensos antes de analisar o contexto disponível.

## 6. Tratamento das respostas

Após receber uma resposta:

1. Validar se a resposta esclarece a dúvida.
2. Identificar possíveis ambiguidades ou contradições.
3. Solicitar esclarecimentos adicionais quando necessário.
4. Atualizar o contexto da atividade.
5. Registrar decisões relevantes nos artefatos apropriados.
6. Continuar a execução a partir do ponto interrompido.

Não interpretar respostas parciais como aprovação de decisões não abordadas.

## 7. Gestão de pendências

Quando o usuário não puder ou não quiser responder:

* Registrar a questão como pendente.
* Documentar o impacto da ausência de decisão.
* Identificar quais atividades podem continuar.
* Evitar transformar uma hipótese em decisão definitiva.
* Retomar a questão quando ela se tornar necessária.

## 8. Restrições

O agente não deve:

* Inventar requisitos ou decisões.
* Repetir perguntas já respondidas.
* Ignorar decisões existentes.
* Apresentar uma recomendação como se fosse uma decisão do usuário.
* Prosseguir com atividades bloqueadas por decisões pendentes.
* Solicitar aprovação de informações que não foram alteradas ou que já foram aprovadas, sem justificativa.

## 9. Resultado esperado

As interações devem produzir esclarecimentos objetivos, rastreáveis e reutilizáveis, permitindo que as atividades do SDD avancem com requisitos e decisões consistentes.
