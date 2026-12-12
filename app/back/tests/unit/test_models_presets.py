"""Testes unitários do catálogo de presets de provedores (REQ-079).

SDD: REQ-079, RN-036, AC-096
"""

import pytest

from hanna.features.models.presets import (
    MODEL_PRESETS,
    get_preset,
    list_presets,
)

#: Chaves esperadas no catálogo inicial (decisão do plano §2).
EXPECTED_KEYS = {"chatgpt", "claude", "copilot", "qwen_cloud", "qwen_local"}

_VALID_PROTOCOLS = {"openai_compatible", "anthropic"}


class TestPresetCatalog:
    """Integridade do catálogo de presets."""

    # SDD: REQ-079, AC-096
    def test_catalog_has_initial_presets(self) -> None:
        assert set(MODEL_PRESETS) == EXPECTED_KEYS
        assert len(list_presets()) == len(EXPECTED_KEYS)

    # SDD: REQ-079, RN-036
    def test_presets_have_valid_metadata(self) -> None:
        for preset in list_presets():
            assert preset.key and preset.label
            assert preset.protocol in _VALID_PROTOCOLS
            assert preset.provider == preset.key or preset.provider
            assert preset.base_url.startswith(("http://", "https://"))
            assert preset.description

    def test_get_preset_known_and_unknown(self) -> None:
        assert get_preset("chatgpt") is not None
        assert get_preset("chatgpt").protocol == "openai_compatible"
        assert get_preset("claude").protocol == "anthropic"
        assert get_preset("nao-existe") is None

    def test_qwen_local_requires_no_key(self) -> None:
        # llama-server local não usa chave de API (presets.py).
        local = get_preset("qwen_local")
        assert local is not None
        assert local.requires_key is False
        assert local.base_url.startswith("http://127.0.0.1")

    def test_list_presets_is_stable_copy(self) -> None:
        first = list_presets()
        first.clear()
        assert len(list_presets()) == len(EXPECTED_KEYS)


@pytest.mark.parametrize("key", sorted(EXPECTED_KEYS))
def test_each_preset_resolvable(key: str) -> None:
    preset = get_preset(key)
    assert preset is not None
    assert preset.key == key
