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

"""Base class for PASIT Dock tests."""

import logging
from chromiumos.test.lab.api import pasit_host_pb2
from lib.pasit import pasit_test
from lib.pasit import peripheral_connector
from lib.pasit import test_policy
from lib.utils import retry
from mobly import asserts


class DockBaseTest(pasit_test.PasitTestClass):
  """Base class containing shared logic for Docking station tests."""

  def setup_class(self):
    """Handle setup: initialize connector and base logic."""
    super().setup_class()  # pylint:disable=attribute-error
    self.connector = peripheral_connector.PeripheralConnector(
        self.passport_host
    )

  def setup_test(self):
    super().setup_test()  # pylint:disable=attribute-error
    logging.info('Disabling servo power.')
    self.dut.disable_servo_power()

  def teardown_test(self):
    """Handle the teardown for the test: restore servo power."""
    logging.info('Enabling servo power.')
    try:
      self.dut.enable_servo_power()
    except Exception:  # pylint: disable=broad-except
      logging.exception('Failed to enable servo power during teardown.')
    finally:
      super().teardown_test()  # pylint:disable=attribute-error

  def plug_in_dock(self, set_power: bool = True) -> None:
    """Plugs in the dock to the DUT."""
    logging.info('Plugging in the Dock (set_power=%s).', set_power)
    self.passport_host.activate_device_by_type(
        self.DEVICE_TYPE_DOCK, set_power=set_power
    )

  def unplug_dock(self) -> None:
    """Unplugs the dock from the DUT."""
    logging.info('Unplugging the Dock.')
    self.passport_host.deactivate_device_by_type(self.DEVICE_TYPE_DOCK)

  def plug_in_device_via_dock(
      self,
      device_type: pasit_host_pb2.PasitHost.Device.Type,
      set_power: bool = True,
  ) -> None:
    """Activates a peripheral routed through the dock.

    Looks up the dock-specific path for the device and activates it.
    Skips the test if the current configuration does not support
    connecting this device type via a dock.

    Args:
      device_type: The type of device to plug in.
      set_power: Whether to power the device on.
    """
    device_name = pasit_test.get_device_type_name(device_type)
    try:
      tag = self.connector.get_peripheral_path_tag(
          device_type, peripheral_connector.ConnectionType.DOCK
      )
    except (
        peripheral_connector.PeripheralNotFoundError,
        peripheral_connector.PeripheralPathNotFoundError,
    ) as e:
      asserts.skip(
          f'Skipping test: No {device_name} path found on dock. Error: {e}'
      )
      return  # even though we skip, this is to prevent linter warning

    logging.info(
        'Plugging in device via dock: %s (set_power=%s)',
        device_name,
        set_power,
    )
    self.passport_host.activate_device_by_type(
        device_type, tag, set_power=set_power
    )

  def verify_dut_powered(self, expected_charging: bool = True) -> None:
    """Verifies the DUT charging state with retries and asserts the result."""
    state_msg = 'powered' if expected_charging else 'not powered'
    logging.info('Verifying if DUT is %s.', state_msg)
    is_powered = retry.retry(
        self.dut.is_powered,
        until=lambda powered: powered == expected_charging,
        policy=test_policy.DockTestPolicy.DOCK_POWER_DETECTED_RETRY_POLICY,
    )

    asserts.assert_true(
        is_powered == expected_charging,
        f'DUT state did not become {state_msg} after retries.',
    )
