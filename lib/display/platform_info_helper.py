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

"""Helper class to get platform information."""

import logging
from lib.pasit import pasit_device
from mobly import asserts


def get_current_model_name(dut: pasit_device.PasitDevice) -> str | None:
  """Gets the model name (e.g., "redrix", "sapphire").

  Args:
      dut: The Pasit DUT.

  Returns:
      str or None: The current model name if the command is successful,
          otherwise None.
  """
  try:
    cmd = "getprop vendor.device.product.name"
    model_name = dut.shell(cmd.split()).decode("utf-8", errors="ignore").strip()
    logging.info("Current model under test is: %s", model_name)
    asserts.assert_true(
        model_name,
        "Could not get the current model name",
    )
    return model_name
  except RuntimeError:
    return None
