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

"""Helper class for HID testing tools for PASIT tests."""

import logging
from typing import Callable, List

from lib.pasit import hid_emulator
from lib.pasit import pasit_hid
from lib.pasit import test_policy
from lib.utils import retry


class HIDHelper:
  """Helper class for HID operations."""

  def __init__(self, emulator: hid_emulator.HIDEmulator):
    self.emulator = emulator

  def initialize_hid_emulator(self) -> None:
    """Initializes the HID emulator.

    Retries the initialization based on the retry policy until successful.

    Raises:
      hid_emulator.HIDEmulator.Error: If the HID emulator fails to initialize.
    """
    retry.retry(
        self.emulator.initialize,
        policy=test_policy.HIDTestPolicy.DETECT_HID_EMULATOR_RETRY_POLICY,
        exceptions=(hid_emulator.HIDEmulator.Error,),
    )

  def wait_for_hid_connected(self, hid: pasit_hid.PasitHID) -> bool:
    """Waits for the HID emulator to be connected to the DUT.

    Args:
      hid: The PasitHID object to use for verifying the HID emulator devices.

    Returns:
      True if the HID emulator is connected to the DUT, False otherwise.
    """
    try:
      hid_emulator_devices = self._wait_for_stable_hid_emulator_devices(hid)
    except retry.StabilizationTimeoutError:
      logging.exception(
          'Timed out waiting for HID emulator devices to stabilize.'
      )
      return False
    logging.info('HID emulator devices seen by DUT: %s', hid_emulator_devices)
    return True

  def wait_for_captured_events(
      self,
      expected_events: List[str],
      get_captured_events: Callable[[], List[str]],
  ) -> List[str]:
    """Waits for the captured key events to match the expected key events.

    Args:
      expected_events: The expected events to be captured.
      get_captured_events: A function that returns the captured events.

    Returns:
      The list of captured events.
    """
    captured = []
    retry.retry(
        lambda: captured.extend(get_captured_events()),
        until=lambda _: captured == expected_events,
        policy=retry.RetryPolicy(max_tries=2, delay_seconds=1),
    )
    return captured

  def _wait_for_stable_hid_emulator_devices(
      self, hid: pasit_hid.PasitHID
  ) -> list[pasit_hid.PasitHID.DeviceInfo]:
    """Waits for the HID emulator devices to be stable."""
    # TODO: b/491864518 - Replace this with retry with
    # DETECT_EXTERNAL_HID_DEVICES_RETRY_POLICY once the bug is fixed.
    return retry.wait_for_stable_value(
        lambda: self._get_hid_emulator_devices(hid),
        timeout_seconds=test_policy.HIDTestPolicy.STABLE_TIMEOUT_SECONDS,
        delay_seconds=test_policy.HIDTestPolicy.STABLE_POLLING_INTERVAL_SECONDS,
        required_stable_duration_seconds=test_policy.HIDTestPolicy.STABLE_REQUIRED_DURATION_SECONDS,
        criteria=lambda devices: len(devices)
        == test_policy.HIDTestPolicy.NUM_HID_DEVICES_EXPECTED,
        value_name='HID emulator devices',
    )

  def _get_hid_emulator_devices(
      self, hid: pasit_hid.PasitHID
  ) -> list[pasit_hid.PasitHID.DeviceInfo]:
    """Returns the HID emulator devices connected to the DUT."""
    logging.debug(
        'Passport HID devices: %s', self.emulator.get_hid_emulator_devices()
    )
    return hid.get_hid_emulator_devices()
