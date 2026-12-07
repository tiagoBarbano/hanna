# Instruções compartilhadas do workspace

Este arquivo e o ponto de entrada comum para assistentes de IA. As definições
compartilhadas ficam em `sdd/core/`, `sdd/agents/` e `sdd/workflows/`; não
duplique nem substitua seu conteúdo nos arquivos específicos de cada ferramenta.

## Leitura obrigatória

Antes de analisar ou alterar o projeto:

1. Leia `sdd/docs/ai/instructions.md` e
   `sdd/core/lifecycle.md`.
2. Leia os standards aplicáveis em `sdd/standards/`, incluindo o protocolo
   de interação e os critérios gerais de DoD e code review.
3. Leia `docs/workspace/workspace-context.md`. Se não existir, inicialize-o
   a partir de `sdd/templates/workspace-context.md`.
4. Consulte `docs/domains/README.md` e a specification pertinente em
   `docs/domains/<dominio>/<feature>/specification.md`.
   Requisitos aprovados prevalecem sobre comportamento inferido do código.
5. Confirme os gates da etapa SDD antes de planejar ou implementar. Não presuma
   aprovações, evidências, decisões humanas ou timestamps.

Se um documento obrigatório ou uma fonte necessária não estiver acessível,
informe o bloqueio e não substitua sua leitura por memória ou suposições.

## Diretório exclusivo para aplicações

Cada aplicação deve ser construida dentro de seu próprio diretório de projeto,
conforme o caminho registrado em `docs/workspace/workspace-context.md` ou
definido na demanda aprovada. Não espalhe arquivos da aplicação na raiz
compartilhada do workspace nem dentro do diretório de outro projeto.

Antes de criar ou implementar uma aplicação, confirme o diretório-alvo. Se o
caminho estiver definido e ainda não existir, crie o diretório antes de gerar
os arquivos da aplicação. Se o destino não estiver definido ou houver conflito
com uma estrutura existente, solicite esclarecimento antes de criar ou mover
arquivos. Configurações realmente compartilhadas do workspace podem permanecer
na raiz.

Fontes recebidas (PDFs, imagens, documentos ou requisitos brutos) ficam
inicialmente em `docs/input/inbox/` ou em `docs/input/<dominio>/<feature>/` se
classificadas. Preserve-as durante a triagem e mova os originais usados para
`docs/domains/<dominio>/<feature>/sources/`, referenciando-os na specification.

## Registro de execução SDD

Cada entrega delimitada tem um registro versionado em
`docs/plan/sdd-runs/<run-id>.json`, criado por você (o agente) e comitado junto
com os artefatos da entrega. Não há plugin nem chave de configuração: o
contrato está em `sdd/core/governance.md`, o schema em
`sdd/schemas/sdd-run.schema.json` e a validação em
`sdd/schemas/validate_run.py`.

Ao criar ou atualizar um run:

- siga `sdd/core/governance.md` (estados, gates, histórico append-only);
- prefira atualizações incrementais; em caso de conflito, releia o arquivo e
  reavalie antes de editar;
- não invente dados para satisfazer validações nem atribua aprovações,
  aprovadores, datas ou evidências sem confirmação humana;
- execute `python3 sdd/schemas/validate_run.py docs/plan/sdd-runs/<run-id>.json`
  após cada alteração e corrija qualquer erro antes de continuar;
- para as operações do dia a dia (criar run, iniciar etapa, registrar gate,
  vincular artefatos e consultar estado), prefira `python3 sdd/scripts/control.py`
  (`new`, `start`, `set`, `request`, `gate`, `artifact`, `status`): o script aplica a
  máquina de estados, os gates e o histórico append-only em código e valida
  o resultado com o contrato acima — sem necessidade de reler
  `sdd/core/governance.md` a cada transição.
- fluxo de aprovação: ao concluir o trabalho de um gate, execute
  `control.py request <run> <etapa>`, apresente o pedido impresso ao humano
  na conversa e aguarde confirmação explícita. Somente depois da
  confirmação, acione `gate` com `--approver` e `--evidence`. Nunca registre
  um gate sem essa confirmação; o script exige os dois dados, mas a decisão
  é sempre humana.

O processo SDD, suas aprovações humanas e seus standards são sempre
obrigatórios; o registro apenas os torna auditáveis.

## Regras para adaptadores

Os arquivos de configuração do Copilot, Claude, Cline, Continue e OpenCode devem
apenas encaminhar para este arquivo e para as definições canônicas em `sdd/`.
Mantenha nomes, papéis e parâmetros específicos de cada ferramenta somente
quando necessários para descoberta e invocacao; não copie instruções completas.
