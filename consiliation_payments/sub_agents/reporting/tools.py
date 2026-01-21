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

"""Tools for consolidating the final report."""

from __future__ import annotations

import os
from typing import Any, Dict, List

from google.adk.tools import ToolContext
from google.adk.tools.mcp_tool import MCPToolset
from mcp import StdioServerParameters

from ..detectanomalies.tools import _format_missing_signature


def _classify_source(incidents: List[Dict[str, Any]]) -> str:
    urgent_count = sum(1 for incident in incidents if incident["severity"] == "urgent")
    attention_like_count = sum(
        1
        for incident in incidents
        if incident["severity"] in ("attention", "warning")
    )
    if urgent_count > 1 or attention_like_count > 3:
        return "URGENTE"
    if incidents:
        return "REQUIERE ATENCION"
    return "TODO BIEN"


def _recommendations(incidents: List[Dict[str, Any]]) -> List[str]:
    recs = []
    if any(inc["type"] == "missing_file" for inc in incidents):
        recs.append("Verificar caida de origen y reintentar la entrega.")
    if any(inc["type"] in ("duplicated_file", "failed_file") for inc in incidents):
        recs.append("Revisar proceso de ingestia y logs de errores.")
    if any(inc["type"] == "unexpected_empty_file" for inc in incidents):
        recs.append("Validar extraccion y confirmar si el volumen cero era esperado.")
    if any(inc["type"] == "unexpected_volume_variation" for inc in incidents):
        recs.append("Comparar con patrones del mismo dia de semana.")
    if any(inc["type"] == "file_upload_after_schedule" for inc in incidents):
        recs.append("Ajustar ventanas de carga o notificar retraso.")
    if any(inc["type"] == "upload_previous_file" for inc in incidents):
        recs.append("Confirmar si la carga historica fue manual.")
    return recs


def _render_report(report_payload: Dict[str, Any]) -> str:
    summary_text = report_payload["summary_text"]
    sources = report_payload["sources"]
    run_date = report_payload["run_date"]
    weekday = report_payload["run_weekday"]

    lines = [
        f"# Reporte consolidado ({run_date}, {weekday})",
        "",
        summary_text,
        "",
        "## Hallazgos por fuente",
    ]
    for source_id, payload in sources.items():
        lines.append(f"- Fuente {source_id} ({payload['severity']})")
        incidents = payload["incidents"]
        if not incidents:
            lines.append("  - Sin incidentes.")
        else:
            for incident in incidents:
                lines.append(f"  - {incident['type']}: {incident['details']}")
        recs = payload["recommendations"]
        if recs:
            lines.append("  - Recomendaciones:")
            for rec in recs:
                lines.append(f"    - {rec}")
        lines.append("")
    return "\n".join(lines).strip()


def _extract_first_chat_id(result: Any) -> str | None:
    if isinstance(result, list) and result:
        first = result[0]
        if isinstance(first, dict):
            return first.get("id") or first.get("chat_id") or first.get("peer_id")
    if isinstance(result, dict):
        for key in ("chats", "data", "result"):
            value = result.get(key)
            if isinstance(value, list) and value:
                first = value[0]
                if isinstance(first, dict):
                    return (
                        first.get("id")
                        or first.get("chat_id")
                        or first.get("peer_id")
                    )
    return None


async def send_report_telegram(
    report_markdown: str,
    tool_context: ToolContext,
) -> Dict[str, Any]:
    """Send the consolidated report to the first Telegram chat."""
    api_id = os.getenv("TELEGRAM_API_ID")
    api_hash = os.getenv("TELEGRAM_API_HASH")
    session_string = os.getenv("TELEGRAM_SESSION_STRING")
    session_name = os.getenv("TELEGRAM_SESSION_NAME")
    server_path = os.getenv(
        "TELEGRAM_MCP_PATH",
        "/mnt/c/Users/gmadero/Documents/mcpservers/whatsapp/telegram-mcp/main.py",
    )
    if not api_id or not api_hash or not (session_string or session_name):
        return {"error": "Missing TELEGRAM_* environment variables."}

    env = {
        "TELEGRAM_API_ID": api_id,
        "TELEGRAM_API_HASH": api_hash,
    }
    if session_string:
        env["TELEGRAM_SESSION_STRING"] = session_string
    if session_name:
        env["TELEGRAM_SESSION_NAME"] = session_name

    toolset = MCPToolset(
        connection_params=StdioServerParameters(
            command="uv",
            args=["--directory",server_path,"run","main.py"],
            env=env,
        ),
        tool_filter=["get_chats", "send_message"],
    )

    try:
        tools = await toolset.get_tools()
        tools_by_name = {tool.name: tool for tool in tools}
        if "get_chats" not in tools_by_name or "send_message" not in tools_by_name:
            return {"error": "Telegram MCP tools not available."}
        chats_result = await tools_by_name["get_chats"].run_async(
            args={}, tool_context=tool_context
        )
        chat_id = _extract_first_chat_id(chats_result)
        if not chat_id:
            return {"error": "No chats returned by get_chats."}
        send_result = await tools_by_name["send_message"].run_async(
            args={"chat_id": chat_id, "text": report_markdown},
            tool_context=tool_context,
        )
        return {"chat_id": chat_id, "result": send_result}
    finally:
        await toolset.close()

def consolidate_report(
    incidents_payload: Dict[str, Any], prepared_inputs: Dict[str, Any]
) -> Dict[str, Any]:
    """Consolidate incidents into a report with severity per source."""
    incidents_by_source = incidents_payload.get("incidents_by_source", {})
    report_sources: Dict[str, Any] = {}

    for source_id, source_payload in prepared_inputs["sources"].items():
        incidents = incidents_by_source.get(source_id, [])
        normalized_incidents = []
        for incident in incidents:
            if (
                incident.get("type") == "missing_file"
                and isinstance(incident.get("details"), str)
                and incident["details"].startswith("Missing expected file pattern: ")
            ):
                raw = incident["details"].split("Missing expected file pattern: ", 1)[1]
                normalized = _format_missing_signature(raw)
                normalized_incidents.append(
                    {**incident, "details": f"Missing expected file pattern: {normalized}"}
                )
            else:
                normalized_incidents.append(incident)
        severity = _classify_source(incidents) if incidents else "TODO BIEN"
        report_sources[source_id] = {
            "severity": severity,
            "incidents": normalized_incidents,
            "recommendations": _recommendations(incidents),
        }

    summary = {
        "urgent_sources": [
            source_id
            for source_id, payload in report_sources.items()
            if payload["severity"] == "URGENTE"
        ],
        "attention_sources": [
            source_id
            for source_id, payload in report_sources.items()
            if payload["severity"] == "REQUIERE ATENCION"
        ],
        "healthy_sources": [
            source_id
            for source_id, payload in report_sources.items()
            if payload["severity"] == "TODO BIEN"
        ],
    }

    summary_text = (
        "Summary\n"
        f"URGENTE: {len(summary['urgent_sources'])} | "
        f"REQUIERE_ATENCION: {len(summary['attention_sources'])} | "
        f"TODO_BIEN: {len(summary['healthy_sources'])}"
    )

    return {
        "run_date": prepared_inputs["run_date"],
        "run_weekday": prepared_inputs["run_weekday"],
        "summary": summary,
        "summary_text": summary_text,
        "sources": report_sources,
        "report_markdown": _render_report(
            {
                "run_date": prepared_inputs["run_date"],
                "run_weekday": prepared_inputs["run_weekday"],
                "summary_text": summary_text,
                "sources": report_sources,
            }
        ),
    }
