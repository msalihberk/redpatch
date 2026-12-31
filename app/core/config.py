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

import os
from pathlib import Path
from dotenv import load_dotenv
import json

load_dotenv()

DEFAULT_CONFIG = {
    "API_KEY": "",
    "API_BASE_URL": "",
    "LLM_PROVIDER": "gemini",
    "MODEL": "gemini-flash-lite-latest",
}

def create_default_config(file_path: str):
    path = Path(file_path)

    path.parent.mkdir(parents=True, exist_ok=True)

    if not path.exists():
        with open(path, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, indent=2, ensure_ascii=False)
        print(f"Created default config.json: {path}")

class Settings:
    def __init__(self):
        self.PROJECT_NAME: str = "RedPatch"
        self.VERSION: str = "v1.2.0"

        self.CONFIG_JSON: str = os.getenv("CONFIG_JSON", "core/config.json").strip()
        self.ARCHIVE_DIR: str = os.getenv("ARCHIVE_DIR", "labs/archives").strip()

        self.LLM_PROVIDER: str = self.get_config_json("LLM_PROVIDER", "gemini")
        self.API_KEY: str = self.get_config_json("API_KEY", "")
        self.API_BASE_URL: str = self.get_config_json("API_BASE_URL", "")
        self.MODEL: str = self.get_config_json("MODEL", "gemini-flash-lite-latest")

    def get_options(self):
        return {
            "LLM_PROVIDER" : self.LLM_PROVIDER,
            "API_KEY" : self.API_KEY,
            "API_BASE_URL": self.API_BASE_URL,
            "MODEL" : self.MODEL
        }

    def set_options(self, config:dict):
        self.set_config_json(config)
        self.LLM_PROVIDER = config.get("LLM_PROVIDER", "")
        self.API_KEY = config.get("API_KEY", "")
        self.API_BASE_URL = config.get("API_BASE_URL", "")
        self.MODEL = config.get("MODEL", "")

    def validate(self):
        if self.LLM_PROVIDER.lower() != "ollama" and not self.API_KEY:
            raise ValueError("API_KEY is not configured.")

        self.validate_config()

    def validate_config(self):
        if not os.path.exists(self.CONFIG_JSON) or not os.path.isfile(self.CONFIG_JSON):
            create_default_config(self.CONFIG_JSON)

    def get_config_json(self, key: str, default: str | None):
        self.validate_config()

        with open(self.CONFIG_JSON, "r") as f:
            json_config = json.load(f)
            try:
                if not key:
                    raise ValueError("key is required")
                return json_config[key]

            except KeyError:
                if default is None:
                    raise KeyError(f"Key {key} not found in config.json")
                return default

    def set_config_json(self, data: dict):
        with open(self.CONFIG_JSON, "w") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)

settings = Settings()
