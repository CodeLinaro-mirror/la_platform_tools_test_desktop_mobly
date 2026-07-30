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

"""Test previously authorized external storage is available without prompt."""

import logging

from android.platform.test.annotations import DesktopTest
from lib.pasit import dut_state_manager
from lib.pasit import pasit_tags
from lib.pasit import peripheral_connector
from lib.utils import functools
from lib.utils import skip_helpers
from mobly import asserts
from mobly import test_runner
from pasit.storage import write_to_storage_base_test


@DesktopTest(
    cujs=[
        'b/471033663',  # Verify authorized storage across states.
    ],
)
@skip_helpers.usb_dock_check_after_power()
@functools.generate_tests
@pasit_tags.disabled(bug='b/539701343')
class USBAuthorizedStorageTests(
    write_to_storage_base_test.WriteToStorageBaseTest
):
  """Test previously authorized external storage is available without prompt."""

  def setup_test(self):
    """Sets up the test by clearing history and resetting UI state."""
    super().setup_test()  # pylint: disable=attribute-error
    self.dut.clear_usb_device_authorization_history()
    self.dut.reset_ui_watchers()

  def teardown_test(self):
    auth_window_appeared = self.dut.resume_usb_device_authorization_watcher()
    if auth_window_appeared:
      logging.error('USB device authorization window detected during teardown.')
    super().teardown_test()  # pylint: disable=attribute-error

  def _pre_authorize_storage(
      self, connection_type: peripheral_connector.ConnectionType
  ) -> None:
    """Authorizes the storage device and unplugs it before the test starts."""
    logging.info('Pre-authorizing storage for %s', connection_type)

    self.plug_in_external_storage(connection_type=connection_type)
    self.verify_external_storage_mounted('for pre-authorization')
    self.unplug_external_storage(connection_type=connection_type)
    self.verify_external_storage_unmounted(
        'External storage not unmounted after unplugging.'
    )
    triggered = self.dut.suspend_usb_device_authorization_watcher()
    asserts.assert_true(
        triggered, 'USB auth prompt was not shown during pre-authorization.'
    )

  @functools.with_variants(
      dock=(peripheral_connector.ConnectionType.DOCK,),
      dockless=(peripheral_connector.ConnectionType.DOCKLESS,),
  )
  def test_authorized_storage_while_logged_in(
      self, connection_type: peripheral_connector.ConnectionType
  ):
    """Verifies authorized storage works when the user is logged in."""
    self._pre_authorize_storage(connection_type)

    self.plug_in_external_storage(connection_type=connection_type)

    external_storage_path = self.verify_external_storage_mounted(
        'after initial plug in'
    )
    external_storage_file_path = self.copy_file_to_external_storage(
        self.host_file_path, external_storage_path
    )
    self.verify_test_file_content_matches(
        external_storage_file_path, self.host_file_content
    )

  @functools.with_variants(
      dock=(peripheral_connector.ConnectionType.DOCK,),
      dockless=(peripheral_connector.ConnectionType.DOCKLESS,),
  )
  def test_authorized_storage_at_login_screen(
      self, connection_type: peripheral_connector.ConnectionType
  ):
    """Verifies authorized storage is recognized at the login screen."""
    self._pre_authorize_storage(connection_type)

    logging.info('Logging out to reach the login screen.')
    self.dut.user_tools.logout()

    self.plug_in_external_storage(connection_type=connection_type)

    blkdevs = self._try_get_external_storage_blkdevs()
    asserts.assert_equal(
        len(blkdevs),
        1,
        f'Expected 1 external storage block device, found {len(blkdevs)}.',
    )

  @pasit_tags.unstable(bug='b/504892313')
  @functools.with_variants(
      dock=(peripheral_connector.ConnectionType.DOCK,),
      dockless=(peripheral_connector.ConnectionType.DOCKLESS,),
  )
  def test_authorized_storage_after_reboot(
      self, connection_type: peripheral_connector.ConnectionType
  ):
    """Verifies authorized storage is recognized after a full reboot."""
    self._pre_authorize_storage(connection_type)

    self.skip_if_servo_needed_and_not_configured(
        dut_state_manager.PowerState.OFF
    )
    with dut_state_manager.EnterStateAndReturnToPowerOn(
        self.dut, dut_state_manager.PowerState.OFF, login_on_power_on=False
    ):
      self.plug_in_external_storage(connection_type=connection_type)

    blkdevs = self._try_get_external_storage_blkdevs()
    asserts.assert_equal(
        len(blkdevs),
        1,
        f'Expected 1 external storage block device, found {len(blkdevs)}.',
    )

  @pasit_tags.unstable(bug='b/489515589')
  @functools.with_variants(
      dock=(peripheral_connector.ConnectionType.DOCK,),
      dockless=(peripheral_connector.ConnectionType.DOCKLESS,),
  )
  def test_authorized_storage_functional_screen_locked(
      self, connection_type: peripheral_connector.ConnectionType
  ):
    """Verifies authorized storage is functional when the screen is locked."""
    self._pre_authorize_storage(connection_type)

    logging.info('Locking the DUT.')
    self.dut.user_tools.lock()

    self.plug_in_external_storage(connection_type=connection_type)

    external_storage_path = self.verify_external_storage_mounted(
        'when the screen is locked'
    )
    external_storage_file_path = self.copy_file_to_external_storage(
        self.host_file_path, external_storage_path
    )
    self.verify_test_file_content_matches(
        external_storage_file_path, self.host_file_content
    )


if __name__ == '__main__':
  test_runner.main()
