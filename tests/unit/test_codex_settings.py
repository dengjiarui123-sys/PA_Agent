from pa_agent.config.settings import Settings, is_codex_cli_model, provider_api_key_configured, save_settings, load_settings


def test_codex_route_has_no_api_key_requirement(tmp_path):
    settings = Settings()
    settings.provider.model = "codex-cli"
    settings.provider.api_key = ""
    settings.provider.base_url = ""
    assert provider_api_key_configured(settings)
    path = tmp_path / "settings.json"
    save_settings(settings, path)
    loaded = load_settings(path)
    assert loaded.provider.model == "codex-cli"
    assert loaded.provider.api_key == ""
    assert provider_api_key_configured(loaded)


def test_codex_route_is_explicit():
    assert is_codex_cli_model("codex-cli")
    assert is_codex_cli_model("codex-cli/test-model")
    assert not is_codex_cli_model("codex-other")
    settings = Settings()
    settings.provider.model = "some-api-model"
    settings.provider.api_key = ""
    assert not provider_api_key_configured(settings)


def test_codex_failure_never_uses_external_fallback():
    from unittest.mock import MagicMock
    import pytest
    from pa_agent.config.settings import AIProviderSettings
    from pa_agent.orchestrator.two_stage import TwoStageOrchestrator
    settings = Settings()
    settings.provider.model = "codex-cli"
    settings.provider.fallbacks = [AIProviderSettings(model="external", api_key="test")]
    client = MagicMock()
    client.stream_chat.side_effect = RuntimeError("CLI unavailable")
    orch = TwoStageOrchestrator(client=client, assembler=MagicMock(), router=MagicMock(),
        validator=MagicMock(), pending_writer=MagicMock(), exp_reader=MagicMock(), settings=settings)
    spare = MagicMock()
    with pytest.raises(RuntimeError, match="CLI unavailable"):
        orch._stream_chat_resilient([], on_reasoning_token=None, on_content_token=None,
            cancel_token=MagicMock(), thinking=True, reasoning_effort="low", stage_label="S1", free_lane=spare)
    spare.assert_not_called()
    client.update_provider.assert_not_called()
    assert client.stream_chat.call_count == 1


def test_codex_button_saves_without_key_or_stale_gateway(qtbot, monkeypatch):
    from pa_agent.gui import ai_model_settings_dialog as module
    settings = Settings()
    settings.provider.base_url = "https://old.invalid/v1"
    settings.provider.api_key = "old-test-key"
    saved = []
    monkeypatch.setattr(module, "save_settings", lambda settings, path: saved.append(settings))
    dialog = module.AIModelSettingsDialog(settings)
    qtbot.addWidget(dialog)
    dialog._select_codex()
    dialog._on_save()
    assert saved
    assert settings.provider.model == "codex-cli"
    assert settings.provider.api_key == ""
    assert settings.provider.base_url == ""
    assert settings.provider.fallbacks == []
