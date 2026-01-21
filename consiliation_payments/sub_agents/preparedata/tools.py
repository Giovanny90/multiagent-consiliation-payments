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

"""Tools for preparing inputs for anomaly detection."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, date
from pathlib import Path
from typing import Any, Dict, Iterable


DATA_DIR_ENV = "DATA_DIR"
RUN_FOLDER_SUFFIX = "_20_00_UTC"
RUN_FOLDER_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}_20_00_UTC$")
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _get_data_dir(data_dir: str | None = None) -> Path:
    base = data_dir or os.getenv(DATA_DIR_ENV) or "data"
    return Path(base)


def _find_latest_run_folder(data_dir: Path) -> Path:
    candidates = [
        p for p in data_dir.iterdir() if p.is_dir() and RUN_FOLDER_PATTERN.match(p.name)
    ]
    if not candidates:
        raise FileNotFoundError(f"No run folders found in {data_dir}")
    return max(candidates, key=lambda p: p.name)


def _parse_run_date(folder_name: str) -> date:
    date_part = folder_name.replace(RUN_FOLDER_SUFFIX, "")
    return datetime.strptime(date_part, "%Y-%m-%d").date()


def _parse_iso_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _normalize_text(text: str) -> str:
    return text.replace("\u2013", "-").replace("\u2014", "-")


def _extract_table_rows(text: str) -> Iterable[str]:
    for line in text.splitlines():
        if line.strip().startswith("|") and "|" in line.strip()[1:]:
            yield line


def _extract_upload_windows_by_day(text: str) -> Dict[str, Dict[str, str]]:
    windows: Dict[str, Dict[str, str]] = {}
    for row in _extract_table_rows(text):
        parts = [part.strip() for part in row.split("|") if part.strip()]
        if not parts or parts[0] not in DAY_NAMES:
            continue
        if len(parts) < 7:
            continue
        window_cell = parts[5]
        times_found = re.findall(r"\d{2}:\d{2}:\d{2}", window_cell)
        if len(times_found) >= 2:
            windows[parts[0]] = {"start": times_found[0], "end": times_found[1]}
    return windows


def _extract_lag_mode_by_day(text: str) -> Dict[str, int | None]:
    lag_modes: Dict[str, int | None] = {}
    for row in _extract_table_rows(text):
        parts = [part.strip() for part in row.split("|") if part.strip()]
        if not parts or parts[0] not in DAY_NAMES:
            continue
        if len(parts) < 7:
            continue
        lag_cell = parts[6]
        match = re.search(r"-?\d+", lag_cell)
        lag_modes[parts[0]] = int(match.group(0)) if match else None
    return lag_modes


def _parse_mode_value(cell: str) -> float | None:
    match = re.search(r"Mode:\s*([0-9,\.]+)", cell)
    if not match:
        return None
    raw = match.group(1).replace(",", "")
    try:
        return float(raw)
    except ValueError:
        return None


def _parse_median_value(cell: str) -> float | None:
    match = re.search(r"Median:\s*([0-9,\.]+)", cell)
    if not match:
        return None
    raw = match.group(1).replace(",", "")
    try:
        return float(raw)
    except ValueError:
        return None


def _extract_row_median_by_day(text: str) -> Dict[str, float]:
    medians: Dict[str, float] = {}
    for row in _extract_table_rows(text):
        parts = [part.strip() for part in row.split("|") if part.strip()]
        if not parts or parts[0] not in DAY_NAMES:
            continue
        if len(parts) < 2:
            continue
        first_metric_cell = parts[1]
        median_value = _parse_median_value(first_metric_cell)
        if median_value is not None:
            medians[parts[0]] = median_value
    return medians


def _extract_empty_allowed_by_day(text: str) -> Dict[str, bool]:
    empty_allowed: Dict[str, bool] = {}
    for row in _extract_table_rows(text):
        parts = [part.strip() for part in row.split("|") if part.strip()]
        if not parts or parts[0] not in DAY_NAMES:
            continue
        if len(parts) < 6:
            continue
        empty_cell = parts[2]
        mode_value = _parse_mode_value(empty_cell)
        empty_allowed[parts[0]] = mode_value is not None and mode_value > 0
    return empty_allowed


def _parse_cv_text(text: str) -> Dict[str, Any]:
    normalized = _normalize_text(text)
    return {
        "upload_windows_by_day": _extract_upload_windows_by_day(normalized),
        "lag_mode_by_day": _extract_lag_mode_by_day(normalized),
        "empty_allowed_by_day": _extract_empty_allowed_by_day(normalized),
        "row_median_by_day": _extract_row_median_by_day(normalized),
    }


def _load_cv(source_id: str, data_dir: Path) -> Dict[str, Any] | None:
    cv_path = data_dir / "datasource_cvs" / f"{source_id}_native.md"
    if not cv_path.exists():
        return None
    text = cv_path.read_text(encoding="utf-8", errors="ignore")
    return _parse_cv_text(text)


def prepare_inputs(
    run_date: str | None = None, data_dir: str | None = None
) -> Dict[str, Any]:
    """Load files and CV patterns for a given run date."""
    base_dir = _get_data_dir(data_dir)
    if run_date and re.match(r"^\d{4}-\d{2}-\d{2}$", run_date):
        run_folder = base_dir / f"{run_date}{RUN_FOLDER_SUFFIX}"
    else:
        run_folder = _find_latest_run_folder(base_dir)
    run_date_value = _parse_run_date(run_folder.name)
    files_payload = _load_json(run_folder / "files.json")
    last_weekday_payload = _load_json(run_folder / "files_last_weekday.json")

    prepared_sources: Dict[str, Any] = {}
    for source_id, files in files_payload.items():
        filtered_today = []
        for entry in files:
            uploaded_at = _parse_iso_datetime(entry["uploaded_at"]).date()
            if uploaded_at == run_date_value:
                filtered_today.append(entry)
        prepared_sources[source_id] = {
            "files_today": filtered_today,
            "files_last_weekday": last_weekday_payload.get(source_id, []),
            "cv": None,
        }

    for source_id in last_weekday_payload.keys():
        prepared_sources.setdefault(
            source_id,
            {"files_today": [], "files_last_weekday": last_weekday_payload[source_id], "cv": None},
        )

    for source_id in prepared_sources.keys():
        prepared_sources[source_id]["cv"] = _load_cv(source_id, base_dir)

    return {
        "run_date": run_date_value.isoformat(),
        "run_weekday": DAY_NAMES[run_date_value.weekday()],
        "run_folder": str(run_folder),
        "sources": prepared_sources,
    }
