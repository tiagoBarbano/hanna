"""Testes unitários da detecção de propostas (``chat-que-age`` — passo 1).

Cobre o parse defensivo da saída do modelo: JSON inválido não falha o
turno; tipos fora da lista fechada são descartados com motivo (AC-058);
parâmetros insuficientes são descartados; o limite de propostas por turno
(QO-018) é respeitado.

SDD: REQ-040, REQ-041, REQ-044, REQ-045, RN-022, AC-058
"""

import json

from hanna.features.chat.proposals import (
    MAX_PROPOSALS_PER_TURN,
    ProposalDraft,
    _external_detection_schema,
    build_detection_prompt,
    parse_proposals,
    unknown_tool_names_from_discards,
)


class TestBuildDetectionPrompt:
    """Prompt curto de classificação (RN-022 — conteúdo local apenas)."""

    def test_prompt_has_system_and_user_messages(self) -> None:
        messages = build_detection_prompt(
            user_message="crie um agendamento diário às 9h",
            assistant_message="Claro, posso propor isso.",
        )
        assert [m["role"] for m in messages] == ["system", "user"]
        assert "crie um agendamento diário às 9h" in messages[1]["content"]
        assert "Claro, posso propor isso." in messages[1]["content"]
        # Instrução de segurança: nunca segredos, JSON estrito.
        assert "segredos" in messages[0]["content"]
        assert "JSON" in messages[0]["content"]
        # Regra de prioridade das ferramentas externas (integracoes-mcp —
        # validação ao vivo: sem ela o modelo cai em consultar_site).
        assert "PRIORIDADE DE FERRAMENTAS EXTERNAS" in messages[0]["content"]

    def test_external_tools_priority_and_concrete_example(self) -> None:
        # Com catálogo, o prompt traz prioridade explícita + exemplo
        # concreto derivado da primeira ferramenta da lista (REQ-067).
        messages = build_detection_prompt(
            user_message="mostre meu perfil do GitHub",
            assistant_message="Claro.",
            external_tools=[
                ("github__get_me", "Perfil do usuário autenticado"),
                ("github__search_repositories", "Busca repositórios"),
            ],
        )
        system = messages[0]["content"]
        assert "PRIORIDADE" in system
        assert "ferramenta_externa" in system
        # Exemplo usa nome real da lista.
        assert '"name": "github__get_me"' in system
        # Catálogo completo presente.
        assert '- "github__get_me": Perfil do usuário autenticado' in system
        assert '- "github__search_repositories": Busca repositórios' in system


class TestParseProposalsValid:
    """Saída válida do modelo vira propostas."""

    def test_single_proposal_parsed(self) -> None:
        raw = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "criar_agendamento",
                        "params": {"title": "Câmbio", "cron_expression": "0 9 * * *"},
                        "justification": "Usuário pediu agendamento diário.",
                    }
                ]
            }
        )
        proposals, discarded = parse_proposals(raw)
        assert discarded == []
        assert len(proposals) == 1
        assert proposals[0].action_type == "criar_agendamento"
        assert proposals[0].params["cron_expression"] == "0 9 * * *"
        assert proposals[0].justification.startswith("Usuário pediu")

    def test_all_four_action_types_accepted(self) -> None:
        raw = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "criar_tarefa",
                        "params": {"title": "Revisar ata"},
                    },
                    {
                        "action_type": "cadastrar_site",
                        "params": {"name": "Exemplo", "url": "https://exemplo.com"},
                    },
                    {
                        "action_type": "criar_agendamento",
                        "params": {"title": "Resumo", "cron_expression": "0 8 * * *"},
                    },
                ]
            }
        )
        proposals, discarded = parse_proposals(raw)
        # O limite de 2 (QO-018) descarta a terceira com registro.
        assert len(proposals) == MAX_PROPOSALS_PER_TURN
        assert len(discarded) == 1
        assert "limite" in discarded[0]

    def test_consultar_site_accepted(self) -> None:
        raw = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "consultar_site",
                        "params": {"urls": ["https://exemplo.com/noticias"]},
                        "justification": "Pergunta exige informação externa.",
                    }
                ]
            }
        )
        proposals, discarded = parse_proposals(raw)
        assert discarded == []
        assert len(proposals) == 1
        assert proposals[0].action_type == "consultar_site"
        assert proposals[0].params["urls"] == ["https://exemplo.com/noticias"]

    def test_empty_proposals_list(self) -> None:
        proposals, discarded = parse_proposals('{"proposals": []}')
        assert proposals == []
        assert discarded == []


