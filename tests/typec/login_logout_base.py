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

"""Base class for login/logout tests."""

import logging

from lib.pasit import dut_state_manager
from mobly.controllers.android_device_lib import adb
from pasit.typec import dock_test_base


class LoginLogoutTestBase(dock_test_base.DockTestBase):
  """Base class for login/logout tests."""

  MAX_TRIES = 10
  RETRY_DELAY = 1

  def setup_class(self, dock_name_filter: str):
    super().setup_class()
    self.set_dock_filter(dock_name_filter)

    logging.info('Enabling USB4 flags...')
    try:
      self.dut.controller.adb.shell(
          'aflags enable com.android.server.usb.flags.enable_usb4'
      )
    except adb.AdbError:
      logging.warning(
          'Failed to enable USB4 flags, skipping this step.',
      )

    try:
      self.dut.controller.adb.shell(
          'aflags enable com.android.server.usb.flags.default_allow_pci_tunnels'
      )
    except adb.AdbError:
      logging.warning(
          'Failed to enable allow PCI tunnels flags, skipping this step.',
      )

    logging.info('Rebooting DUT to apply flags...')
    dut_state_manager.execute_power_action(
        self.dut, dut_state_manager.PowerAction.REBOOT
    )
