from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

pd.set_option("future.no_silent_downcasting", True)


def list_excel_files(directory: Path) -> list[Path]:
    if not directory.exists():
        raise FileNotFoundError(f"Input directory does not exist: {directory}")

    files = sorted([*directory.glob("*.xls"), *directory.glob("*.xlsx")])
    if not files:
        raise FileNotFoundError(f"No Excel files found in: {directory}")
    return files


def read_excel_file(file_path: Path) -> pd.DataFrame:
    engine = "xlrd" if file_path.suffix.lower() == ".xls" else "openpyxl"
    return pd.read_excel(file_path, engine=engine)


def normalize_name(value: object) -> str:
    if pd.isna(value):
        return ""
    normalized = re.sub(r"[^\w\s]", " ", str(value).strip().lower())
    normalized = re.sub(r"\s+", "_", normalized).strip("_")
    return "" if normalized in {"", "nan", "nat", "none"} else normalized


def make_unique_headers(values: pd.Series) -> list[str]:
    headers: list[str] = []
    counts: dict[str, int] = {}

    for idx, value in enumerate(values):
        name = normalize_name(value) or f"unnamed_{idx}"
        count = counts.get(name, 0)
        counts[name] = count + 1
        headers.append(name if count == 0 else f"{name}_{count}")

    return headers


def compact_spanned_headers(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    original_columns = list(out.columns)
    columns_to_drop: list[str] = []

    for idx, column in enumerate(original_columns):
        if column.startswith("unnamed_") or column in columns_to_drop:
            continue

        current_has_data = out[column].notna().any()
        if current_has_data:
            continue

        next_labeled_idx = next(
            (
                next_idx
                for next_idx in range(idx + 1, len(original_columns))
                if not original_columns[next_idx].startswith("unnamed_")
            ),
            len(original_columns),
        )

        for candidate_idx in range(idx + 1, next_labeled_idx):
            candidate = original_columns[candidate_idx]
            if candidate.startswith("unnamed_") and out[candidate].notna().any():
                out[column] = out[candidate]
                columns_to_drop.append(candidate)
                break

    if columns_to_drop:
        out = out.drop(columns=columns_to_drop)

    return out


def drop_noise_rows(df: pd.DataFrame, pattern: str) -> pd.DataFrame:
    mask = df.apply(
        lambda row: row.astype(str).str.contains(pattern, case=False, na=False, regex=True).any(),
        axis=1,
    )
    return df[~mask].reset_index(drop=True)


def find_header_row(df: pd.DataFrame, required_terms: tuple[str, ...]) -> int:
    normalized = df.astype(str).apply(lambda col: col.map(normalize_name))
    row_hits = normalized.apply(
        lambda row: sum(any(term in value for value in row) for term in required_terms),
        axis=1,
    )
    header_idx = int(row_hits.idxmax())
    if row_hits.iloc[header_idx] == 0:
        raise ValueError(f"Could not find a header row containing any of: {required_terms}")
    return header_idx


def frame_after_header(df: pd.DataFrame, required_terms: tuple[str, ...]) -> pd.DataFrame:
    header_idx = find_header_row(df, required_terms)
    out = df.iloc[header_idx + 1 :].copy()
    out.columns = make_unique_headers(df.iloc[header_idx])
    out["__source_row_no"] = out.index.to_numpy()
    out = out.replace(r"^\s*$", np.nan, regex=True).infer_objects(copy=False)
    out = compact_spanned_headers(out)
    out = out.dropna(axis=1, how="all")
    return out.reset_index(drop=True)


def rename_by_aliases(df: pd.DataFrame, aliases: dict[str, tuple[str, ...]]) -> pd.DataFrame:
    rename_map: dict[str, str] = {}
    normalized_columns = {normalize_name(col): col for col in df.columns}

    for target, candidates in aliases.items():
        for candidate in candidates:
            normalized_candidate = normalize_name(candidate)
            if normalized_candidate in normalized_columns:
                rename_map[normalized_columns[normalized_candidate]] = target
                break

    return df.rename(columns=rename_map)


def require_columns(
    df: pd.DataFrame,
    required_columns: list[str],
    context: str,
    keep_extra: bool = False,
) -> pd.DataFrame:
    missing = [column for column in required_columns if column not in df.columns]
    if missing:
        raise ValueError(f"{context} is missing required columns: {missing}")
    if keep_extra:
        return df.copy()
    return df[required_columns].copy()


def to_number(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.astype(str).str.replace(",", "", regex=False), errors="coerce").fillna(0)


def add_txn_seq(df: pd.DataFrame, order_columns: list[str] | None = None) -> pd.DataFrame:
    """Number rows using source-order columns when available.

    This avoids using business fields such as txn_date, because repeated dates
    cannot preserve the physical order of transactions inside the Excel file.
    """
    out = df.copy()
    if order_columns:
        existing_order_columns = [column for column in order_columns if column in out.columns]
        if existing_order_columns:
            out = out.sort_values(existing_order_columns, kind="stable")
    out = out.reset_index(drop=True)
    out.insert(0, "txn_seq", np.arange(1, len(out) + 1, dtype=int))
    return out


def closing_balance(fact_df: pd.DataFrame) -> pd.DataFrame:
    return (
        fact_df.sort_values("txn_seq", kind="stable")
        .groupby("acc_no", as_index=False, sort=False)["balance_amount"]
        .last()
        .rename(columns={"balance_amount": "closing_balance"})
    )