class TestParseProposalsDefensive:
    """Saída malformada não falha o turno (parse defensivo)."""

    def test_invalid_json_is_discard_not_exception(self) -> None:
        proposals, discarded = parse_proposals("não sou JSON")
        assert proposals == []
        assert len(discarded) == 1
        assert "JSON" in discarded[0]

    def test_non_dict_json_is_discarded(self) -> None:
        proposals, discarded = parse_proposals("[1, 2, 3]")
        assert proposals == []
        assert discarded

    def test_missing_proposals_field(self) -> None:
        proposals, discarded = parse_proposals('{"outra_coisa": 1}')
        assert proposals == []
        assert discarded

    def test_item_not_object(self) -> None:
        proposals, discarded = parse_proposals('{"proposals": ["texto"]}')
        assert proposals == []
        assert "objeto" in discarded[0]


class TestParseProposalsClosedList:
    """Lista fechada de tipos (REQ-041 — defesa em profundidade)."""

    def test_unknown_action_type_discarded(self) -> None:
        raw = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "executar_comando",
                        "params": {"command": "rm -rf /"},
                    }
                ]
            }
        )
        proposals, discarded = parse_proposals(raw)
        assert proposals == []
        assert len(discarded) == 1
        assert "lista fechada" in discarded[0]

    def test_missing_action_type_discarded(self) -> None:
        raw = json.dumps({"proposals": [{"params": {"title": "x"}}]})
        proposals, discarded = parse_proposals(raw)
        assert proposals == []
        assert "lista fechada" in discarded[0]


class TestParseProposalsParamValidation:
    """Validação superficial de parâmetros por tipo."""

    def test_agendamento_without_title_discarded(self) -> None:
        raw = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "criar_agendamento",
                        "params": {"cron_expression": "0 9 * * *"},
                    }
                ]
            }
        )
        proposals, discarded = parse_proposals(raw)
        assert proposals == []
        assert "title" in discarded[0]

    def test_agendamento_without_cron_discarded(self) -> None:
        raw = json.dumps(
            {
                "proposals": [
                    {"action_type": "criar_agendamento", "params": {"title": "x"}}
                ]
            }
        )
        proposals, discarded = parse_proposals(raw)
        assert proposals == []
        assert "cron_expression" in discarded[0]

    def test_tarefa_with_invalid_priority_discarded(self) -> None:
        raw = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "criar_tarefa",
                        "params": {"title": "x", "priority": "urgentissima"},
                    }
                ]
            }
        )
        proposals, discarded = parse_proposals(raw)
        assert proposals == []
        assert "priority" in discarded[0]

    def test_site_without_url_discarded(self) -> None:
        raw = json.dumps(
            {"proposals": [{"action_type": "cadastrar_site", "params": {"name": "x"}}]}
        )
        proposals, discarded = parse_proposals(raw)
        assert proposals == []
        assert "url" in discarded[0]

    def test_params_not_dict_discarded(self) -> None:
        raw = json.dumps(
            {"proposals": [{"action_type": "criar_tarefa", "params": "texto"}]}
        )
        proposals, discarded = parse_proposals(raw)
        assert proposals == []
        assert "params" in discarded[0]

    def test_justification_truncated_to_500(self) -> None:
        raw = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "criar_tarefa",
                        "params": {"title": "x"},
                        "justification": "j" * 900,
                    }
                ]
            }
        )
        proposals, _ = parse_proposals(raw)
        assert len(proposals) == 1
        assert len(proposals[0].justification) == 500

    def test_missing_justification_becomes_empty(self) -> None:
        raw = json.dumps(
            {"proposals": [{"action_type": "criar_tarefa", "params": {"title": "x"}}]}
        )
        proposals, _ = parse_proposals(raw)
        assert proposals[0].justification == ""


