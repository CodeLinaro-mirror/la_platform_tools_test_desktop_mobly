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

"""Tests that verify dock plug and unplug scenarios in different DUT states."""

import logging
import time

from android.platform.test.annotations import DesktopTest
from lib.pasit import display_helper
from lib.pasit import dut_state_manager
from lib.pasit import pasit_display
from lib.pasit import pasit_network
from lib.pasit import pasit_storage
from lib.pasit import pasit_tags
from lib.pasit import pasit_test
from lib.pasit import test_policy
from lib.utils import functools
from lib.utils import retry
from lib.utils import skip_helpers
from mobly import asserts
from mobly import test_runner
from pasit.dock import dock_base_test


@DesktopTest(
    cujs=[
        'b/378774075',  # Ethernet interface provided by docking station
        'b/471032860',  # Dock/peripherals work after boot/reboot/suspend/resume
        'b/471033476',  # Common peripherals function through dock
        'b/498337108',  # Displays work after startup, resume and reboot
        'b/498338005',  # Connect external displays via dock
        'b/498337466',  # Connect to an external display
        # Acer USB Type-C Dock D501 in PASIT GoldenSet Testbed1 covers this CUJ.
        'b/352601207',  # All the peripherals connected to my basic USB hub
    ],
)
@skip_helpers.multi_peripheral_dock()
@functools.generate_tests
@pasit_tags.unstable(bug='b/394361219')
class PlugUnplugDockTest(dock_base_test.DockBaseTest):
  """Tests functionality when plugging and unplugging a dock."""

  display: pasit_display.PasitDisplay
  network: pasit_network.PasitNetwork
  storage: pasit_storage.PasitStorage
  helper: display_helper.DisplayHelper
  requires_device_type = pasit_test.PasitTestClass.DEVICE_TYPE_NETWORK

  def setup_class(self):
    """Handle setup: initialize peripherals."""
    super().setup_class()  # pylint:disable=attribute-error
    self.display = self.create(pasit_display)
    self.storage = self.create(pasit_storage)
    self.network = self.create(pasit_network)
    self.helper = display_helper.DisplayHelper(self.display)

  def teardown_class(self):
    """Handle teardown: cleanup network."""
    if hasattr(self, 'network'):
      self.network.cleanup()
    super().teardown_class()  # pylint:disable=attribute-error

  @pasit_tags.disabled(bug='b/489083801', test_regex='reboot$')
  @functools.with_variants(
      suspend=(dut_state_manager.PowerAction.SUSPEND,),
      shutdown=(dut_state_manager.PowerAction.SHUTDOWN,),
      # TODO: b/489083801 - DUT not online within the
      # expected timeout 180 seconds after reboot
      reboot=(dut_state_manager.PowerAction.REBOOT,),
  )
  def test_plug_in_dock_then(
      self, action_after_plug_in_dock: dut_state_manager.PowerAction
  ):
    """Scenario: Plug dock while ON, then cycle to target power state."""
    self._plug_in_dock_peripherals()
    self._verify_dock_peripherals()
    dut_state_manager.execute_power_action(self.dut, action_after_plug_in_dock)
    self._verify_dock_peripherals()

  @functools.with_variants(
      on=(dut_state_manager.PowerState.ON,),
      off=(dut_state_manager.PowerState.OFF,),
      suspended=(dut_state_manager.PowerState.SUSPEND,),
  )
  def test_plug_in_dock_when_dut(
      self, state_when_plug_dock: dut_state_manager.PowerState
  ):
    """Scenario: Change DUT state first, then plug dock while in that state."""
    with dut_state_manager.EnterStateAndReturnToPowerOn(
        self.dut, state_when_plug_dock
    ):
      self._plug_in_dock_peripherals()
    self._verify_dock_peripherals()

  @functools.with_variants(
      on=(dut_state_manager.PowerState.ON,),
      suspended=(dut_state_manager.PowerState.SUSPEND,),
  )
  def test_unplug_dock_when_dut(self, state: dut_state_manager.PowerState):
    """Unplug/replug test across different power states."""
    self._plug_in_dock_peripherals(plug_into_dut=False)
    # Wait for the peripherals to be connected to the dock.
    time.sleep(2)
    self.plug_in_dock()
    self._verify_dock_peripherals()
    with dut_state_manager.EnterStateAndReturnToPowerOn(self.dut, state):
      self.unplug_dock()
    self.plug_in_dock()
    self._verify_dock_peripherals()

  def _plug_in_dock_peripherals(self, plug_into_dut: bool = True) -> None:
    """Plugs in peripherals to the docking station.

    Args:
      plug_into_dut: If True, peripherals are plugged into the DUT via the dock.
        If False, peripherals are connected to the dock itself.
    """
    logging.info('Plugging in dock peripherals to the docking station.')
    peripheral_types = [
        self.DEVICE_TYPE_MONITOR,
        self.DEVICE_TYPE_NETWORK,
        self.DEVICE_TYPE_STORAGE,
    ]
    for device_type in peripheral_types:
      if plug_into_dut:
        self.plug_in_device_via_dock(device_type)
      else:
        self.passport_host.connect_devices_by_type(
            source_device_type=self.DEVICE_TYPE_DOCK,
            destination_device_type=device_type,
        )

  def _verify_dock_peripherals(self):
    """Verifies dock power and peripherals connectivity."""
    logging.info('Verifying all peripherals.')
    failed_peripherals = []

    self.verify_dut_powered()

    if not self._is_external_storage_mounted():
      failed_peripherals.append('External Storage')

    is_display_setup_correct, error_message = (
        self.helper.is_display_setup_correct(expected_display_count=2)
    )
    if not is_display_setup_correct:
      failed_peripherals.append(f'Display ({error_message})')

    if not self._is_dock_ethernet_interface_active():
      failed_peripherals.append('Ethernet Interface')

    asserts.assert_false(
        failed_peripherals,
        f'Peripheral verification failed for: {", ".join(failed_peripherals)}',
    )

  def _is_dock_ethernet_interface_active(self) -> bool:
    """Returns True if the ethernet interface is active, False otherwise."""
    networks = self.network.get_network_infos()
    active_eth_count = sum(
        1
        for n in networks.values()
        if n.name.lower().startswith('eth')
        and n.state == pasit_network.NetworkState.UP
    )
    logging.info('Found %d active ethernet interfaces.', active_eth_count)
    return active_eth_count == 1

  def _is_external_storage_mounted(self) -> bool:
    """Returns True if external storage is mounted, False otherwise."""
    mount_point = retry.retry(
        self.storage.get_external_mount_point,
        until=lambda mount_point: mount_point,  # check if not empty
        policy=test_policy.StorageTestPolicy.EXTERNAL_STORAGE_MOUNTED_RETRY_POLICY,
    )
    if mount_point:
      logging.info('External storage mounted at: %s.', mount_point)
      return True
    return False


if __name__ == '__main__':
  test_runner.main()
