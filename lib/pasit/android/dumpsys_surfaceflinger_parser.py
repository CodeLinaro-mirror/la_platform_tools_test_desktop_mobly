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

"""Parser for dumpsys surfaceflinger output."""

import re
from lib.pasit.android import android_display_id
from lib.pasit.base import base_pasit_display
from mobly.controllers import android_device

DisplayId = android_display_id.AndroidDisplayId
DisplayResolution = base_pasit_display.BasePasitDisplay.DisplayResolution
InfoNotFoundError = base_pasit_display.BasePasitDisplay.InfoNotFoundError


class DeviceDeadlockError(Exception):
  """Raised when dumpsys surfaceflinger times out."""


class DumpsysSurfaceFlingerParser:
  """Parser for dumpsys surfaceflinger output.

  Executes `adb shell dumpsys SurfaceFlinger` and parses the output in the
  constructor. Each method returns information from the dumpsys surfaceflinger
  output about a specific display.
  """

  TIMEOUT_PATTERN = 'DUMP TIMEOUT'
  RESOLUTION_PATTERN = (
      r'id=(\d+).*?resolution=(\d+)x(\d+).*?vsyncRate=(\d+(?:\.\d+)?)'
  )

  def __init__(self, controller: android_device.AndroidDevice):
    self.controller = controller
    stdout_str = self.controller.silent_shell(
        ['dumpsys', 'SurfaceFlinger']
    ).decode()

    if self.TIMEOUT_PATTERN in stdout_str:
      # likely a deadlock in SurfaceFlinger
      # expect the DUT to be rebooted on fail in Display tests
      raise DeviceDeadlockError(
          'dumpsys SurfaceFlinger timed out. The system is likely deadlocked.'
      )
    self.dumpsys_surfaceflinger_lines = stdout_str.splitlines()

  def get_display_resolution(
      self, display_id: DisplayId
  ) -> tuple[str, DisplayResolution]:
    display_info_lines = self._get_display_info_lines(
        display_id.unique_id_unsigned()
    )
    for line in display_info_lines:
      # activeMode={id=0, hwcId=57, resolution=1920x1080, vsyncRate=60.00 Hz,
      # dpi=101.60x101.60, group=1, vrrConfig=N/A, supportedHdrTypes=SYSTEM}
      if 'activeMode=' in line:
        resolution_tuple = self._get_display_resolution_from_line(line)
        if resolution_tuple:
          return resolution_tuple
    raise InfoNotFoundError(
        f'Failed to get display resolution for display id "{display_id}".'
    )

  def get_supported_display_resolutions(
      self, display_id: DisplayId
  ) -> dict[str, DisplayResolution]:
    display_info_lines = self._get_display_info_lines(
        display_id.unique_id_unsigned()
    )
    result = {}
    display_modes_block_started = False
    for line in display_info_lines:
      if 'displayModes=' in line:
        display_modes_block_started = True
      elif display_modes_block_started:
        # {id=0, hwcId=44, resolution=1920x1080, vsyncRate=60.00 Hz, dpi=101.60x101.60, group=1, vrrConfig=N/A, supportedHdrTypes=SYSTEM}
        resolution_tuple = self._get_display_resolution_from_line(line)
        if resolution_tuple:
          result[resolution_tuple[0]] = resolution_tuple[1]
        else:
          # end of the display modes block, ignore the rest of the lines
          break
    return result

  def _get_display_resolution_from_line(
      self, line: str
  ) -> tuple[str, DisplayResolution] | None:
    """Extracts display resolution from a line of text.

    Args:
      line: The line of text to parse.

    Returns:
      A tuple containing the display resolution mode ID and a DisplayResolution
      object, or None if the line does not contain a display resolution.
    """
    match = re.search(self.RESOLUTION_PATTERN, line)
    if match:
      return match.group(1), DisplayResolution(
          match.group(2), match.group(3), match.group(4)
      )
    else:
      return None

  def _get_display_info_lines(self, display_unique_id: str) -> list[str]:
    result = []
    display_info_block_started = False
    for line in self.dumpsys_surfaceflinger_lines:
      if line == f'Display {display_unique_id}':
        display_info_block_started = True
      elif display_info_block_started:
        if not line.strip():
          # empty line indicates the end of the display info block,
          # ignore the rest of the lines
          return result
        else:
          # otherwise, add the line to the result
          result.append(line)
    return []
