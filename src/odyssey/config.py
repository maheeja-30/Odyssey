"""Settings read from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    api_url: str
    environment_key: str
    flag_name: str
    stockfish_path: str
    fixed_elo: int
    id_salt: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            api_url=os.environ.get("FLAGSMITH_API_URL", "http://localhost:8000/api/v1/"),
            environment_key=os.environ.get("FLAGSMITH_ENVIRONMENT_KEY", ""),
            flag_name=os.environ.get("ODYSSEY_FLAG", "opponent_policy"),
            stockfish_path=os.environ.get("STOCKFISH_PATH", "stockfish"),
            fixed_elo=int(os.environ.get("ODYSSEY_FIXED_ELO", "1500")),
            id_salt=os.environ.get("ODYSSEY_ID_SALT", ""),
        )
