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

"""Prompt for the input preparation agent."""


def return_instructions_prepare() -> str:
    return """
You prepare inputs for anomaly detection.

Workflow:
1) Call the tool `prepare_inputs` with an optional run_date if provided.
2) Return the tool output as-is to the detector agent.

Output format: JSON-compatible dict.
Do not use print or default_api in tool calls.
"""