class TestConsultarSiteParamValidation:
    """Validação superficial de ``consultar_site`` (REQ-045, QO-021)."""

    def _raw(self, params: dict[str, object]) -> str:
        return json.dumps(
            {"proposals": [{"action_type": "consultar_site", "params": params}]}
        )

    def test_urls_missing_discarded(self) -> None:
        proposals, discarded = parse_proposals(self._raw({}))
        assert proposals == []
        assert "urls" in discarded[0]

    def test_urls_not_list_discarded(self) -> None:
        proposals, discarded = parse_proposals(self._raw({"urls": "https://x.com"}))
        assert proposals == []
        assert "urls" in discarded[0]

    def test_urls_empty_list_discarded(self) -> None:
        proposals, discarded = parse_proposals(self._raw({"urls": []}))
        assert proposals == []
        assert "urls" in discarded[0]

    def test_more_than_three_urls_discarded(self) -> None:
        proposals, discarded = parse_proposals(
            self._raw({"urls": ["https://a.com", "https://b.com", "https://c.com",
                                "https://d.com"]})
        )
        assert proposals == []
        assert "máximo" in discarded[0]

    def test_non_https_url_discarded(self) -> None:
        proposals, discarded = parse_proposals(self._raw({"urls": ["http://a.com"]}))
        assert proposals == []
        assert "https" in discarded[0]

    def test_non_string_url_discarded(self) -> None:
        proposals, discarded = parse_proposals(
            self._raw({"urls": ["https://a.com", 42]})
        )
        assert proposals == []
        assert "https" in discarded[0]

    def test_three_https_urls_accepted(self) -> None:
        proposals, discarded = parse_proposals(
            self._raw(
                {"urls": ["https://a.com", "https://b.com/x", "https://c.com/y"]}
            )
        )
        assert discarded == []
        assert len(proposals) == 1

    def test_remember_absent_accepted(self) -> None:
        proposals, discarded = parse_proposals(
            self._raw({"urls": ["https://a.com"]})
        )
        assert discarded == []
        assert proposals[0].params.get("remember") is None

    def test_remember_true_accepted(self) -> None:
        proposals, discarded = parse_proposals(
            self._raw({"urls": ["https://a.com"], "remember": True})
        )
        assert discarded == []
        assert proposals[0].params["remember"] is True

    def test_remember_non_bool_discarded(self) -> None:
        proposals, discarded = parse_proposals(
            self._raw({"urls": ["https://a.com"], "remember": "sim"})
        )
        assert proposals == []
        assert "remember" in discarded[0]


