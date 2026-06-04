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

"""Base class for HID tests."""

import logging

from lib.pasit import hid_emulator
from lib.pasit import hid_helper
from lib.pasit import hid_keys
from lib.pasit import pasit_hid
from lib.pasit import pasit_test
from lib.pasit import test_policy
from lib.utils import retry
from mobly import asserts


class HIDBaseTest(pasit_test.PasitTestClass):
  """Test for HID functionality.

  Doesn't plug in or unplug the HID emulator, only provides helper methods for
  tests that do.
  Creates the emulator in setup_class.
  """

  emulator: hid_emulator.HIDEmulator
  helper: hid_helper.HIDHelper

  requires_device_type = pasit_test.PasitTestClass.DEVICE_TYPE_HID

  _EMULATOR_TO_PASIT_MOUSE_BUTTON = {
      hid_emulator.MouseButton.LEFT: pasit_hid.PasitHID.MouseButton.LEFT,
      hid_emulator.MouseButton.RIGHT: pasit_hid.PasitHID.MouseButton.RIGHT,
      hid_emulator.MouseButton.MIDDLE: pasit_hid.PasitHID.MouseButton.MIDDLE,
      hid_emulator.MouseButton.BACK: pasit_hid.PasitHID.MouseButton.BACK,
      hid_emulator.MouseButton.FORWARD: pasit_hid.PasitHID.MouseButton.FORWARD,
  }

  _MOUSE_BUTTONS_TO_VERIFY = [
      hid_emulator.MouseButton.LEFT,
      hid_emulator.MouseButton.RIGHT,
      hid_emulator.MouseButton.MIDDLE,
      hid_emulator.MouseButton.BACK,
      hid_emulator.MouseButton.FORWARD,
  ]

  def setup_class(self):
    """Handle the setup for the test."""
    super().setup_class()
    self.emulator = hid_emulator.HIDEmulator(self.passport_host)
    self.helper = hid_helper.HIDHelper(self.emulator)

  def setup_test(self):
    """Handle the setup for the test."""
    super().setup_test()
    self.dut.start_input_recording()

  def teardown_test(self):
    """Handle the teardown for the test."""
    try:
      self.dut.stop_input_recording(self.current_test_info.output_path)
    except Exception:  # pylint: disable=broad-except
      logging.exception('Exception during hid teardown_test steps.')
    finally:
      super().teardown_test()

  def teardown_class(self):
    """Handle the teardown for the class."""
    if hasattr(self, 'dut'):
      # stop the input recording here in case teardown_test was not executed
      self.dut.stop_input_recording(self.root_output_path)
    super().teardown_class()

  def plug_in_hid_emulator(self) -> None:
    """Plugs in the HID emulator to the DUT."""
    logging.info('Plugging in HID emulator to DUT')
    self.passport_host.activate_device_by_type(self.DEVICE_TYPE_HID)

  def unplug_hid_emulator(self) -> None:
    """Un-plugs the HID emulator from the DUT."""
    logging.info('Unplugging HID emulator from DUT')
    self.passport_host.deactivate_device_by_type(self.DEVICE_TYPE_HID)

  def verify_hid_unplugged(self, hid: pasit_hid.PasitHID) -> None:
    """Waits for the HID emulator to be fully disconnected from the DUT.

    Args:
      hid: The PasitHID object to check for active emulator devices.
    """
    logging.info('Waiting for HID emulator to disconnect...')
    hid_devices = retry.retry(
        hid.get_hid_emulator_devices,
        until=lambda hids: len(hids) == 0,
        policy=test_policy.HIDTestPolicy.DETECT_UNPLUGGED_HID_DEVICES_RETRY_POLICY,
    )
    asserts.assert_false(
        hid_devices,
        f'Expected 0 HID after unplugging, but found: {len(hid_devices)}'
    )
    logging.info('HID is no longer detected.')

  def initialize_and_verify_hid_emulator(self, hid: pasit_hid.PasitHID) -> None:
    """Initializes and verifies the HID emulator."""
    self.helper.wait_for_hid_connected(hid)
    self.helper.initialize_hid_emulator()

  def plug_in_hid_emulator_and_verify(self, hid: pasit_hid.PasitHID) -> None:
    """Plugs in the HID emulator to the DUT and initializes it."""
    self.plug_in_hid_emulator()
    self.initialize_and_verify_hid_emulator(hid)

  def verify_keyboard_input(self, hid: pasit_hid.PasitHID) -> None:
    """Verify keyboard input for function and alphanumeric keys."""
    hid.start_key_capture()
    self.capture_screenshots('key_capture_started')

    logging.info('Verify keyboard input...')
    for key_enum in (
        hid_keys.Function,
        hid_keys.Alphanumeric,
        hid_keys.Media,
        hid_keys.ArrowPad,
        hid_keys.ControlPad,
    ):
      logging.info('Verify %s keys...', key_enum.__name__)
      _ = [self._verify_single_key_captured(hid, key) for key in key_enum]

    logging.info('Keyboard input verification complete.')
    hid.stop_key_capture()

  def _verify_single_key_captured(
      self, hid: pasit_hid.PasitHID, key: str
  ) -> None:
    """Verifies a single key is captured by the DUT."""
    self.emulator.keypress([key])
    expected = hid.get_expected_key_events(key)
    asserts.assert_equal(
        expected,
        self.helper.wait_for_captured_events(
            expected, hid.get_captured_key_events
        ),
        f'Key events mismatch for {key}',
    )

  def verify_mouse_input(self, hid: pasit_hid.PasitHID) -> None:
    """Verify mouse input for buttons, movement, and scrolling."""
    hid.start_mouse_capture(self.emulator)
    self.capture_screenshots('mouse_capture_started')

    logging.info('Verify mouse buttons...')
    for mouse_button in self._MOUSE_BUTTONS_TO_VERIFY:
      self.emulator.mouse_click(mouse_button)
      self._verify_mouse_events(
          hid,
          pasit_hid.PasitHID.MouseAction.CLICK,
          'Mouse button events mismatch for'
          f' {hid_emulator.MouseButton.Name(mouse_button)}',
          self._EMULATOR_TO_PASIT_MOUSE_BUTTON[mouse_button],
      )

    logging.info('Verify mouse movement...')
    self.emulator.mouse_move(100, 100)
    self._verify_mouse_events(
        hid, pasit_hid.PasitHID.MouseAction.MOVE, 'Mouse move events mismatch'
    )

    logging.info('Verify mouse scroll...')
    self.emulator.mouse_scroll(10)
    self._verify_mouse_events(
        hid,
        pasit_hid.PasitHID.MouseAction.SCROLL,
        'Mouse scroll events mismatch',
    )

    logging.info('Mouse input verification complete.')
    hid.stop_mouse_capture()

  def _verify_mouse_events(
      self,
      hid: pasit_hid.PasitHID,
      action: pasit_hid.PasitHID.MouseAction,
      message: str,
      *args,
      **kwargs,
  ) -> None:
    """Verify mouse input for click, move, and scroll.

    Args:
      hid: The PasitHID object to use for verifying the HID emulator devices.
      action: The mouse action to verify.
      message: The message to use for the assertion.
      *args: Additional arguments for get_expected_mouse_events.
      **kwargs: Additional keyword arguments for get_expected_mouse_events.
    """
    expected = hid.get_expected_mouse_events(action, *args, **kwargs)
    asserts.assert_equal(
        expected,
        self.helper.wait_for_captured_events(
            expected, hid.get_captured_mouse_events
        ),
        message,
    )

  def verify_input(self, hid: pasit_hid.PasitHID) -> None:
    """Verify both keyboard and mouse input."""
    logging.info('Starting comprehensive HID input verification...')
    self.verify_keyboard_input(hid)
    self.verify_mouse_input(hid)
    logging.info('Comprehensive HID input verification complete.')
