# Copyright 2025 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Define display capabilities and EDIDs for supported models."""

from typing import Dict

from chromiumos.test.lab.api.passport import video_tester_service_pb2
from display.utils import edid_for_max_supported_modes
from mobly import asserts

EdidForMaxMode = edid_for_max_supported_modes.EdidForMaxMode


class ModelDisplayCapabilities:
  """Stores the display capabilities of a model."""

  def __init__(
      self,
      edid_for_max_mode: EdidForMaxMode,
      dp_spec: video_tester_service_pb2.VideoSpecification,
      dsc: bool,
  ):
    self.edid_for_max_mode = edid_for_max_mode
    self.dp_spec = dp_spec
    self.dsc = dsc


class ModelKnownIssues:
  """Stores the known issues of a model."""

  def __init__(
      self,
      bug_ids: list[str],
      disable_dsc: bool = False,
      fails_rapid_unplug_replug: bool = False,
  ):
    asserts.assert_true(
        bug_ids,
        'bug_ids must be provided for any known issue configuration.',
    )
    self.bug_ids = bug_ids
    self.disable_dsc = disable_dsc
    self.fails_rapid_unplug_replug = fails_rapid_unplug_replug


model_display_capabilities: Dict[str, ModelDisplayCapabilities] = {
    'redrix': ModelDisplayCapabilities(
        edid_for_max_mode=edid_for_max_supported_modes.edid_8k_30Hz_Timings,
        dp_spec=video_tester_service_pb2.VideoSpecification.VIDEO_SPECIFICATION_DP_1_4,
        dsc=True,
    ),
    'fatcat': ModelDisplayCapabilities(
        edid_for_max_mode=edid_for_max_supported_modes.edid_4k_160Hz_Timings,
        dp_spec=video_tester_service_pb2.VideoSpecification.VIDEO_SPECIFICATION_DP_2_1,
        dsc=False,
    ),
    'ruby': ModelDisplayCapabilities(
        edid_for_max_mode=edid_for_max_supported_modes.edid_4k_160Hz_Timings,
        dp_spec=video_tester_service_pb2.VideoSpecification.VIDEO_SPECIFICATION_DP_2_1,
        dsc=False,
    ),
    'lapis': ModelDisplayCapabilities(
        edid_for_max_mode=edid_for_max_supported_modes.edid_4k_160Hz_Timings,
        dp_spec=video_tester_service_pb2.VideoSpecification.VIDEO_SPECIFICATION_DP_2_1,
        dsc=False,
    ),
    'sapphire': ModelDisplayCapabilities(
        edid_for_max_mode=edid_for_max_supported_modes.edid_4k_60hz_timings,
        dp_spec=video_tester_service_pb2.VideoSpecification.VIDEO_SPECIFICATION_DP_1_4,
        dsc=False,
    ),
}

model_known_issues: Dict[str, ModelKnownIssues] = {
    'fatcat': ModelKnownIssues(
        bug_ids=['b/491484276'],
        disable_dsc=True,
    ),
    'sapphire': ModelKnownIssues(
        bug_ids=['b/486151435', 'b/529371859'],
        fails_rapid_unplug_replug=True,
    ),
    'ruby': ModelKnownIssues(
        bug_ids=['b/486151435', 'b/529371859'],
        fails_rapid_unplug_replug=True,
    ),
}


def get_model_display_capabilities(
    model_name: str,
) -> 'ModelDisplayCapabilities | None':
  """Returns the ModelDisplayCapabilities object for a given model name.

  Args:
    model_name: The name of the model (e.g., "fatcat", "redrix").

  Returns:
    The ModelDisplayCapabilities object or None if the model is not found.
  """
  model_caps = model_display_capabilities.get(model_name)
  asserts.assert_not_equal(
      model_caps,
      None,
      'Display capabilities for this model not found, please add this to'
      ' model_display_capabilities',
  )
  return model_caps


def get_model_known_issues(
    model_name: str,
) -> 'ModelKnownIssues | None':
  """Returns the ModelKnownIssues object for a given model name.

  Args:
    model_name: The name of the model (e.g., "fatcat", "redrix").

  Returns:
    The ModelKnownIssues object or None if the model is not found.
  """
  return model_known_issues.get(model_name)
