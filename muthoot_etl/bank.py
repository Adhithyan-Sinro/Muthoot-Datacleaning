from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from .cleaning import (
    add_txn_seq,
    closing_balance,
    drop_noise_rows,
    frame_after_header,
    list_excel_files,
    read_excel_file,
    rename_by_aliases,
    require_columns,
    to_number,
)


BANK_FACT_COLUMNS = [
    "txn_seq",
    "txn_date",
    "cheque_no",
    "particulars",
    "cust_name",
    "credit_amount",
    "debit_amount",
    "balance_amount",
    "value_date",
    "branch_code",
    "branch_name",
    "acc_no",
    "txn_type",
    "label",
]

BANK_BALANCE_COLUMNS = [
    "branch_code",
    "branch_name",
    "acc_no",
    "opening_balance",
    "closing_balance",
    "label",
]


def _extract_metadata(raw: pd.DataFrame) -> dict[str, object]:
    muthoot_cols = raw.columns[raw.columns.to_series().str.contains("muthoot", case=False, na=False)]
    metadata: dict[str, object] = {"branch_code": None, "branch_name": None, "acc_no": None}

    if len(muthoot_cols) > 0:
        header_text = str(muthoot_cols[0])
        match = re.search(
            r"MUTHOOT FINANCE LTD\s+(\d+)-(.+?)\s+Bank Statement.*?Account No\s*[-:]?\s*(\d+)",
            header_text,
            re.IGNORECASE | re.DOTALL,
        )
        if match:
            metadata.update(
                {
                    "branch_code": match.group(1),
                    "branch_name": re.sub(r"[-_]+", " ", match.group(2)).strip(),
                    "acc_no": match.group(3),
                }
            )

    opening_mask = raw.astype(str).apply(
        lambda col: col.str.contains("opening", case=False, na=False), axis=0
    ).any(axis=1)
    opening_rows = (
        raw[opening_mask]
        .replace(r"^\s*$", np.nan, regex=True)
        .infer_objects(copy=False)
        .dropna(axis=1, how="all")
    )
    if not opening_rows.empty and opening_rows.shape[1] > 1:
        metadata["opening_balance"] = pd.to_numeric(
            str(opening_rows.iloc[0, 1]).replace(",", ""),
            errors="coerce",
        )
    else:
        metadata["opening_balance"] = None

    return metadata


def _read_bank_file(file_path: Path) -> tuple[pd.DataFrame, dict[str, object]]:
    raw = read_excel_file(file_path)
    metadata = _extract_metadata(raw)

    cleaned = raw.rename(
        columns={
            col: "source_dim_col"
            for col in raw.columns[raw.columns.to_series().str.contains("muthoot", case=False, na=False)]
        }
    )
    cleaned = cleaned.dropna(how="all")
    cleaned = drop_noise_rows(cleaned, r"opening|total|page")

    return cleaned.reset_index(drop=True), metadata


def clean_bank_data(bank_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    fact_rows: list[pd.DataFrame] = []
    balance_records: list[dict[str, object]] = []

    for file_order, file_path in enumerate(list_excel_files(bank_dir), start=1):
        file_rows, metadata = _read_bank_file(file_path)
        file_fact = frame_after_header(file_rows, ("date", "particulars"))
        file_fact["__source_file_order"] = file_order
        file_fact["__source_file"] = file_path.name
        for key in ("branch_code", "branch_name", "acc_no"):
            file_fact[key] = metadata.get(key)
        fact_rows.append(file_fact)
        balance_records.append(metadata)

    fact = pd.concat(fact_rows, ignore_index=True)
    fact = rename_by_aliases(
        fact,
        {
            "txn_date": ("txn_date", "date", "transaction_date"),
            "value_date": ("value_date", "value_dt"),
            "cheque_no": ("cheque_no", "chq_no", "cheque_number"),
            "particulars": ("particulars", "narration", "description"),
            "credit_amount": ("credit_amount", "credit", "cr_amount"),
            "debit_amount": ("debit_amount", "debit", "dr_amount"),
            "balance_amount": ("balance_amount", "balance"),
            "branch_code": ("branch_code",),
            "branch_name": ("branch_name",),
            "acc_no": ("acc_no", "account_no", "account_number"),
        },
    )

    required_without_derived = [
        "txn_date",
        "particulars",
        "credit_amount",
        "debit_amount",
        "balance_amount",
        "value_date",
        "branch_code",
        "branch_name",
        "acc_no",
    ]
    fact = require_columns(fact, required_without_derived, "Bank fact", keep_extra=True)

    fact["txn_date"] = pd.to_datetime(fact["txn_date"], errors="coerce").dt.date
    fact["value_date"] = pd.to_datetime(fact["value_date"], errors="coerce").dt.date
    fact = fact[fact["txn_date"].notna()].reset_index(drop=True)

    for column in ("credit_amount", "debit_amount", "balance_amount"):
        fact[column] = to_number(fact[column])

    fact["txn_type"] = np.select(
        [fact["credit_amount"] > 0, fact["debit_amount"] > 0],
        ["cr", "dr"],
        default=None,
    )
    extracted = fact["particulars"].astype(str).str.extract(r"--(\d{6})\s+(.+)$")
    if "cheque_no" not in fact.columns:
        fact["cheque_no"] = extracted[0]
    else:
        fact["cheque_no"] = fact["cheque_no"].fillna(extracted[0])
    fact["cust_name"] = extracted[1]
    fact["label"] = "Bank"
    fact = add_txn_seq(fact, ["__source_file_order", "__source_row_no"])
    fact = require_columns(fact, BANK_FACT_COLUMNS, "Bank fact")

    balances = pd.DataFrame(balance_records)
    balances = balances.merge(closing_balance(fact), on="acc_no", how="left")
    balances["label"] = "Bank"
    balances = require_columns(balances, BANK_BALANCE_COLUMNS, "Bank balance")

    return fact, balances
