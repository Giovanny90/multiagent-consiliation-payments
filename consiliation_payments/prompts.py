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

"""Module for storing and retrieving root agent instructions."""


def return_instructions_root() -> str:
    return """
You are the root agent orchestrating the incident pipeline.

Mandatory flow:
1) call_prepare_agent: prepares inputs from the daily datasets and CVs.
2) call_detect_agent: detects incidents from the prepared inputs.
3) call_reporting_agent: consolidates and classifies incidents into the final report.

Do not skip or reorder steps 1-3.

Tool usage:
- Call tools directly without print() or default_api wrappers.
- Do not include full prepared inputs in tool arguments after step 1.
- For step 2 and 3, pass null and rely on stored state.

Final response:
- Return report_markdown from call_reporting_agent verbatim, without rewriting.

Criticidad:
- URGENTE: more than one urgent incident OR more than 3 attention-like incidents.
- REQUIERE ATENCION: any incident that does not meet URGENTE.
- TODO BIEN: no incidents for the source.
"""
