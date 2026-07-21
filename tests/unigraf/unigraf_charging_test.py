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

"""VBUS checking charging tests for Unigraf UTC274 continuous testing testbeds."""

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


class UnigrafChargingTest(unigraf_base_test.UnigrafBaseTest):
  """VBUS charging and voltage verification tests between two connected UTC274 devices across both electrical channels."""

  def _test_pdo_voltage(
      self,
      source_utc: usb.PassportUsbServiceClient,
      sink_utc: usb.PassportUsbServiceClient,
      port: int,
      label: str,
      pdo_index: int,
      expected_mv: int,
  ):
    """Configures source PDO count and verifies VBUS voltage on both testers."""
    logging.info(
        '[%s] Configuring channel for PDO count %d (expecting ~%d mV VBUS)',
        label,
        pdo_index,
        expected_mv,
    )
    sink_utc.active_port = None
    source_utc.active_port = None
    source_utc.pd_enabled = True
    sink_utc.pd_enabled = True
    source_utc.pd_init_state = usb.InitPdState.PD_DFP
    sink_utc.pd_init_state = usb.InitPdState.PD_UFP
    source_utc.power_swap_policy = usb.PdSwapPolicy.PD_SWAP_POLICY_REJECT
    sink_utc.power_swap_policy = usb.PdSwapPolicy.PD_SWAP_POLICY_REJECT
    source_utc.source_pdo_count = pdo_index
    sink_utc.active_port = port
    source_utc.active_port = port
    time.sleep(5)

    source_vol = source_utc.vbus_voltage
    sink_vol = sink_utc.vbus_voltage
    logging.info(
        '[%s] PDO count %d results: Source=%d mV, Sink=%d mV (Expected ~%d mV)',
        label,
        pdo_index,
        source_vol,
        sink_vol,
        expected_mv,
    )

    tolerance_mv = expected_mv * 0.10  # 10% tolerance
    asserts.assert_almost_equal(
        source_vol,
        expected_mv,
        delta=tolerance_mv,
        msg=(
            f'[{label}] Source VBUS voltage ({source_vol} mV) not within 10%'
            f' of expected ({expected_mv} mV) for PDO count {pdo_index}'
        ),
    )
    asserts.assert_almost_equal(
        sink_vol,
        expected_mv,
        delta=tolerance_mv,
        msg=(
            f'[{label}] Sink VBUS voltage ({sink_vol} mV) not within 10% of'
            f' expected ({expected_mv} mV) for PDO count {pdo_index}'
        ),
    )

  def test_vbus_voltage_charging(self):
    """Tests that different VBUS charging voltages (5V, 9V, 15V, 20V) can be provided across both electrical channels."""
    pdos = [
        (1, 5000),  # PDO 1: 5V
        (2, 9000),  # PDO 2: 9V
        (3, 15000),  # PDO 3: 15V
        (4, 20000),  # PDO 4: 20V
    ]
    for (
        primary_utc,
        counterpart_utc,
        port,
        label,
    ) in self.get_electrical_test_channels():
      logging.info('--- Starting VBUS Charging Voltage test on %s ---', label)
      try:
        for pdo_index, expected_mv in pdos:
          self._test_pdo_voltage(
              primary_utc, counterpart_utc, port, label, pdo_index, expected_mv
          )
      finally:
        try:
          logging.info('[%s] Resetting source PDO count to default', label)
          primary_utc.source_pdo_count = usb.DEFAULT_SRC_PDO_COUNT
          counterpart_utc.active_port = None
          primary_utc.active_port = None
        except Exception as e:
          logging.warning('[%s] Failed to reset state in cleanup: %s', label, e)


if __name__ == '__main__':
  test_runner.main()
