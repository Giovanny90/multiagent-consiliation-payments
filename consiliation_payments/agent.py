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

"""Root agent for consolidated incident reporting."""

import os
from datetime import date

from google.adk.agents import Agent
from google.genai import types

from .prompts import return_instructions_root
from .tools import call_detect_agent, call_prepare_agent, call_reporting_agent


root_agent = Agent(
    model="gemini-2.5-flash",
    name="incident_report_agent",
    instruction=return_instructions_root(),
    global_instruction=(
        f"""
        You are a data quality monitoring agent.
        Today is "2025-09-08".
        """
    ),
    tools=[call_prepare_agent, call_detect_agent, call_reporting_agent],
    generate_content_config=types.GenerateContentConfig(temperature=0.01),
)
