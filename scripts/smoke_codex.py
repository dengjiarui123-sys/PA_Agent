"""Explicit live check: consumes a small amount of Codex account quota."""
import json
from pa_agent.ai.codex_client import CodexClient
from pa_agent.config.settings import AIProviderSettings

if __name__ == '__main__':
    reply = CodexClient(AIProviderSettings(model='codex-cli')).chat(
        [{'role': 'user', 'content': 'Return exactly this JSON without markdown: {"ok":true}'}],
        timeout_s=90,
    )
    assert json.loads(reply.content) == {'ok': True}, reply.content
    print('Codex live check passed; total tokens:', reply.usage.total_tokens)
