# Copyright (C) 2026  Mustafa Salih Berk
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

from abc import ABC

import httpx

from app.core.config import settings
from app.services.ai.base import BaseLLMProvider, VulnerabilityAnalysis
from app.services.ai.common_configurations import AIConfigurations


class OpenAICompatibleProvider(BaseLLMProvider, ABC):
    provider_name = "OpenAI-compatible provider"

    def __init__(self, base_url: str, api_key: str):
        settings.validate()
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    async def analyze_code(
        self, code: str, vulnerability_type: str, routes: list, lab_link: str
    ) -> VulnerabilityAnalysis:
        system_prompt = AIConfigurations.get_system_prompt(vulnerability_type, routes, lab_link)
        request_body = {
            "model": settings.MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": (
                        "Analyze the following code for vulnerabilities and generate a working "
                        f"exploit payload:\n\n{code}"
                    ),
                },
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=request_body,
            )
        response.raise_for_status()

        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (IndexError, KeyError, TypeError) as exc:
            raise ValueError(f"{self.provider_name} returned an invalid response.") from exc
        if not isinstance(content, str):
            raise ValueError(f"{self.provider_name} returned an invalid response.")

        return AIConfigurations.parse_analysis(content, self.provider_name)


class OpenAIProvider(OpenAICompatibleProvider):
    provider_name = "OpenAI"

    def __init__(self):
        super().__init__("https://api.openai.com/v1", settings.API_KEY)


class OllamaProvider(OpenAICompatibleProvider):
    provider_name = "Ollama"

    def __init__(self):
        super().__init__(
            settings.API_BASE_URL or "http://localhost:11434/v1",
            settings.API_KEY or "ollama",
        )
