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

"""Top level tools for the incident pipeline."""

from __future__ import annotations

import os

from google.adk.tools import ToolContext

from .sub_agents.preparedata.tools import prepare_inputs
from .sub_agents.detectanomalies.tools import detect_incidents
from .sub_agents.reporting.tools import consolidate_report, send_report_telegram



async def call_prepare_agent(
    run_date: str | None,
    tool_context: ToolContext,
):
    """Tool to call input preparation agent."""
    if "incidents" in tool_context.state:
        del tool_context.state["incidents"]
    if "report" in tool_context.state:
        del tool_context.state["report"]
    prep_output = prepare_inputs(run_date=run_date)
    tool_context.state["prepared_inputs"] = prep_output
    return {"status": "prepared", "run_date": prep_output.get("run_date")}


async def call_detect_agent(
    prepared_inputs: dict | None,
    tool_context: ToolContext,
):
    """Tool to call incident detection agent."""
    if "report" in tool_context.state:
        del tool_context.state["report"]
    if not prepared_inputs:
        prepared_inputs = tool_context.state.get("prepared_inputs")
    detect_output = detect_incidents(prepared_inputs)
    tool_context.state["incidents"] = detect_output
    return {"status": "detected", "run_date": detect_output.get("run_date")}


async def call_reporting_agent(
    incidents_payload: dict | None,
    prepared_inputs: dict | None,
    tool_context: ToolContext,
):
    """Tool to call reporting agent."""
    if not incidents_payload:
        incidents_payload = tool_context.state.get("incidents")
    if not prepared_inputs:
        prepared_inputs = tool_context.state.get("prepared_inputs")
    report_output = consolidate_report(incidents_payload, prepared_inputs)
    if os.getenv("TELEGRAM_NOTIFY", "") == "1":
        report_output["telegram_notification"] = await send_report_telegram(
            report_output["report_markdown"], tool_context
        )
    tool_context.state["report"] = report_output
    return report_output

