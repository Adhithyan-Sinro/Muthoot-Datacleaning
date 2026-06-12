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


LEDGER_FACT_COLUMNS = [
    "txn_seq",
    "txn_date",
    "vh_no",
    "type",
    "cheque_no",
    "cust_name",
    "particulars",
    "credit_amount",
    "debit_amount",
    "balance_amount",
    "balance_type",
    "branch_code",
    "branch_name",
    "acc_no",
    "txn_type",
    "label",
]

LEDGER_BALANCE_COLUMNS = [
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
        branch_match = re.search(r"Branch:\s+(.+?)-(\d+)\s*$", header_text, re.IGNORECASE | re.MULTILINE)
        if branch_match:
            metadata.update(
                {
                    "branch_code": branch_match.group(2),
                    "branch_name": re.sub(r"\s*-\s*", " ", branch_match.group(1)).strip(),
                }
            )

    account_matches = (
        raw.apply(lambda col: col.astype(str).str.extract(r"^(Account:.+)", expand=False))
        .stack()
        .dropna()
        .unique()
    )
    if len(account_matches) > 0:
        account_match = re.search(r"-(\d+)$", str(account_matches[0]))
        if account_match:
            metadata["acc_no"] = account_match.group(1)

    opening_mask = raw.astype(str).apply(
        lambda col: col.str.contains("opening", case=False, na=False), axis=0
    ).any(axis=1)
    opening_rows = (
        raw[opening_mask]
        .replace(r"^\s*$", np.nan, regex=True)
        .infer_objects(copy=False)
        .dropna(axis=1, how="all")
    )
    if not opening_rows.empty and opening_rows.shape[1] > 4:
        metadata["opening_balance"] = pd.to_numeric(
            str(opening_rows.iloc[0, 4]).replace(",", ""),
            errors="coerce",
        )
    else:
        metadata["opening_balance"] = None

    return metadata


def _read_ledger_file(file_path: Path) -> tuple[pd.DataFrame, dict[str, object]]:
    raw = read_excel_file(file_path)
    metadata = _extract_metadata(raw)

    cleaned = raw.rename(
        columns={
            col: "source_dim_col"
            for col in raw.columns[raw.columns.to_series().str.contains("muthoot", case=False, na=False)]
        }
    )
    cleaned = cleaned.replace(r"^\s*$", np.nan, regex=True).infer_objects(copy=False)
    cleaned = cleaned.dropna(axis=1, how="all")
    cleaned = drop_noise_rows(cleaned, r"total|opening|balance as on|page|ledger|account:")

    return cleaned.reset_index(drop=True), metadata


def clean_ledger_data(ledger_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    fact_rows: list[pd.DataFrame] = []
    balance_records: list[dict[str, object]] = []

    for file_order, file_path in enumerate(list_excel_files(ledger_dir), start=1):
        file_rows, metadata = _read_ledger_file(file_path)
        file_fact = frame_after_header(file_rows, ("date", "debit", "credit"))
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
            "vh_no": ("vh_no", "vhno", "voucher_no", "voucher_number"),
            "type": ("type", "voucher_type"),
            "cheque_no": ("cheque_no", "chq_no", "cheque_number"),
            "particulars": ("particulars", "narration", "description"),
            "credit_amount": ("credit_amount", "credit", "cr_amount"),
            "debit_amount": ("debit_amount", "debit", "dr_amount"),
            "balance": ("balance",),
            "branch_code": ("branch_code",),
            "branch_name": ("branch_name",),
            "acc_no": ("acc_no", "account_no", "account_number"),
        },
    )

    fact = require_columns(
        fact,
        [
            "txn_date",
            "vh_no",
            "type",
            "cheque_no",
            "particulars",
            "credit_amount",
            "debit_amount",
            "balance",
            "branch_code",
            "branch_name",
            "acc_no",
        ],
        "Ledger fact",
        keep_extra=True,
    )

    fact[["balance_amount", "balance_type"]] = (
        fact["balance"].astype(str).str.strip().str.extract(r"([\d,]+\.?\d*)\s*(Cr|Dr)", flags=re.IGNORECASE)
    )
    fact = fact.drop(columns=["balance"])
    fact["balance_type"] = fact["balance_type"].str.upper()
    fact["cust_name"] = None

    fact["txn_date"] = pd.to_datetime(fact["txn_date"], errors="coerce").dt.date
    fact = fact[fact["txn_date"].notna()].reset_index(drop=True)

    for column in ("credit_amount", "debit_amount", "balance_amount"):
        fact[column] = to_number(fact[column])

    fact["txn_type"] = np.select(
        [fact["credit_amount"] > 0, fact["debit_amount"] > 0],
        ["cr", "dr"],
        default=None,
    )
    fact["label"] = "Ledger"
    fact = add_txn_seq(fact, ["__source_file_order", "__source_row_no"])
    fact = require_columns(fact, LEDGER_FACT_COLUMNS, "Ledger fact")

    balances = pd.DataFrame(balance_records)
    balances = balances.merge(closing_balance(fact), on="acc_no", how="left")
    balances["label"] = "Ledger"
    balances = require_columns(balances, LEDGER_BALANCE_COLUMNS, "Ledger balance")

    return fact, balances
