from __future__ import annotations

from .config import ETLConfig
from .pipeline import run_pipeline


def main() -> None:
    config = ETLConfig.from_env()
    counts = run_pipeline(config)
    for table_name, row_count in counts.items():
        print(f"{table_name}: {row_count} rows loaded")


if __name__ == "__main__":
    main()