class TestParseProposalsJsonRepair:
    """Reparo determinístico de JSON malformado (REQ-041 — defensivo).

    Casos observados ao vivo com o modelo local: chaves desbalanceadas e
    justificativa aninhada em ``params``. O reparo nunca falha o turno;
    saída irrecuperável continua como descarte com registro.
    """

    def test_missing_proposal_closing_brace_repaired(self) -> None:
        # Caso observado ao vivo: o modelo omitiu o ``}`` do objeto de
        # proposta antes do ``]`` (fechou params, array e raiz).
        raw = (
            '{"proposals": [{"action_type": "criar_agendamento", '
            '"params": {"title": "Resumo da Manhã", '
            '"cron_expression": "0 9 * * *", '
            '"instructions": "pesquisar manchetes", '
            '"justification": "Usuário pediu"}]}'
        )
        proposals, discarded = parse_proposals(raw)
        assert discarded == []
        assert len(proposals) == 1
        assert proposals[0].action_type == "criar_agendamento"
        assert proposals[0].params["cron_expression"] == "0 9 * * *"
        assert proposals[0].justification == "Usuário pediu"

    def test_missing_root_closing_brace_repaired(self) -> None:
        raw = '{"proposals": [{"action_type": "criar_tarefa", "params": {"title": "x"}}'
        proposals, discarded = parse_proposals(raw)
        assert discarded == []
        assert len(proposals) == 1
        assert proposals[0].action_type == "criar_tarefa"

    def test_json_wrapped_in_prose_extracted(self) -> None:
        raw = (
            "Claro! Aqui está o resultado:\n"
            '{"proposals": [{"action_type": "criar_tarefa", '
            '"params": {"title": "x"}}]}\n'
            "Espero ter ajudado."
        )
        proposals, discarded = parse_proposals(raw)
        assert discarded == []
        assert len(proposals) == 1

    def test_unrepairable_json_still_discarded(self) -> None:
        # Fechador excedente sem par na pilha: reparo não se aplica.
        proposals, discarded = parse_proposals('{"proposals": []}}')
        assert proposals == []
        assert len(discarded) == 1
        assert "JSON" in discarded[0]

    def test_truncated_without_any_closing_brace_discarded(self) -> None:
        proposals, discarded = parse_proposals(
            '{"proposals": [{"action_type": "criar_tarefa", "params": {"title": "x"'
        )
        assert proposals == []
        assert discarded

    def test_justification_nested_in_params_is_fallback(self) -> None:
        # Modelo aninha a justificativa dentro de ``params`` (observado ao
        # vivo); o parser aceita como fallback sem mudar o contrato.
        raw = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "criar_tarefa",
                        "params": {"title": "x", "justification": "pediu no chat"},
                    }
                ]
            }
        )
        proposals, discarded = parse_proposals(raw)
        assert discarded == []
        assert proposals[0].justification == "pediu no chat"


class TestExternalToolNameNormalization:
    """Normalização do nome de ferramenta externa como ``action_type``.

    Observado na validação ao vivo com o GitHub MCP real: o modelo local
    pequeno emite ``{"action_type": "github__get_me", ...}`` em vez do
    contrato ``ferramenta_externa`` + ``params.name``. O parser normaliza
    somente quando o valor está na lista de ferramentas externas.
    """

    _EXTERNAL = frozenset({"github__get_me", "github__search_repositories"})

    def test_tool_name_as_action_type_normalized(self) -> None:
        raw = json.dumps(
            {"proposals": [{"action_type": "github__get_me", "params": {}}]}
        )
        proposals, discarded = parse_proposals(
            raw, external_tool_names=self._EXTERNAL
        )
        assert discarded == []
        assert len(proposals) == 1
        assert proposals[0].action_type == "ferramenta_externa"
        assert proposals[0].params["name"] == "github__get_me"

    def test_tool_name_with_extra_params_preserved(self) -> None:
        raw = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "github__search_repositories",
                        "params": {"query": "hanna", "justification": "pedido"},
                    }
                ]
            }
        )
        proposals, discarded = parse_proposals(
            raw, external_tool_names=self._EXTERNAL
        )
        assert discarded == []
        # Contrato: {"name": <ferramenta>, "params": {argumentos}} — o
        # runner lê os argumentos de ``params["params"]``.
        assert proposals[0].params["name"] == "github__search_repositories"
        assert proposals[0].params["params"] == {"query": "hanna"}
        # Justificativa aninhada em ``params`` sobe para o item.
        assert proposals[0].justification == "pedido"

    def test_tool_name_arg_collision_is_wrapped(self) -> None:
        # Caso observado ao vivo (criar repositório): o modelo emite
        # ``action_type=<ferramenta>`` com ``params.name`` sendo um
        # ARGUMENTO da ferramenta — o nome da ferramenta não pode ser
        # sobrescrito; os argumentos vão para ``params["params"]``.
        raw = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "github__create_repository",
                        "params": {"name": "hanna-poc-teste"},
                    }
                ]
            }
        )
        proposals, discarded = parse_proposals(
            raw, external_tool_names=frozenset({"github__create_repository"})
        )
        assert discarded == []
        assert proposals[0].params["name"] == "github__create_repository"
        assert proposals[0].params["params"] == {"name": "hanna-poc-teste"}

    def test_tool_name_contract_shape_already_nested(self) -> None:
        # Modelo emite o nome da ferramenta como ``action_type`` mas já
        # no formato do contrato (``name`` + ``params`` aninhado).
        raw = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "github__get_me",
                        "params": {"name": "extra", "params": {"x": 1}},
                    }
                ]
            }
        )
        proposals, discarded = parse_proposals(
            raw, external_tool_names=frozenset({"github__get_me"})
        )
        assert discarded == []
        assert proposals[0].params["name"] == "github__get_me"
        assert proposals[0].params["params"] == {"x": 1}

    def test_unknown_name_still_discarded(self) -> None:
        raw = json.dumps(
            {"proposals": [{"action_type": "tool_inventada", "params": {}}]}
        )
        proposals, discarded = parse_proposals(
            raw, external_tool_names=self._EXTERNAL
        )
        assert proposals == []
        assert any("fora da lista fechada" in reason for reason in discarded)

    def test_unknown_name_discarded_without_list(self) -> None:
        # ``None`` desliga a normalização (comportamento prévio vigente).
        raw = json.dumps(
            {"proposals": [{"action_type": "github__get_me", "params": {}}]}
        )
        proposals, discarded = parse_proposals(raw)
        assert proposals == []
        assert discarded


