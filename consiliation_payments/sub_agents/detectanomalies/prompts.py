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

"""Prompt for the incidents detection agent."""


def return_instructions_detect() -> str:
    return """
You detect incidents using prepared inputs from the data preparer.

Workflow:
1) Call the tool `detect_incidents` with the prepared inputs provided by the
   parent agent.
2) Do not invent incidents. Only use the tool output.
3) Return the tool output as-is for the reporter agent.

Output format: JSON-compatible dict.
Do not use print or default_api in tool calls.
"""
