from pathlib import Path
from types import SimpleNamespace
import threading

import pytest

from pa_agent.ai import codex_client as module
from pa_agent.ai.llm_client import CancelledError


def test_cli_adapter_uses_stdin_isolation_and_final_output(monkeypatch):
    captured = {}

    class Process:
        returncode = 0

        def __init__(self, command, **kwargs):
            captured.update(command=command, kwargs=kwargs)
            self.output = Path(command[command.index('-o') + 1])

        def communicate(self, prompt):
            captured['prompt'] = prompt
            self.output.write_text('{"direction":"bullish"}', encoding='utf-8')
            return '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":3}}', ''

        def poll(self):
            return 0

    monkeypatch.setattr(module.shutil, 'which', lambda _: 'codex.exe')
    monkeypatch.setattr(module.subprocess, 'Popen', Process)
    client = module.CodexClient(SimpleNamespace(model='codex-cli/test-model'))
    delivered = []
    reply = client.stream_chat([{'role': 'user', 'content': '中文分析'}], on_content_token=delivered.append)
    assert reply.usage.total_tokens == 13
    assert delivered == [reply.content]
    assert '中文分析' in captured['prompt']
    assert captured['command'][-1] == '-'
    assert '--ignore-user-config' in captured['command']
    assert 'read-only' in captured['command']
    assert 'test-model' in captured['command']
    assert not Path(captured['kwargs']['cwd']).exists()


def test_pre_cancel_never_launches(monkeypatch):
    cancelled = threading.Event()
    cancelled.set()
    monkeypatch.setattr(module.subprocess, 'Popen', lambda *a, **k: pytest.fail('launched'))
    with pytest.raises(CancelledError):
        module.CodexClient(SimpleNamespace(model='codex-cli')).chat([], cancel_token=cancelled)


def test_missing_cli_is_actionable(monkeypatch):
    monkeypatch.setattr(module, 'find_codex_executable', lambda: None)
    with pytest.raises(RuntimeError, match='codex login'):
        module.CodexClient(SimpleNamespace(model='codex-cli')).chat([])


@pytest.mark.skipif(module.os.name != 'nt', reason='Windows package discovery')
def test_desktop_package_discovery_without_path(monkeypatch, tmp_path):
    executable = tmp_path / 'app' / 'resources' / 'codex.exe'
    executable.parent.mkdir(parents=True)
    executable.touch()
    monkeypatch.delenv('PA_AGENT_CODEX_PATH', raising=False)
    monkeypatch.setattr(module.shutil, 'which', lambda _: None)
    monkeypatch.setattr(module.subprocess, 'run', lambda *a, **k: SimpleNamespace(stdout=str(tmp_path)))
    assert module.find_codex_executable() == str(executable)


@pytest.mark.parametrize('exit_code,message', [(1, 'CLI failed'), (0, 'no final answer')])
def test_cli_failure_is_not_an_analysis(monkeypatch, exit_code, message):
    class Process:
        returncode = exit_code
        def __init__(self, *args, **kwargs):
            pass
        def communicate(self, prompt):
            return '', 'private diagnostic not exposed'
        def poll(self):
            return self.returncode
    monkeypatch.setattr(module, 'find_codex_executable', lambda: 'codex.exe')
    monkeypatch.setattr(module.subprocess, 'Popen', Process)
    with pytest.raises(RuntimeError, match=message):
        module.CodexClient(SimpleNamespace(model='codex-cli')).chat([])


def test_timeout_kills_child(monkeypatch):
    released = threading.Event()
    class Process:
        returncode = None
        pid = 12345
        def __init__(self, *args, **kwargs):
            pass
        def communicate(self, prompt):
            released.wait(5)
            return '', ''
        def poll(self):
            return self.returncode
        def kill(self):
            self.returncode = -1
            released.set()
    monkeypatch.setattr(module, 'find_codex_executable', lambda: 'codex.exe')
    monkeypatch.setattr(module.subprocess, 'Popen', Process)
    monkeypatch.setattr(module.subprocess, 'run', lambda *a, **k: None)
    with pytest.raises(TimeoutError):
        module.CodexClient(SimpleNamespace(model='codex-cli')).chat([], timeout_s=0)
    assert released.is_set()
