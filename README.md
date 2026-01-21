# Incident Reporting Agent

This project implements an incident detection and consolidated reporting agent
for daily file processing. It prepares daily inputs, detects anomalies by source,
and produces a report with severity, findings, and recommendations.

## What the Agent Does

1. **Prepare Inputs (call_prepare_agent)**
   - Loads daily execution folder `data/YYYY-MM-DD_20_00_UTC`.
   - Filters `files.json` to files uploaded on that execution date.
   - Loads `files_last_weekday.json` for weekday baselines.
   - Parses CV markdown for per-source patterns (upload window, lag, empty policy, row median by weekday).

2. **Detect Incidents (call_detect_agent)**
   - Missing files: compares normalized filename patterns between last weekday and today.
   - Duplicates / failed: `is_duplicated` or status in failed/stopped/error.
   - Unexpected empty files: `rows == 0` unless empty is allowed by CV or seen empty in last weekday.
   - Volume variation: compares total rows vs weekday median from CV (fallback to last_weekday totals).
   - Upload after schedule: more than +4 hours from expected window (warning).
   - Upload of previous period: filename date lags beyond expected lag (warning).

3. **Consolidate Report (call_reporting_agent)**
   - Classifies severity per source:
     - URGENTE: >1 urgent OR >3 attention-like incidents.
     - REQUIERE ATENCION: any incident not meeting URGENTE.
     - TODO BIEN: no incidents.
   - Generates:
     - `Summary`
     - `URGENTE: X | REQUIERE_ATENCION: Y | TODO_BIEN: Z`
   - Returns report payload with summary, recommendations, and per-source incidents.

## Subagent Summary

**Prepare Subagent**
- Loads `files.json` for the selected run date and filters by `uploaded_at`.
- Loads `files_last_weekday.json` for weekday baselines.
- Parses CV markdowns to extract:
  - upload windows per day
  - lag mode per day
  - empty policy per day
  - row medians per day

**Detect Subagent**
- Builds normalized filename signatures per source.
- Detects:
  - missing files by comparing last weekday vs today
  - duplicated/failed files from status flags
  - unexpected empty files (unless allowed by CV)
  - volume anomalies using weekday medians
  - late uploads (+4 hours from expected window)
  - previous period uploads (lag beyond expected)

**Reporting Subagent**
- Classifies severity per source:
  - URGENTE: >1 urgent OR >3 attention-like
  - REQUIERE ATENCION: any incident not meeting URGENTE
  - TODO BIEN: no incidents
- Builds a summary line and consolidates recommendations.
- Produces `report_markdown` for the final response and optional notifications.

## Pipeline Diagram

```text
            +------------------------+
            | Root Orchestrator      |
            | (consiliation_payments)|
            +-----------+------------+
                        |
                        v
            +------------------------+
            | Prepare Subagent       |
            | call_prepare_agent     |
            | - load daily folder    |
            | - filter uploaded_at   |
            | - load last_weekday    |
            | - parse CV patterns    |
            +-----------+------------+
                        |
                        v
            +------------------------+
            | Detect Subagent        |
            | call_detect_agent      |
            | - missing files        |
            | - duplicates/failed    |
            | - unexpected empty     |
            | - volume variation     |
            | - late uploads         |
            | - previous period      |
            +-----------+------------+
                        |
                        v
            +------------------------+
            | Reporting Subagent     |
            | call_reporting_agent   |
            | - severity per source  |
            | - summary + recs       |
            | - report_markdown      |
            +-----------+------------+
                        |
                        v
            +------------------------+
            | Final Report           |
            +------------------------+
```

## Repo Structure

- Root agent prompt: `consiliation_payments/prompts.py`
- Root agent: `consiliation_payments/agent.py`
- Orchestrator tools:
  - `consiliation_payments/tools.py` (call_prepare_agent, call_detect_agent, call_reporting_agent)
- Input preparation:
  - `consiliation_payments/sub_agents/preparedata/tools.py`
  - Parses CVs and daily datasets
- Incident detection:
  - `consiliation_payments/sub_agents/detectanomalies/tools.py`
  - Applies rules and filename normalization
- Report consolidation:
  - `consiliation_payments/sub_agents/reporting/tools.py`

## Pattern Normalization Notes

To avoid false missing alerts, filename normalization handles:

- Soop CPIX/CONC: preserves underscore pattern and replaces YYYYMMDD in
  `*_YYYYMMDD_M_*` with `<date>`.
- Sale/Settlement/Adjustments: supports optional 14-digit CNPJ and merchant
  segment (`_` or `anota-ai`), normalizing to:
  - `sale-payments-<CNPJ_14D>-<merchant>-<date>-<date>`
  - `settlement-payments-<CNPJ_14D>-<merchant>-<date>-<date>`
  - `sale-adjustments-<CNPJ_14D>-<merchant>-<date>-<date>`
  - `settlement-adjustments-<CNPJ_14D>-<merchant>-<date>-<date>`

## Running the Agent

From the repo root:

```bash
poetry run adk run consiliation_payments
```

Example prompt:
```
Genera el reporte consolidado para 2025-09-08
```

## Chatting With the Agent

1) Start the CLI:
```bash
poetry run adk run consiliation_payments
```
2) Type a request, for example:
```
Genera el reporte consolidado para 2025-09-08
```
3) The agent will execute the 3-step pipeline and return the consolidated report.

To use the web UI:
```bash
poetry run adk web
```
Select `consiliation_payments` in the dropdown and chat in the UI.

## Installation Steps

1) Install Poetry if you do not have it:
   - https://python-poetry.org/docs/
2) Install dependencies:
```bash
poetry install
```
3) Create your `.env`:
   - Copy `.env.example` to `.env` and fill values.
4) Run the agent:
```bash
poetry run adk run consiliation_payments
```

## Data Expectations

- Daily runs live under: `data/YYYY-MM-DD_20_00_UTC/`
  - `files.json`: full file list (filter by uploaded_at == run date)
  - `files_last_weekday.json`: previous weekday reference
- CVs live under: `data/datasource_cvs/<source_id>_native.md`
  - Used for upload windows, lag expectations, empty policy, and weekday medians

## Environment Variables

Required:
- `ROOT_AGENT_MODEL`: LLM model name for the root agent (example: `gemini-2.5-flash`).
- `GOOGLE_GENAI_USE_VERTEXAI`: Set `1` for Vertex AI backend or `0` for ML Dev backend.
- `GOOGLE_CLOUD_PROJECT`: Google Cloud project used by Vertex AI.
- `GOOGLE_CLOUD_LOCATION`: Google Cloud region for Vertex AI (example: `us-central1`).

Optional:
- `DATA_DIR`: Base path for local datasets (default: `data`).

Telegram (optional):
- `TELEGRAM_API_ID`: Telegram API ID for MCP server auth.
- `TELEGRAM_API_HASH`: Telegram API hash for MCP server auth.
- `TELEGRAM_SESSION_STRING` or `TELEGRAM_SESSION_NAME`: One is required to authenticate a session.
- `TELEGRAM_MCP_PATH`: Path to the MCP server entrypoint (default set in code).
- `TELEGRAM_NOTIFY`: Set to `1` to enable Telegram notifications.

## Known Gaps (Future Work)

- Entity-level rules from CV "Entity Statistics by Day" are not yet applied.
- Percentile thresholds (p10/p90) are not used if present in CVs.
- Payment-level anomalies require additional fields beyond current file metadata.

## MCP Integration

Configured MCP:
- https://github.com/chigwell/telegram-mcp

Used for Telegram messaging to send the consolidated report.
