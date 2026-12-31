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

import httpx

from app.core.config import settings
from app.services.ai.base import BaseLLMProvider, VulnerabilityAnalysis
from app.services.ai.common_configurations import AIConfigurations


class AnthropicProvider(BaseLLMProvider):
    async def analyze_code(
        self, code: str, vulnerability_type: str, routes: list, lab_link: str
    ) -> VulnerabilityAnalysis:
        settings.validate()
        system_prompt = AIConfigurations.get_system_prompt(vulnerability_type, routes, lab_link)
        request_body = {
            "model": settings.MODEL,
            "max_tokens": 4096,
            "system": system_prompt,
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "Analyze the following code for vulnerabilities and generate a working "
                        f"exploit payload:\n\n{code}"
                    ),
                }
            ],
            "temperature": 0.1,
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": settings.API_KEY,
                    "anthropic-version": "2023-06-01",
                },
                json=request_body,
            )
        response.raise_for_status()

        try:
            content = "\n".join(
                block["text"]
                for block in response.json()["content"]
                if block.get("type") == "text" and isinstance(block.get("text"), str)
            )
        except (KeyError, TypeError) as exc:
            raise ValueError("Claude returned an invalid response.") from exc

        return AIConfigurations.parse_analysis(content, "Claude")
