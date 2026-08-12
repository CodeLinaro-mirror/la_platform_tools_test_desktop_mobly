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

"""Test unauthorized storage behavior when the DUT is locked or on login screen."""

import logging

from android.platform.test.annotations import DesktopTest
from lib.pasit import dut_state_manager
from lib.pasit import pasit_tags
from lib.pasit import peripheral_connector
from lib.pasit import test_policy
from lib.utils import functools
from lib.utils import retry
from lib.utils import skip_helpers
from mobly import asserts
from mobly import test_runner
from pasit.storage import storage_base_test


@DesktopTest(
    cujs=[
        'b/471033663',  # Verify new storage is blocked when the DUT is locked.
    ],
)
@skip_helpers.usb_dock_check_after_power()
@functools.generate_tests
@pasit_tags.disabled(bug='b/539701343')
class USBUnauthorizedStorageTests(storage_base_test.StorageBaseTest):
  """Verifies USB host authorization enforcement for storage devices."""

  def setup_test(self):
    super().setup_test()  # pylint: disable=attribute-error
    self.dut.clear_usb_device_authorization_history()
    self.dut.reset_ui_watchers()

  def teardown_test(self):
    try:
      self.dut.resume_usb_device_authorization_watcher()
    finally:
      super().teardown_test()  # pylint: disable=attribute-error

  @functools.with_variants(
      dock=(peripheral_connector.ConnectionType.DOCK,),
      dockless=(peripheral_connector.ConnectionType.DOCKLESS,),
  )
  def test_storage_blocked_until_login(
      self, connection_type: peripheral_connector.ConnectionType
  ):
    """Verifies storage is blocked and no prompt is shown at login screen."""
    self.skip_if_servo_needed_and_not_configured(
        dut_state_manager.PowerAction.SHUTDOWN
    )

    dut_state_manager.execute_power_action(
        self.dut,
        dut_state_manager.PowerAction.SHUTDOWN,
        login_on_power_on=False,
    )
    self._plug_in_storage_and_verify_blocked(connection_type, 'at login screen')
    # Log in and check that the storage is mounted. This is to ensure that the
    # test is passing not because the storage was not functioning.
    self.dut.user_tools.login()
    self.verify_external_storage_mounted('after login')

  @functools.with_variants(
      dock=(peripheral_connector.ConnectionType.DOCK,),
      dockless=(peripheral_connector.ConnectionType.DOCKLESS,),
  )
  def test_storage_when_logged_in(
      self, connection_type: peripheral_connector.ConnectionType
  ):
    """Verifies unauthorized storage when user is logged in."""

    triggered = self.dut.suspend_usb_device_authorization_watcher()
    asserts.assert_false(
        triggered, 'Prompt was triggered before storage was even plugged in.'
    )

    self.plug_in_external_storage(connection_type=connection_type)
    self._verify_external_storage_blocked_at_block_level(
        msg='Storage detected before user approved the prompt.'
    )

    # We expect the authorization prompt to be displayed when the storage is
    # plugged in and before this is called, so that the 'Allow' is clicked
    # on resume.
    clicked = self.dut.resume_usb_device_authorization_watcher()
    asserts.assert_true(
        clicked,
        'Expected Authorization prompt did not appear.',
    )
    self.verify_external_storage_mounted(
        'after usb device authorization prompt was approved'
    )

  @functools.with_variants(
      dock=(peripheral_connector.ConnectionType.DOCK,),
      dockless=(peripheral_connector.ConnectionType.DOCKLESS,),
  )
  def test_storage_blocked_on_lock_screen(
      self, connection_type: peripheral_connector.ConnectionType
  ):
    """Verifies storage is blocked when screen is locked."""
    logging.info('Locking the DUT.')
    self.dut.user_tools.lock()
    self._plug_in_storage_and_verify_blocked(
        connection_type, 'while DUT is locked'
    )

  def _verify_external_storage_blocked_at_block_level(self, msg: str) -> None:
    """Ensures no storage devices appear within the timeout period."""

    storage = retry.retry(
        self.storage.get_external_storage_blkdevs,
        until=lambda storage: len(storage) > 0,
        policy=(
            test_policy.StorageTestPolicy.EXTERNAL_STORAGE_BLOCK_VERIFICATION_RETRY_POLICY
        ),
    )
    asserts.assert_false(storage, f'Unauthorized storage detected,{msg}.')

  def _plug_in_storage_and_verify_blocked(
      self,
      connection_type: peripheral_connector.ConnectionType,
      context_msg: str,
  ) -> None:
    """Plugs in storage and verifies it is blocked.

    This helper plugs in the storage and asserts that unauthorized
    storage is not mounted and that no authorization prompt is
    displayed.

    Args:
      connection_type: The type of connection (e.g., DOCK or DOCKLESS).
      context_msg: A string describing the current DUT state.
    """

    self.plug_in_external_storage(connection_type=connection_type)
    logging.info('Verifying Storage blocked %s', context_msg)
    self._verify_external_storage_blocked_at_block_level(
        msg=f'Storage is accessible {context_msg}.'
    )
    prompt_seen = self.dut.is_usb_device_authorization_watcher_triggered()
    asserts.assert_false(
        prompt_seen,
        f'An unexpected authorization prompt appeared {context_msg}.',
    )


if __name__ == '__main__':
  test_runner.main()
