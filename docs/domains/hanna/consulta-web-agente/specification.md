# Specification — Consulta à internet pelo agente com aprovação por domínio

- **Run:** `consulta-web-agente`
- **Status:** rascunho (gate `specification` pendente)
- **Data:** 2026-12-10
- **Domínio:** hanna / chat
- **Relacionado:** `docs/domains/hanna/consulta-web-agente/background.md`;
  backlog em `docs/domains/hanna/backlog.md`

## 1. Contexto

O modelo local tem conhecimento limitado/desatualizado e o chat responde
apenas com o que o modelo possui. O PO pediu acesso mais permissivo à
internet e escolheu a **Opção B** (conversa de 2026-12-10): o agente
propõe a consulta, o usuário aprova o domínio pontualmente, com opção de
lembrá-lo. Toda a infraestrutura de propostas/aprovação
(`chat-que-age`), fetch externo (gateway + SSRF), extração de texto e
mitigação de prompt injection já existe e será reutilizada.

## 2. Objetivo

Permitir que a HANNA responda perguntas que exigem informação externa,
consultando sites na internet **apenas mediante aprovação humana por
domínio** (ou a partir de allowlist já aprovada pelo usuário), mantendo
inferência 100 % local e os guards de segurança vigentes.

## 3. Requisitos

### REQ-045 — Proposta de consulta externa no chat

- Quando um turno exigir informação externa que o modelo não possui
  (notícias, cotações, conteúdo de página etc.), a HANNA pode emitir uma
  proposta de ação `consultar_site` (novo tipo na lista fechada do
  `chat-que-age`), com URL(s) de destino e justificativa curta;
- a detecção reutiliza o job pós-turno existente (`chat_proposal_detect`):
  TTFT do turno não é degradado (RN-025);
- o cartão de proposta mostra o(s) URL(s) de destino e a justificativa,
  com ações "Aprovar" e "Recusar" (mesmo padrão dos cartões vigentes).

### REQ-046 — Aprovação por domínio (uma vez ou por consulta)

Dois caminhos, ambos com registro em atividades/auditoria:

1. **Consulta única:** proposta aprovada autoriza **aquele fetch
   específico** (mesmo que o site não esteja na allowlist). Recusa encerra
   sem efeito. Expiração segue o TTL de propostas vigente (24 h — QO-017);
2. **"Lembrar este domínio":** ao aprovar, o usuário pode marcar a opção
   de lembrar; o site é **cadastrado na allowlist vigente**
   (`features/external_sites`, com as validações `https://` + SSRF guard).
   Consultas futuras a sites **já na allowlist** podem ser executadas sem
   nova aprovação por consulta (default proposto — QO-020), já que o
   usuário aprovou o site.

O usuário pode remover o domínio da allowlist a qualquer momento pelo
fluxo vigente de `sites-permitidos` (corte imediato do acesso futuro).

### REQ-047 — Execução segura do fetch

- o fetch ocorre **após aprovação** (ou para allowlist, se QO-020 for
  confirmado), de forma assíncrona (varredura de propostas existente),
  pelo gateway externo vigente: SSRF guard, limites de tamanho/tempo,
  validação de `https://`;
- o conteúdo retornado entra no contexto da resposta **como DADOS entre
  delimitadores**, com o mesmo padrão de mitigação de prompt injection
  de `sites-conteudo-livre` (REQ-039/AC-055): instruções dentro do
  conteúdo são ignoradas, delimitadores do conteúdo são suprimidos;
- a resposta final ao usuário é gerada pelo **modelo local** usando o
  conteúdo trazido, citando a origem (URL);
- falha de fetch (rede, SSRF, tamanho, 4xx/5xx) é reportada no chat com
  mensagem clara e registrada em atividades — nunca derruba o worker nem
  vira efeito parcial;
- corpo de conteúdo externo **não** é gravado em propostas, registros de
  decisão nem auditoria (apenas metadados: URL, status, tamanho).

### REQ-048 — Local-first e sem egress não intencional

- inferência continua exclusivamente local (RN-024); nenhum conteúdo do
  chat sai da máquina para inference;
- nenhum egress novo além do fetch aprovado/allowlistado: sem buscador
  web na v1 (QO-022), sem telemetria, sem prefetch;
- propostas nunca contêm conteúdo externo já trazido (só URLs e
  justificativa).

## 4. Requisitos não funcionais

### RN-024 — Interpretação exclusivamente local

Detecção da intenção de consulta, parsing dos parâmetros e geração da
resposta com o conteúdo trazido: apenas pelo modelo local
(llama-server). O fetch externo é transporte de dados, não inference.

### RN-025 — Desempenho e UX do turno

- a detecção de intenção de consulta não degrada o TTFT do turno (job
  pós-turno, mesmo padrão do `chat-que-age`);
- o fetch aprovado roda assíncrono; o usuário vê progresso/resultado no
  chat via SSE + mensagem persistida;
- múltiplos fetches numa proposta: limite proposto de 3 URLs por proposta
  (QO-021) para boundar tempo e tamanho.

## 5. Critérios de aceitação

### AC-060

Dado um turno cuja resposta exigiria informação externa, quando o turno
termina, então aparece um cartão de proposta `consultar_site` com URL(s)
e justificativa; após "Aprovar" (sem lembrar), o fetch executa, a
resposta do assistente chega no chat citando a origem e o site **não**
entra na allowlist.

### AC-061

Dada uma proposta aprovada **com** "lembrar este domínio", então o site
entra na allowlist vigente (validações `https://` + SSRF) e uma
segunda pergunta sobre o mesmo domínio é atendida sem novo cartão de
proposta (se QO-020 for confirmado).

### AC-062

Dado um alvo que viola o guard SSRF (IP privado/locais) ou excede os
limites do gateway, então nada é respondido com conteúdo, o erro é
reportado no chat e registrado em atividades, sem efeito colateral.

### AC-063

Dado um turno sem necessidade de informação externa, então nenhuma
proposta de consulta é gerada (sem falso positivo).

## 6. Fora de escopo

- buscador web / provedor de busca (QO-022 — evolução futura com nova
  specification);
- leitura de PDFs/imagens remotas na v1 (somente texto/HTML);
- aprovação automática ou "confiar sempre" (decisão futura do PO);
- `comando_local` e execução de código/comando (F-01/F-02);
- conteúdo externo gravado permanentemente (cache/persistência de corpo
  é decisão futura).

## 7. Questões em aberto

| ID | Questão | Responsável |
|----|---------|-------------|
| QO-020 | Consultas a sites **já na allowlist** dispensam cartão de proposta por consulta (default proposto: sim)? | PO |
| QO-021 | Máximo de URLs por proposta de consulta: 3 ok? | PO |
| QO-022 | Buscador web (ex.: DuckDuckGo/Brave API) fica para uma v2? Confirma que na v1 só URL explícita? | PO |
| QO-023 | Rate limit por domínio (ex.: 1 consulta/min)? Default proposto: sim, simples e por domínio | PO |

## 8. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Rascunho inicial a partir de `background.md` (Opção B escolhida pelo PO) | Agente SDD |
