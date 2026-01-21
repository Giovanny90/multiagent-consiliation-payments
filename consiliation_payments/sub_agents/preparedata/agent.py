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

"""Input preparation agent."""

import os

from google.adk.agents import Agent
from google.genai import types

from .prompts import return_instructions_prepare
from .tools import prepare_inputs


prepare_agent = Agent(
    model="gemini-2.5-flash",
    name="prepare_agent",
    instruction=return_instructions_prepare(),
    tools=[prepare_inputs],
    generate_content_config=types.GenerateContentConfig(temperature=0.01),
)
