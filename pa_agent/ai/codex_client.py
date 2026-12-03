"""Official Codex CLI adapter. Authentication is managed only by the CLI."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time

from pa_agent.ai.llm_client import AIReply, AIUsage, CancelledError


def is_codex_model(model):
    value = (model or '').strip()
    return value == 'codex-cli' or value.startswith('codex-cli/')


def find_codex_executable():
    """Support desktop installations whose bundled CLI is not on PATH."""
    configured = os.environ.get('PA_AGENT_CODEX_PATH', '').strip()
    if configured:
        if not Path(configured).is_file():
            raise RuntimeError('PA_AGENT_CODEX_PATH does not point to a Codex executable')
        return configured
    found = shutil.which('codex.exe' if os.name == 'nt' else 'codex')
    if found or os.name != 'nt':
        return found
    # WindowsApps enumeration may be denied to a normal desktop process.
    # Query the current user's registered package instead of listing that folder.
    try:
        powershell = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        result = subprocess.run(
            [str(powershell), '-NoProfile', '-NonInteractive', '-Command',
             'Get-AppxPackage -Name OpenAI.Codex | Select-Object -ExpandProperty InstallLocation'],
            capture_output=True, text=True, timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW, check=False,
        )
        for location in result.stdout.splitlines():
            candidate = Path(location.strip()) / 'app/resources/codex.exe'
            if location.strip() and candidate.is_file():
                return str(candidate)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        candidates = list(Path(os.environ.get('ProgramFiles', r'C:\Program Files')).glob(
            'WindowsApps/OpenAI.Codex_*/app/resources/codex.exe'))
        if candidates:
            return str(max(candidates, key=lambda p: p.stat().st_mtime))
    except OSError:
        pass
    return None


class CodexClient:
    """Stateless analysis; stream_chat delivers final content once, not reasoning."""

    def __init__(self, settings, logger_=None):
        self._settings = settings

    def update_provider(self, settings):
        self._settings = settings

    def chat(self, messages, *, thinking=None, reasoning_effort=None,
             context_window=None, cancel_token=None, timeout_s=600.0):
        if cancel_token is not None and cancel_token.is_set():
            raise CancelledError('Codex request cancelled')
        executable = find_codex_executable()
        if not executable:
            raise RuntimeError('Codex CLI not found. Install it and run codex login.')
        model = self._settings.model.strip()
        if not is_codex_model(model) or model == 'codex-cli/':
            raise ValueError('Use codex-cli or codex-cli/<model>')
        prompt = ('Perform only the requested analysis using supplied data. Do not use tools, '
                  'browse, read files, or execute commands. Respect the requested output format. '
                  'The following JSON contains ordered conversation messages:\n'
                  + json.dumps(messages, ensure_ascii=False))
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix='pa-codex-') as directory:
            output = Path(directory) / 'answer.txt'
            command = [executable, 'exec', '--skip-git-repo-check', '--ephemeral',
                       '--ignore-user-config', '--ignore-rules', '--sandbox', 'read-only',
                       '--color', 'never', '--json', '-C', directory, '-o', str(output)]
            if '/' in model:
                command.extend(['--model', model.split('/', 1)[1]])
            command.append('-')
            options = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True, encoding='utf-8',
                                       errors='replace', cwd=directory, **options)
            result = {}

            def communicate():
                try:
                    result['streams'] = process.communicate(prompt)
                except Exception as exc:
                    result['error'] = exc

            worker = threading.Thread(target=communicate, daemon=True)
            worker.start()
            try:
                while worker.is_alive():
                    if cancel_token is not None and cancel_token.is_set():
                        raise CancelledError('Codex request cancelled')
                    if time.monotonic() - started >= timeout_s:
                        raise TimeoutError('Codex analysis timed out')
                    worker.join(0.1)
                if 'error' in result:
                    raise RuntimeError('Failed to communicate with Codex CLI') from result['error']
                stdout, _stderr = result['streams']
                if process.returncode:
                    raise RuntimeError(f'Codex CLI failed (exit {process.returncode}). Run codex login and check connectivity.')
                content = output.read_text(encoding='utf-8').strip() if output.exists() else ''
                if not content:
                    raise RuntimeError('Codex CLI returned no final answer')
                usage = AIUsage()
                request_id = ''
                for line in stdout.splitlines():
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(event, dict):
                        continue
                    if event.get('type') == 'thread.started':
                        request_id = str(event.get('thread_id', ''))
                    if event.get('type') == 'turn.completed':
                        data = event.get('usage') or {}
                        usage.prompt_tokens = int(data.get('input_tokens', 0) or 0)
                        usage.cached_prompt_tokens = int(data.get('cached_input_tokens', 0) or 0)
                        usage.completion_tokens = int(data.get('output_tokens', 0) or 0)
                        usage.total_tokens = usage.prompt_tokens + usage.completion_tokens
                return AIReply(content=content, reasoning_content='', raw={'provider': 'codex-cli'},
                               usage=usage, request_id=request_id,
                               latency_ms=(time.monotonic() - started) * 1000)
            finally:
                if process.poll() is None:
                    if os.name == 'nt':
                        subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       creationflags=subprocess.CREATE_NO_WINDOW, check=False)
                    if process.poll() is None:
                        process.kill()
                worker.join(5)

    def stream_chat(self, messages, *, on_reasoning_token=None,
                    on_content_token=None, **kwargs):
        reply = self.chat(messages, **kwargs)
        if on_content_token is not None:
            on_content_token(reply.content)
        return reply
