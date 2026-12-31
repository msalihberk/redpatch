import json
import unittest
from unittest.mock import AsyncMock, patch

from app.core.config import settings
from app.services.ai.anthropic_provider import AnthropicProvider
from app.services.ai.ai_agent import RedTeamAgent
from app.services.ai.openai_compatible_provider import OllamaProvider, OpenAIProvider


ANALYSIS = {
    "vulnerability_found": False,
    "target_line": 1,
    "explanation": "No matching vulnerability was found.",
    "exploit_request": {"path": "/", "method": "GET"},
}


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        return None

    def json(self):
        return self.body


def fake_http_client(response):
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.__aexit__.return_value = False
    client.post.return_value = response
    return client


class AIProviderTests(unittest.IsolatedAsyncioTestCase):
    def test_agent_dispatches_supported_provider_names(self):
        provider_classes = {
            "gemini": "GeminiProvider",
            "openai": "OpenAIProvider",
            "chatgpt": "OpenAIProvider",
            "anthropic": "AnthropicProvider",
            "claude": "AnthropicProvider",
            "ollama": "OllamaProvider",
        }
        for provider_name, class_name in provider_classes.items():
            with (
                self.subTest(provider=provider_name),
                patch.object(settings, "LLM_PROVIDER", provider_name),
                patch(f"app.services.ai.ai_agent.{class_name}") as provider_class,
            ):
                self.assertIs(RedTeamAgent().provider, provider_class.return_value)

    def test_agent_rejects_unknown_provider(self):
        with patch.object(settings, "LLM_PROVIDER", "unsupported"):
            with self.assertRaisesRegex(ValueError, "Unsupported or undefined"):
                RedTeamAgent()

    async def test_openai_uses_chat_completions_and_shared_analysis_model(self):
        client = fake_http_client(
            FakeResponse({"choices": [{"message": {"content": json.dumps(ANALYSIS)}}]})
        )
        with (
            patch.multiple(
                settings,
                LLM_PROVIDER="openai",
                API_KEY="test-key",
                MODEL="gpt-4o-mini",
            ),
            patch("app.services.ai.openai_compatible_provider.httpx.AsyncClient", return_value=client),
        ):
            result = await OpenAIProvider().analyze_code("source", "SQLi", [], "http://lab")

        self.assertFalse(result.vulnerability_found)
        args, kwargs = client.post.await_args
        self.assertEqual(args[0], "https://api.openai.com/v1/chat/completions")
        self.assertEqual(kwargs["json"]["response_format"], {"type": "json_object"})
        self.assertEqual(kwargs["json"]["model"], "gpt-4o-mini")

    async def test_ollama_needs_no_api_key_and_accepts_custom_base_url(self):
        client = fake_http_client(
            FakeResponse({"choices": [{"message": {"content": json.dumps(ANALYSIS)}}]})
        )
        with (
            patch.multiple(
                settings,
                LLM_PROVIDER="ollama",
                API_KEY="",
                API_BASE_URL="http://ollama:11434/v1/",
                MODEL="llama3.2",
            ),
            patch("app.services.ai.openai_compatible_provider.httpx.AsyncClient", return_value=client),
        ):
            result = await OllamaProvider().analyze_code("source", "SQLi", [], "http://lab")

        self.assertFalse(result.vulnerability_found)
        args, kwargs = client.post.await_args
        self.assertEqual(args[0], "http://ollama:11434/v1/chat/completions")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer ollama")

    async def test_claude_uses_messages_api_and_shared_analysis_model(self):
        client = fake_http_client(
            FakeResponse({"content": [{"type": "text", "text": json.dumps(ANALYSIS)}]})
        )
        with (
            patch.multiple(
                settings,
                LLM_PROVIDER="anthropic",
                API_KEY="test-key",
                MODEL="claude-haiku-4-5",
            ),
            patch("app.services.ai.anthropic_provider.httpx.AsyncClient", return_value=client),
        ):
            result = await AnthropicProvider().analyze_code("source", "SQLi", [], "http://lab")

        self.assertFalse(result.vulnerability_found)
        args, kwargs = client.post.await_args
        self.assertEqual(args[0], "https://api.anthropic.com/v1/messages")
        self.assertEqual(kwargs["headers"]["x-api-key"], "test-key")
        self.assertEqual(kwargs["json"]["model"], "claude-haiku-4-5")


if __name__ == "__main__":
    unittest.main()
