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

"""Data role swap stability tests for Unigraf UTC274 continuous testing testbeds."""

import logging
import time
from lib.pasit.passport import passport_usb_service_client as usb
from mobly import asserts
from mobly import test_runner

# pylint: disable=g-import-not-at-top
try:
  from pasit.unigraf import unigraf_base_test
except ImportError:
  import unigraf_base_test


class UnigrafDataSwapTest(unigraf_base_test.UnigrafBaseTest):
  """PD data role swap stability tests between two connected UTC274 devices across both electrical channels."""

  def _setup_channel(
      self,
      primary_utc: usb.PassportUsbServiceClient,
      counterpart_utc: usb.PassportUsbServiceClient,
      port: int,
      label: str,
      primary_policy: usb.PdSwapPolicy = usb.PdSwapPolicy.PD_SWAP_POLICY_ACCEPT,
      counterpart_policy: usb.PdSwapPolicy = usb.PdSwapPolicy.PD_SWAP_POLICY_ACCEPT,
  ):
    """Sets up active port, enables PD, and configures swap policies for a specific channel."""
    logging.info(
        'Configuring PD channel %s on active port index %d', label, port
    )
    counterpart_utc.active_port = port
    primary_utc.active_port = port
    counterpart_utc.active_port = None
    primary_utc.active_port = None
    primary_utc.pd_enabled = True
    counterpart_utc.pd_enabled = True
    primary_utc.pd_init_state = usb.InitPdState.PD_DRP
    counterpart_utc.pd_init_state = usb.InitPdState.PD_DRP
    primary_utc.data_swap_policy = primary_policy
    counterpart_utc.data_swap_policy = counterpart_policy
    counterpart_utc.active_port = port
    primary_utc.active_port = port
    time.sleep(5)

  def test_data_role_swap_stability(self):
    """Performs PD data role swap stability tests on both electrical test cable ports (UTC1 Port 1 & UTC2 Port 2)."""
    for (
        primary_utc,
        counterpart_utc,
        port,
        label,
    ) in self.get_electrical_test_channels():
      logging.info(
          '--- Starting Data Role Swap Stability test on %s ---', label
      )
      self._setup_channel(primary_utc, counterpart_utc, port, label)

      initial_primary = primary_utc.data_role
      initial_counterpart = counterpart_utc.data_role
      logging.info(
          '[%s] Initial role state: Primary=%s, Counterpart=%s',
          label,
          initial_primary,
          initial_counterpart,
      )

      if initial_primary == usb.DataRole.DFP:
        roles = [
            (usb.DataRole.UFP, usb.DataRole.DFP),
            (usb.DataRole.DFP, usb.DataRole.UFP),
        ] * 5
      else:
        roles = [
            (usb.DataRole.DFP, usb.DataRole.UFP),
            (usb.DataRole.UFP, usb.DataRole.DFP),
        ] * 5

      for i, (target_primary_role, expected_counterpart_role) in enumerate(
          roles
      ):
        logging.info(
            '[%s] Iteration %d: Requesting primary role -> %s',
            label,
            i,
            target_primary_role,
        )
        primary_utc.data_role = target_primary_role
        time.sleep(5)

        curr_primary = primary_utc.data_role
        curr_counterpart = counterpart_utc.data_role
        logging.info(
            '[%s] Iteration %d results: Primary=%s, Counterpart=%s',
            label,
            i,
            curr_primary,
            curr_counterpart,
        )

        asserts.assert_equal(
            curr_primary,
            target_primary_role,
            f'[{label}] Iteration {i}: Primary failed to transition to'
            f' {target_primary_role}',
        )
        asserts.assert_equal(
            curr_counterpart,
            expected_counterpart_role,
            f'[{label}] Iteration {i}: Counterpart failed to transition to'
            f' {expected_counterpart_role}',
        )

  def test_data_role_swap_rejection(self):
    """Tests that PD data role swap is cleanly rejected on both electrical test cable ports."""
    for (
        primary_utc,
        counterpart_utc,
        port,
        label,
    ) in self.get_electrical_test_channels():
      logging.info(
          '--- Starting Data Role Swap Rejection test on %s ---', label
      )
      self._setup_channel(
          primary_utc,
          counterpart_utc,
          port,
          label,
          primary_policy=usb.PdSwapPolicy.PD_SWAP_POLICY_ACCEPT,
          counterpart_policy=usb.PdSwapPolicy.PD_SWAP_POLICY_REJECT,
      )

      initial_primary_role = primary_utc.data_role
      initial_counterpart_role = counterpart_utc.data_role
      logging.info(
          '[%s] Initial role state before rejection test: Primary=%s,'
          ' Counterpart=%s',
          label,
          initial_primary_role,
          initial_counterpart_role,
      )

      if initial_primary_role == usb.DataRole.DFP:
        target_role = usb.DataRole.UFP
      else:
        target_role = usb.DataRole.DFP

      logging.info(
          '[%s] Attempting to change primary role -> %s (expecting rejection'
          ' from counterpart)',
          label,
          target_role,
      )
      try:
        primary_utc.data_role = target_role
      except Exception as e:
        logging.info(
            '[%s] Caught expected exception on rejected data role swap: %s',
            label,
            e,
        )

      time.sleep(3)
      asserts.assert_equal(
          primary_utc.data_role,
          initial_primary_role,
          f'[{label}] Primary data role changed from {initial_primary_role}'
          ' despite swap rejection',
      )
      asserts.assert_equal(
          counterpart_utc.data_role,
          initial_counterpart_role,
          f'[{label}] Counterpart data role changed from'
          f' {initial_counterpart_role} despite swap rejection',
      )


if __name__ == '__main__':
  test_runner.main()
