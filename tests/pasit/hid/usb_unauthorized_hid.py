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

"""Test unauthorized HID when the DUT is locked, on login screen or logged in."""

import logging

from android.platform.test.annotations import DesktopTest
from lib.pasit import dut_state_manager
from lib.pasit import pasit_hid
from lib.pasit import pasit_tags
from lib.pasit import test_policy
from lib.utils import retry
from mobly import asserts
from mobly import test_runner
from pasit.hid import hid_base_test


@DesktopTest(
    cujs=[
        'b/471032780',  # External keyboard/mouse functional after reboot
        'b/471031829',  # External keyboard/mouse functional after lock/unlock
    ],
)
@pasit_tags.disabled(bug='b/539701343')
class USBUnauthorizedHIDTests(hid_base_test.HIDBaseTest):
  """Verifies HID functionality with USB authorization."""

  hid: pasit_hid.PasitHID

  def setup_class(self) -> None:
    """Setup for the test class."""
    super().setup_class()  # pylint: disable=attribute-error
    self.hid = self.create(pasit_hid)

  def setup_test(self) -> None:
    super().setup_test()  # pylint: disable=attribute-error
    self.dut.clear_usb_device_authorization_history()
    self.dut.reset_ui_watchers()

  def teardown_class(self):
    """Handle the teardown for the class."""
    try:
      if hasattr(self, 'hid'):
        self.hid.cleanup()
    finally:
      super().teardown_class()  # pylint: disable=attribute-error

  def teardown_test(self):
    self.dut.resume_usb_device_authorization_watcher()
    super().teardown_test()  # pylint: disable=attribute-error

  def test_hid_blocked_on_login_screen(self):
    """Verifies HID is blocked without authorization at login screen."""

    self.skip_if_servo_needed_and_not_configured(
        dut_state_manager.PowerAction.SHUTDOWN
    )
    dut_state_manager.execute_power_action(
        self.dut,
        dut_state_manager.PowerAction.SHUTDOWN,
        login_on_power_on=False,
    )

    self._suspend_watcher_and_verify_hid_blocked('on login screen')
    self._resume_watcher_and_verify_hid('on login screen')

  def test_hid_when_logged_in(self):
    """Verifies unauthorized HID when user is logged in."""

    self._suspend_watcher_and_verify_hid_blocked('after login before approval')
    self._resume_watcher_and_verify_hid('after login before approval')
    self.verify_input(self.hid)

  def test_hid_blocked_on_lock_screen(self):
    """Verifies HID is blocked without authorization at lock screen."""

    self.dut.user_tools.lock()
    self._suspend_watcher_and_verify_hid_blocked('at lock screen')
    clicked = self.dut.resume_usb_device_authorization_watcher()
    asserts.assert_false(
        clicked, 'Authorization prompt appeared on the lock screen '
    )
    logging.info('No auth prompt appeared on the lock screen.')

  def _suspend_watcher_and_verify_hid_blocked(self, msg: str) -> None:
    """Suspends watcher, plugs in HID and asserts that no HID is detected."""
    triggered = self.dut.suspend_usb_device_authorization_watcher()
    asserts.assert_false(
        triggered, f'Prompt was triggered before HID was even plugged in {msg}.'
    )
    self.plug_in_hid_emulator()
    self.helper.initialize_hid_emulator()

    devices = retry.retry(
        self.hid.get_hid_emulator_devices,
        until=lambda devices: len(devices) > 0,
        policy=(
            test_policy.HIDTestPolicy.DETECT_EXTERNAL_HID_DEVICES_RETRY_POLICY
        ),
    )
    asserts.assert_false(devices, f'HID detected {msg}.')
    logging.info('HID is blocked as expected %s.', msg)

  def _resume_watcher_and_verify_hid(self, msg: str) -> None:
    """Resumes the Authorization watcher and verifies HID detection."""
    # We resume the watcher; it should find the prompt
    logging.info('Resuming watcher to approve HID %s.', msg)
    clicked = self.dut.resume_usb_device_authorization_watcher()
    asserts.assert_true(
        clicked, f'Expected Authorization prompt did not appear {msg}.'
    )
    self.initialize_and_verify_hid_emulator(self.hid)


if __name__ == '__main__':
  test_runner.main()
