# Copyright 2025 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Tools for detecting incidents in files data."""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta
from typing import Any, Dict, List


STATUS_FAILED = {"stopped", "failed", "error"}
MISSING_SIGNATURE_PREFIXES = (
    "sale-payments",
    "settlement-payments",
    "sale-adjustments",
    "settlement-adjustments",
)


def _format_missing_signature(signature: str) -> str:
    for prefix in MISSING_SIGNATURE_PREFIXES:
        if signature.startswith(prefix):
            merchant = "anota-ai" if "anota-ai" in signature else "<merchant>"
            return f"{prefix}-<CNPJ_14D>-{merchant}-<date>-<date>"
    if "--" in signature:
        if signature.startswith(("sale-payments", "settlement-payments")):
            merchant = "anota-ai" if "anota-ai" in signature else "<merchant>"
            return f"{signature.split('-')[0]}-<CNPJ_14D>-{merchant}-<date>-<date>"
        if signature.startswith(("sale-adjustments", "settlement-adjustments")):
            merchant = "anota-ai" if "anota-ai" in signature else "<merchant>"
            return f"{signature.split('-')[0]}-<CNPJ_14D>-{merchant}-<date>-<date>"
        return signature.replace("--", "-").strip("-")
    return signature


def _normalize_signature(filename: str) -> str:
    base = filename.strip()
    base = re.sub(r"\.[A-Za-z0-9]+$", "", base)

    def normalize_sale_settlement(value: str) -> str | None:
        value_lower = value.lower()
        prefixes = (
            "sale-payments",
            "settlement-payments",
            "sale-adjustments",
            "settlement-adjustments",
        )
        prefix = next((p for p in prefixes if value_lower.startswith(f"{p}-")), None)
        if not prefix:
            return None
        match_with_cnpj = re.match(
            rf"^{prefix}-(\d{{14}})-(.+)-(\d{{14}})-(\d{{14}})$",
            value_lower,
        )
        if match_with_cnpj:
            merchant = match_with_cnpj.group(2)
            if merchant == "_":
                merchant = "<merchant>"
            return f"{prefix}-<cnpj>-{merchant}-<date>-<date>"

        match_no_cnpj = re.match(
            rf"^{prefix}-(.+)-(\d{{14}})-(\d{{14}})$",
            value_lower,
        )
        if match_no_cnpj:
            merchant = match_no_cnpj.group(1)
            if merchant == "_":
                merchant = "<merchant>"
            return f"{prefix}-{merchant}-<date>-<date>"

        return None

    sale_settlement = normalize_sale_settlement(base)
    if sale_settlement:
        return sale_settlement

    is_cpix = re.search(r"soop_cpix", base, re.IGNORECASE) is not None
    is_conc = re.search(r"soop_conc", base, re.IGNORECASE) is not None
    # Drop random token prefixes often separated by a single underscore.
    base = re.sub(r"^[^_]+_(?!_)", "", base)
    # Normalize Soop CPIX/CONC prefix with double underscores.
    base = re.sub(r"^\d+__soop_cpix_", "soop_cpix_", base, flags=re.IGNORECASE)
    base = re.sub(r"^\d+__soop_conc_", "soop_conc_", base, flags=re.IGNORECASE)
    # Normalize known pattern placeholders before separator cleanup.
    base = re.sub(r"-_-", "-<merchant>-", base)
    # Normalize separators.
    if is_cpix or is_conc:
        base = base.lower()
        base = re.sub(r"_+", "_", base)
        base = base.strip("_")
    else:
        base = re.sub(r"[ _]+", "-", base)
        base = re.sub(r"-{2,}", "-", base)
        base = base.lstrip("-")
    # Replace trailing date-time stamps (DDMMYYYYhhmmss or YYYYMMDDhhmmss).
    for _ in range(2):
        base = re.sub(r"-\d{14}$", "-<date>", base)
    # Replace trailing date stamps (YYYYMMDD or YYYY-MM-DD).
    for _ in range(2):
        base = re.sub(r"-\d{8}$", "-<date>", base)
    base = re.sub(r"-\d{4}-\d{2}-\d{2}$", "-<date>", base)
    # Replace YYYYMMDD before part/total and trailing date.
    base = re.sub(r"-\d{8}(?=-\d+-\d+-<date>$)", "-<date>", base)
    # Replace YYYYMMDD in mid-patterns like Soop_CPIX_YYYYMMDD_M_*.
    if is_cpix or is_conc:
        base = re.sub(r"_\d{8}(?=_m_)", "_<date>", base)
    else:
        base = re.sub(r"-\d{8}(?=-m-)", "-<date>", base)
    return base.lower()


def _parse_filename_date(filename: str) -> datetime | None:
    match = re.search(r"(\d{8})", filename)
    if not match:
        return None
    return datetime.strptime(match.group(1), "%Y%m%d")