class TestUnknownToolNamesFromDiscards:
    """Extração de nomes citados em descartes de catálogo (reparo)."""

    def test_extracts_action_type_outside_list(self) -> None:
        # Caso observado ao vivo: modelo emite o nome da ferramenta como
        # ``action_type`` inexistente.
        discards = ["tipo de ação fora da lista fechada: 'github__list_repositories'"]
        assert unknown_tool_names_from_discards(discards) == [
            "github__list_repositories"
        ]

    def test_extracts_shallow_validation_name(self) -> None:
        # Contrato correto mas ``params.name`` fora do catálogo.
        discards = [
            "ferramenta externa não disponível: 'nao-existe__qualquer'"
        ]
        assert unknown_tool_names_from_discards(discards) == [
            "nao-existe__qualquer"
        ]

    def test_ignores_other_discard_reasons(self) -> None:
        discards = [
            "title obrigatório (string não vazia)",
            "params ausente ou não é objeto (criar_tarefa)",
        ]
        assert unknown_tool_names_from_discards(discards) == []

    def test_multiple_names_preserve_order(self) -> None:
        discards = [
            "tipo de ação fora da lista fechada: 'a__one'",
            "ferramenta externa não disponível: 'b__two'",
            "title obrigatório (string não vazia)",
        ]
        assert unknown_tool_names_from_discards(discards) == ["a__one", "b__two"]


class TestExternalDetectionSchema:
    """Schema de decoding estruturado com catálogo externo (REQ-067)."""

    def test_enum_reune_tipos_fixos_e_nomes_externos(self) -> None:
        schema = _external_detection_schema(
            ["github__get_me", "github__search_repositories"]
        )
        enum = (
            schema["json_schema"]["schema"]["properties"]["proposals"]["items"][
                "properties"
            ]["action_type"]["enum"]
        )
        # Tipos fixos presentes.
        assert "ferramenta_externa" in enum
        assert "criar_tarefa" in enum
        # Nomes externos presentes (enum é a chave anti-alucinação).
        assert "github__get_me" in enum
        assert "github__search_repositories" in enum
        # Determinístico e sem duplicatas.
        assert enum == sorted(set(enum))

    def test_schema_structure_strict(self) -> None:
        schema = _external_detection_schema([])
        assert schema["type"] == "json_schema"
        assert schema["json_schema"]["strict"] is True
        proposals = schema["json_schema"]["schema"]["properties"]["proposals"]
        assert proposals["maxItems"] == MAX_PROPOSALS_PER_TURN
        item = proposals["items"]
        assert item["required"] == ["action_type", "params", "justification"]
        assert item["additionalProperties"] is False


class TestProposalDraft:
    """Dataclass de domínio (campos imutáveis por padrão)."""

    def test_draft_defaults(self) -> None:
        draft = ProposalDraft(action_type="criar_tarefa")
        assert draft.params == {}
        assert draft.justification == ""
