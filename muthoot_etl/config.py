from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class ETLConfig:
    bank_dir: Path
    ledger_dir: Path
    db_host: str
    db_port: str
    db_name: str
    db_user: str
    db_password: str
    load_mode: str = "refresh"

    @classmethod
    def from_env(cls) -> "ETLConfig":
        load_dotenv(override=True)

        def read_env(*names: str, required: bool = True, default: str | None = None) -> str:
            for name in names:
                value = os.getenv(name)
                if value:
                    return value
            if required:
                raise EnvironmentError(f"Missing required env var. Tried: {', '.join(names)}")
            return default or ""

        load_mode = read_env("LOAD_MODE", required=False, default="refresh").lower()
        if load_mode not in {"refresh", "append"}:
            raise ValueError("LOAD_MODE must be either 'refresh' or 'append'")

        return cls(
            bank_dir=Path(read_env("BANK_DIR", "bank_dir")),
            ledger_dir=Path(read_env("LEDGER_DIR", "ledger_dir")),
            db_host=read_env("DB_HOST"),
            db_port=read_env("DB_PORT"),
            db_name=read_env("DB_NAME"),
            db_user=read_env("DB_USER"),
            db_password=read_env("DB_PASSWORD"),
            load_mode=load_mode,
        )