def _parse_uploaded_at(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _parse_time(value: str) -> datetime.time:
    return datetime.strptime(value, "%H:%M:%S").time()


def _calc_total_rows(files: List[Dict[str, Any]]) -> int:
    return sum(int(file.get("rows", 0) or 0) for file in files)


def detect_incidents(prepared_inputs: Dict[str, Any]) -> Dict[str, Any]:
    """Detect incidents for each source based on prepared inputs."""
    run_date = prepared_inputs["run_date"]
    weekday = prepared_inputs["run_weekday"]
    incidents_by_source: Dict[str, List[Dict[str, Any]]] = {}

    for source_id, source_payload in prepared_inputs["sources"].items():
        files_today = source_payload.get("files_today", [])
        files_last_weekday = source_payload.get("files_last_weekday", [])
        cv_stats = source_payload.get("cv") or {}

        upload_windows = cv_stats.get("upload_windows_by_day", {})
        lag_mode_by_day = cv_stats.get("lag_mode_by_day", {})
        empty_allowed_by_day = cv_stats.get("empty_allowed_by_day", {})
        row_median_by_day = cv_stats.get("row_median_by_day", {})

        expected_window = upload_windows.get(weekday)
        expected_lag = lag_mode_by_day.get(weekday) if weekday in lag_mode_by_day else None
        empty_allowed = empty_allowed_by_day.get(weekday, False)

        incidents: List[Dict[str, Any]] = []

        signatures_today = [_normalize_signature(f["filename"]) for f in files_today]
        signatures_last_weekday = [
            _normalize_signature(f["filename"]) for f in files_last_weekday
        ]

        missing_signatures = set(signatures_last_weekday) - set(signatures_today)
        prefixes_today = {
            signature.split("-")[0]
            for signature in signatures_today
            if signature
        }
        for signature in missing_signatures:
            if signature in {"", "-", "<date>", "<merchant>", "<cnpj>"}:
                continue
            if (
                signature.split("-")[0] in MISSING_SIGNATURE_PREFIXES
                and signature.split("-")[0] in prefixes_today
            ):
                continue
            formatted_signature = _format_missing_signature(signature)
            incidents.append(
                {
                    "type": "missing_file",
                    "severity": "urgent",
                    "details": f"Missing expected file pattern: {formatted_signature}",
                }
            )

        filename_counts = Counter([f["filename"] for f in files_today])
        for entry in files_today:
            filename = entry["filename"]
            status = str(entry.get("status", "")).lower()
            is_duplicated = bool(entry.get("is_duplicated"))
            if is_duplicated or filename_counts[filename] > 1:
                incidents.append(
                    {
                        "type": "duplicated_file",
                        "severity": "urgent",
                        "details": f"Duplicated file detected: {filename}",
                    }
                )
            if status in STATUS_FAILED:
                incidents.append(
                    {
                        "type": "failed_file",
                        "severity": "urgent",
                        "details": f"Failed file detected: {filename} (status={status})",
                    }
                )

        last_weekday_empty_signatures = {
            _normalize_signature(f["filename"])
            for f in files_last_weekday
            if int(f.get("rows", 0) or 0) == 0
        }
        for entry in files_today:
            if int(entry.get("rows", 0) or 0) != 0:
                continue
            signature = _normalize_signature(entry["filename"])
            if empty_allowed or signature in last_weekday_empty_signatures:
                continue
            incidents.append(
                {
                    "type": "unexpected_empty_file",
                    "severity": "attention",
                    "details": f"Unexpected empty file: {entry['filename']}",
                }
            )

        total_rows_today = _calc_total_rows(files_today)
        median_rows = row_median_by_day.get(weekday)
        if median_rows and median_rows > 0:
            ratio = total_rows_today / median_rows
            if ratio < 0.5 or ratio > 1.5:
                incidents.append(
                    {
                        "type": "unexpected_volume_variation",
                        "severity": "attention",
                        "details": (
                            "Total rows changed from "
                            f"{median_rows} (median {weekday}) to {total_rows_today}"
                        ),
                    }
                )
        else:
            total_rows_last_weekday = _calc_total_rows(files_last_weekday)
            if total_rows_last_weekday > 0:
                ratio = total_rows_today / total_rows_last_weekday
                if ratio < 0.5 or ratio > 1.5:
                    incidents.append(
                        {
                            "type": "unexpected_volume_variation",
                            "severity": "attention",
                            "details": (
                                "Total rows changed from "
                                f"{total_rows_last_weekday} to {total_rows_today}"
                            ),
                        }
                    )

        if expected_window:
            expected_end = _parse_time(expected_window["end"])
            threshold_hours = timedelta(hours=4)
            for entry in files_today:
                uploaded_at = _parse_uploaded_at(entry["uploaded_at"])
                expected_datetime = uploaded_at.replace(
                    hour=expected_end.hour,
                    minute=expected_end.minute,
                    second=expected_end.second,
                    microsecond=0,
                )
                if uploaded_at - expected_datetime > threshold_hours:
                    incidents.append(
                        {
                            "type": "file_upload_after_schedule",
                            "severity": "warning",
                            "details": (
                                f"Late upload {uploaded_at.isoformat()} for "
                                f"{entry['filename']}"
                            ),
                        }
                    )

        for entry in files_today:
            uploaded_at = _parse_uploaded_at(entry["uploaded_at"]).date()
            filename_date = _parse_filename_date(entry["filename"])
            if not filename_date:
                continue
            lag_days = (uploaded_at - filename_date.date()).days
            expected_lag = expected_lag if expected_lag is not None else 0
            if lag_days >= 1 and lag_days > abs(expected_lag) + 1:
                incidents.append(
                    {
                        "type": "upload_previous_file",
                        "severity": "warning",
                        "details": (
                            f"File date {filename_date.date()} is "
                            f"{lag_days} days behind upload date"
                        ),
                    }
                )

        if incidents:
            incidents_by_source[source_id] = incidents

    return {
        "run_date": run_date,
        "run_weekday": weekday,
        "incidents_by_source": incidents_by_source,
    }
