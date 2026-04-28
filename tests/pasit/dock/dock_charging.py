# Copyright 2026 Google LLC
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

"""Test that verifies DUT charging via powered docking station."""

import logging

from android.platform.test.annotations import DesktopTest
from lib.pasit import pasit_tags
from mobly import test_runner
from pasit.dock import dock_base_test


@DesktopTest(
    cujs=[
        'b/379290338',  # Charge via USB-C charger into connected dock input
        'b/352600021',  # Charge via USB-connected dock
    ],
)
@pasit_tags.unstable(bug='b/394361673')
class DockChargingTest(dock_base_test.DockBaseTest):
  """Tests DUT charging functionality when connecting to a powered Dock."""

  def test_dock_charging_before_plug(self):
    self.verify_dut_powered(expected_charging=False)
    logging.info('Enabling power to the Dock.')
    self.passport_host.change_power_state_for_device_by_type(
        device_type=self.DEVICE_TYPE_DOCK, enable_power=True
    )
    self.plug_in_device_via_dock(self.DEVICE_TYPE_DOCK, set_power=False)
    self.verify_dut_powered(expected_charging=True)

  def test_dock_charging_after_plug(self):
    self.verify_dut_powered(expected_charging=False)
    self.plug_in_device_via_dock(self.DEVICE_TYPE_DOCK, set_power=False)
    self.verify_dut_powered(expected_charging=False)

    logging.info('Enabling power to the Dock.')
    self.passport_host.change_power_state_for_device_by_type(
        device_type=self.DEVICE_TYPE_DOCK, enable_power=True
    )
    self.verify_dut_powered(expected_charging=True)


if __name__ == '__main__':
  test_runner.main()
