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

"""This module stores the EDID information for different displays."""

import dataclasses
from display.utils import edid_datum
from display.utils import edids_list

EdidDatum = edid_datum.EdidDatum


@dataclasses.dataclass
class EdidForMaxMode:
  """Represents the EDID information for the maximum supported resolution of a display."""

  Hactive: int
  Vactive: int
  RefreshRate: int
  refresh_rate_tolerance_hz: int
  Edid: EdidDatum

  def __str__(self):
    """Provides a user-friendly string representation of the class instance."""
    return (
        "Max Resolution EDID:\n"
        f"  Horizontal Active: {self.Hactive} pixels\n"
        f"  Vertical Active: {self.Vactive} pixels\n"
        f"  Refresh Rate: {self.RefreshRate} Hz\n"
        f"  Refresh Rate Tolerance: {self.refresh_rate_tolerance_hz} Hz\n"
        f"  EDID Data: {self.Edid.name if self.Edid else 'Not available'}"
    )

edid_4k_60hz_timings = EdidForMaxMode(
    Hactive=3840,
    Vactive=2160,
    RefreshRate=60,
    refresh_rate_tolerance_hz=1,
    Edid=edids_list.HP_Spectre_32,
)

edid_4k_160Hz_Timings = EdidForMaxMode(
    Hactive=3840,
    Vactive=2160,
    RefreshRate=160,
    refresh_rate_tolerance_hz=1,
    Edid=edids_list.MTK_MNT,
)

edid_8k_30Hz_Timings = EdidForMaxMode(
    Hactive=7680,
    Vactive=4320,
    RefreshRate=30,
    refresh_rate_tolerance_hz=1,
    Edid=edids_list.DELL_UP3218K,
)
