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

"""Test authorized HID device functionality across different DUT states."""

import logging

from android.platform.test.annotations import DesktopTest
from lib.pasit import dut_state_manager
from lib.pasit import pasit_hid
from lib.pasit import pasit_tags
from mobly import asserts
from mobly import test_runner
from pasit.hid import hid_base_test


@DesktopTest(
    cujs=[
        'b/471033663',  # Verify HID functionality across states.
    ],
)
@pasit_tags.disabled(bug='b/539701343')
class USBAuthorizedHIDTests(hid_base_test.HIDBaseTest):
  """Test previously authorized HID is available without prompt."""

  hid: pasit_hid.PasitHID

  def setup_test(self):
    super().setup_test()  # pylint: disable=attribute-error
    self.hid = self.create(pasit_hid)
    self.dut.clear_usb_device_authorization_history()
    self.dut.reset_ui_watchers()
    self._pre_authorize_hid()

  def teardown_test(self):
    try:
      self.hid.cleanup()
      # Resume the watcher to check for unexpected authorization
      # windows that appeared during the test.
      auth_window_appeared = self.dut.resume_usb_device_authorization_watcher()
      if auth_window_appeared:
        logging.error(
            'USB device authorization window detected during teardown.'
        )
    finally:
      super().teardown_test()  # pylint: disable=attribute-error

  def test_authorized_hid_while_logged_in(self):
    """Verifies authorized HID works when the user is currently logged in."""
    self.plug_in_hid_emulator()
    self.initialize_and_verify_hid_emulator(self.hid)
    self.verify_input(self.hid)

  def test_authorized_hid_at_login_screen(self):
    """Verifies authorized HID is recognized at the login screen."""
    self.hid.cleanup()
    logging.info('Logging out to reach the login screen.')
    self.dut.user_tools.logout()
    self.plug_in_hid_emulator()
    # Re-create the HID object after logout to ensure the HID snippet works at
    # the login screen.
    self.hid = self.create(pasit_hid)
    self.initialize_and_verify_hid_emulator(self.hid)

  def test_authorized_hid_after_reboot(self):
    """Verifies authorized HID is functional after a full system reboot."""
    self.skip_if_servo_needed_and_not_configured(
        dut_state_manager.PowerState.OFF
    )
    with dut_state_manager.EnterStateAndReturnToPowerOn(
        self.dut, dut_state_manager.PowerState.OFF, login_on_power_on=False
    ):
      self.plug_in_hid_emulator()
    self.initialize_and_verify_hid_emulator(self.hid)

  def test_authorized_hid_functional_screen_locked(self):
    """Verifies authorized HID is functional when the screen is locked."""
    logging.info('Locking the DUT.')
    self.dut.user_tools.lock()
    self.plug_in_hid_emulator()
    self.initialize_and_verify_hid_emulator(self.hid)

  def _pre_authorize_hid(self) -> None:
    """Authorizes the HID device and unplugs it before the state test begins."""
    logging.info('Pre-authorizing HID device')
    self.plug_in_hid_emulator_and_verify(self.hid)
    self.unplug_hid_emulator()
    self.verify_hid_unplugged(self.hid)
    triggered = self.dut.suspend_usb_device_authorization_watcher()
    asserts.assert_true(
        triggered, 'USB auth prompt was not shown during pre-authorization.'
    )


if __name__ == '__main__':
  test_runner.main()
