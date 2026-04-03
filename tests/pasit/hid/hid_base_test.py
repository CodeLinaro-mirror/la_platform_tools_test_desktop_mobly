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

import enum
import logging

from lib.pasit import hid_emulator
from lib.pasit import hid_helper
from lib.pasit import hid_keys
from lib.pasit import pasit_hid
from lib.pasit import pasit_test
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
    self.dut.stop_input_recording(self.current_test_info.output_path)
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

  def initialize_and_verify_hid_emulator(self, hid: pasit_hid.PasitHID) -> None:
    """Initializes and verifies the HID emulator."""
    self.helper.initialize_hid_emulator()
    self.helper.wait_for_hid_connected(hid)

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
      self._verify_all_keys_captured(hid, key_enum)
    logging.info('Keyboard input verification complete.')

    hid.stop_key_capture()

  def _verify_all_keys_captured(
      self, hid: pasit_hid.PasitHID, keys: enum.StrEnum
  ) -> None:
    """Iterates through keys and asserts they are captured by the DUT."""
    for key in keys:
      self._verify_single_key_captured(hid, key)

  def _verify_single_key_captured(
      self, hid: pasit_hid.PasitHID, key: str
  ) -> None:
    """Verifies a single key is captured by the DUT."""
    self.emulator.keypress([key])
    expected = hid.get_expected_key_events(key)

    captured = []
    retry.retry(
        lambda: captured.extend(hid.get_captured_key_events()),
        until=lambda _: captured == expected,
        # The number of retries is chosen based on the number of events expected
        # to receive back (1 for key press and 1 for key release), the delay
        # should be minimal (may even be 0.5 once we update delay_seconds to
        # float).
        policy=retry.RetryPolicy(max_tries=2, delay_seconds=1),
    )
    asserts.assert_equal(expected, captured, f'Key events mismatch for {key}')

  def verify_mouse_input(self, hid: pasit_hid.PasitHID) -> None:
    """Verify mouse input for buttons, movement, and scrolling."""
    hid.start_mouse_capture(self.emulator)
    self.capture_screenshots('mouse_capture_started')

    logging.info('Verify mouse buttons...')
    for button_value in self._MOUSE_BUTTONS_TO_VERIFY:
      self._verify_single_mouse_button_captured(hid, button_value)

    logging.info('Verify mouse movement...')
    self.emulator.mouse_move(100, 100)
    asserts.assert_equal(
        hid.get_expected_mouse_events(pasit_hid.PasitHID.MouseAction.MOVE),
        hid.get_captured_mouse_events(),
        'Mouse move events mismatch',
    )

    logging.info('Verify mouse scroll...')
    self.emulator.mouse_scroll(10)
    asserts.assert_equal(
        hid.get_expected_mouse_events(pasit_hid.PasitHID.MouseAction.SCROLL),
        hid.get_captured_mouse_events(),
        'Mouse scroll events mismatch',
    )

    logging.info('Mouse input verification complete.')
    hid.stop_mouse_capture()

  def _verify_single_mouse_button_captured(
      self, hid: pasit_hid.PasitHID, mouse_button: int
  ) -> None:
    """Verifies a single mouse button click is captured by the DUT."""
    self.emulator.mouse_click(mouse_button)

    button_name = hid_emulator.MouseButton.Name(mouse_button)

    hid_button = self._EMULATOR_TO_PASIT_MOUSE_BUTTON[mouse_button]

    expected = hid.get_expected_mouse_events(
        pasit_hid.PasitHID.MouseAction.CLICK, hid_button
    )

    captured = []
    retry.retry(
        lambda: captured.extend(hid.get_captured_mouse_events()),
        until=lambda _: captured == expected,
        policy=retry.RetryPolicy(max_tries=2, delay_seconds=1),
    )
    asserts.assert_equal(
        expected, captured, f'Mouse button events mismatch for {button_name}'
    )

  def verify_input(self, hid: pasit_hid.PasitHID) -> None:
    """Verify both keyboard and mouse input."""
    logging.info('Starting comprehensive HID input verification...')
    self.verify_keyboard_input(hid)
    self.verify_mouse_input(hid)
    logging.info('Comprehensive HID input verification complete.')
