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

"""Module test for Ethernet speed performance using iperf3.

             DUT (Linux/Android with root)
              |
     USB programmable hub
              |
    --------------------------
    |        |       |       |
Dongle1  Dongle2  Dongle3 Dongle4  .....
    |--------|       |-------|
     (Pair 1)         (Pair 2)
"""

import json
import logging
import time

from lib.pasit.passport import passport_host
from lib.utils import retry
from mobly import asserts
from mobly import base_suite
from mobly import base_test
from mobly import config_parser
from mobly import suite_runner
from mobly.controllers import android_device
from mobly.controllers.android_device_lib import adb

from . import dongle


class DesktopInternalEthernetSpeedTestCases(base_test.BaseTestClass):
  """Test suite for verifying Ethernet dongle speed performance."""

  ENUMERATION_TIMEOUT = 10  # seconds
  LINK_UP_TIMEOUT = 15  # seconds
  POLL_INTERVAL = 1  # seconds
  IPERF_TIMEOUT = 15  # seconds

  def setup_class(self):
    """Initializes controllers and the rest of the dongle manager."""
    super().setup_class()
    # Register controllers
    self.ads = self.register_controller(android_device)
    self.dut = self.ads[0]
    self.passport = self.register_controller(passport_host)[0]

    # Ensure root access on DUT for namespace operations
    logging.info("Ensuring root access on DUT.")
    self.dut.adb.root()

    # Finish initializing the dongle manager.
    self.dongle_manager.attach_dut(self.dut)
    self.dongle_manager.attach_passport(self.passport)

    # Verify iperf3 is available on DUT
    try:
      self.dut.adb.shell("which iperf3")
    except adb.AdbError as e:
      asserts.fail(f"iperf3 is not installed on DUT: {e}")

  def setup_test(self) -> None:
    """Ensures all dongles are powered off before each test case."""
    logging.info("Powering down all dongles for test setup.")
    self.dongle_manager.set_all_dongle_connect_state(
        dongle.EthDongle.ConnectionState.DISCONNECTED
    )
    # Allow a fixed time for all dongles to de-enumerate.
    time.sleep(self.ENUMERATION_TIMEOUT)

  def pre_run(self):
    """Dynamically generates tests for each discovered dongle pair."""
    # Create the dongle manager so that we can easily find the devices.
    self.dongle_manager = dongle.DongleManager(self.controller_configs)

    # Find unique pairs to test
    visited_macs = set()
    pairs = []
    for d in self.dongle_manager.dongles:
      if d.mac not in visited_macs:
        partner = d.partner
        if partner:
          pairs.append((d, partner))
          visited_macs.add(d.mac)
          visited_macs.add(partner.mac)
        else:
          logging.warning(
              "Dongle %s has no partner, skipping speed test.", d.mac
          )

    self.generate_tests(
        test_logic=self._test_speed_performance,
        name_func=lambda d, p: (
            f"test_speed_{d.model.replace(' ', '_')}_and_{p.model.replace(' ', '_')}"
        ),
        arg_sets=pairs,
    )

  def _run_cmd(self, cmd: str) -> str:
    """Runs a command on the DUT and logs it."""
    logging.info("Running on DUT: %s", cmd)
    try:
      # Use shell with long timeout to avoid premature failure during iperf
      out = (
          self.dut.adb.shell(cmd, timeout=self.IPERF_TIMEOUT + 5)
          .decode("utf-8")
          .strip()
      )
      logging.debug("Result: %s", out)
      return out
    except adb.AdbError as e:
      logging.error("Command failed: %s, error: %s", cmd, e)
      raise e

  def _cleanup_namespaces(self, ns1: str, ns2: str):
    """Cleans up namespaces, ignoring errors."""
    logging.info("Cleaning up namespaces %s and %s", ns1, ns2)
    for ns in [ns1, ns2]:
      try:
        self.dut.adb.shell(f"ip netns del {ns}")
      except adb.AdbError as e:
        logging.warning("Failed to delete namespace %s: %s", ns, e)

  def _kill_iperf3_server(self, ns: str):
    """Kills the iperf3 server in the given namespace."""
    logging.info("Killing iperf3 server in namespace %s.", ns)
    try:
      # Use -x to avoid matching pkill itself, and || true to ignore
      # "process not found" errors
      self.dut.adb.shell(f"ip netns exec {ns} pkill -x iperf3 || true")
    except adb.AdbError as e:
      logging.warning(
          "Failed to kill iperf3 server in namespace %s: %s", ns, e
      )

  def _parse_iperf3_json(self, json_str: str) -> float:
    """Parses iperf3 JSON output and returns throughput in Mbps."""
    try:
      # Find JSON boundaries in case of extra output
      start = json_str.find("{")
      end = json_str.rfind("}")
      if start != -1 and end != -1:
        json_str = json_str[start : end + 1]
      data = json.loads(json_str)

      if "error" in data:
        asserts.fail(f"iperf3 reported error: {data['error']}")

      bps = data["end"]["sum_received"]["bits_per_second"]
      return bps / 1e6  # Convert to Mbps
    except (json.JSONDecodeError, KeyError, TypeError) as e:
      logging.error(
          "Failed to parse iperf3 JSON: %s. Raw output: %s", e, json_str
      )
      asserts.fail(f"Failed to parse iperf3 output: {e}")

  def _test_speed_performance(self, d1: dongle.EthDongle, d2: dongle.EthDongle):
    """Verifies speed performance between a pair of dongles."""
    logging.info("Testing speed between %s and %s", d1, d2)

    # Power on both dongles
    logging.info("Powering on both dongles.")
    self.dongle_manager.set_dongle_connect_state(
        d1, dongle.EthDongle.ConnectionState.CONNECTED
    )
    self.dongle_manager.set_dongle_connect_state(
        d2, dongle.EthDongle.ConnectionState.CONNECTED
    )

    # Verify both are enumerated
    self.wait_for_enumeration(d1, dongle.EthDongle.EnumerationState.ENUMERATED)
    self.wait_for_enumeration(d2, dongle.EthDongle.EnumerationState.ENUMERATED)

    # Verify both have an active link
    self.wait_for_connection_state(
        d1, dongle.EthDongle.ConnectionState.CONNECTED
    )
    self.wait_for_connection_state(
        d2, dongle.EthDongle.ConnectionState.CONNECTED
    )

    iface1 = d1.interface
    iface2 = d2.interface

    ns1 = f"netns_{iface1}"
    ns2 = f"netns_{iface2}"

    # Pre-cleanup to ensure clean state
    self._cleanup_namespaces(ns1, ns2)

    try:
      # Setup Namespaces
      self._run_cmd(f"ip netns add {ns1}")
      self._run_cmd(f"ip netns add {ns2}")

      self._run_cmd(f"ip link set {iface1} netns {ns1}")
      self._run_cmd(f"ip link set {iface2} netns {ns2}")

      self._run_cmd(
          f"ip netns exec {ns1} ip addr add 192.168.0.1/24 dev {iface1}"
      )
      self._run_cmd(
          f"ip netns exec {ns2} ip addr add 192.168.0.2/24 dev {iface2}"
      )

      self._run_cmd(f"ip netns exec {ns1} ip link set {iface1} up")
      self._run_cmd(f"ip netns exec {ns2} ip link set {iface2} up")

      # Verify connectivity with ping
      ping_out1 = self._run_cmd(f"ip netns exec {ns1} ping -c 3 192.168.0.2")
      logging.info("Ping ns1 -> ns2: %s", ping_out1)
      ping_out2 = self._run_cmd(f"ip netns exec {ns2} ping -c 3 192.168.0.1")
      logging.info("Ping ns2 -> ns1: %s", ping_out2)

      # Get Negotiated Link Speed (read from ns1/iface1)
      speed_str = self._run_cmd(
          f"ip netns exec {ns1} cat /sys/class/net/{iface1}/speed"
      )
      link_speed_mbps = 0.0
      try:
        link_speed_mbps = float(speed_str)
        logging.info("Negotiated link speed: %f Mbps", link_speed_mbps)
      except ValueError:
        asserts.fail(
            f"Failed to read link speed for {iface1}, got: '{speed_str}'"
        )

      # Run iperf3: d1 (Tx) -> d2 (Rx)
      logging.info("Running iperf3: %s (Tx) -> %s (Rx)", d1.model, d2.model)
      self._run_cmd(f"ip netns exec {ns2} iperf3 -s -D")
      time.sleep(1)  # Give server a moment to start

      try:
        client_out = self._run_cmd(
            f"ip netns exec {ns1} iperf3 -c 192.168.0.2 -J -t 10"
        )
        throughput_d1_to_d2 = self._parse_iperf3_json(client_out)
        logging.info(
            "Throughput %s -> %s: %f Mbps",
            d1.model,
            d2.model,
            throughput_d1_to_d2,
        )
      finally:
        self._kill_iperf3_server(ns2)

      # Run iperf3: d2 (Tx) -> d1 (Rx)
      logging.info("Running iperf3: %s (Tx) -> %s (Rx)", d2.model, d1.model)
      self._run_cmd(f"ip netns exec {ns1} iperf3 -s -D")
      time.sleep(1)

      try:
        client_out = self._run_cmd(
            f"ip netns exec {ns2} iperf3 -c 192.168.0.1 -J -t 10"
        )
        throughput_d2_to_d1 = self._parse_iperf3_json(client_out)
        logging.info(
            "Throughput %s -> %s: %f Mbps",
            d2.model,
            d1.model,
            throughput_d2_to_d1,
        )
      finally:
        self._kill_iperf3_server(ns1)

      # Compare speeds (fail if throughput is < 85% of link speed)
      threshold = link_speed_mbps * 0.85
      logging.info(
          "Required threshold (85%% of link speed): %f Mbps", threshold
      )

      asserts.assert_greater_equal(
          throughput_d1_to_d2,
          threshold,
          f"Throughput {d1.model} -> {d2.model} ({throughput_d1_to_d2} Mbps) "
          f"is more than 15% below link speed ({link_speed_mbps} Mbps)",
      )

      asserts.assert_greater_equal(
          throughput_d2_to_d1,
          threshold,
          f"Throughput {d2.model} -> {d1.model} ({throughput_d2_to_d1} Mbps) "
          f"is more than 15% below link speed ({link_speed_mbps} Mbps)",
      )

    finally:
      self._cleanup_namespaces(ns1, ns2)
      # Power off dongles
      logging.info("Powering down dongles.")
      self.dongle_manager.set_dongle_connect_state(
          d1, dongle.EthDongle.ConnectionState.DISCONNECTED
      )
      self.dongle_manager.set_dongle_connect_state(
          d2, dongle.EthDongle.ConnectionState.DISCONNECTED
      )

  def wait_for_enumeration(
      self,
      dongle_obj: dongle.EthDongle,
      expected_state: dongle.EthDongle.EnumerationState,
  ):
    """Waits for a dongle to reach the expected enumeration state."""
    final_state = retry.retry(
        func=lambda: dongle_obj.enumeration_state,
        until=lambda state: state == expected_state,
        policy=retry.RetryPolicy(
            max_tries=self.ENUMERATION_TIMEOUT // self.POLL_INTERVAL,
            delay_seconds=self.POLL_INTERVAL,
        ),
    )

    if final_state != expected_state:
      raise TimeoutError(
          f"Dongle {dongle_obj.mac} did not reach enumeration state "
          f"'{expected_state.name}' within {self.ENUMERATION_TIMEOUT}s."
      )

  def wait_for_connection_state(
      self,
      dongle_obj: dongle.EthDongle,
      expected_state: dongle.EthDongle.ConnectionState,
  ):
    """Waits for a dongle's interface to reach the expected connection state."""
    final_state = retry.retry(
        func=lambda: dongle_obj.connection_state,
        until=lambda state: state == expected_state,
        policy=retry.RetryPolicy(
            max_tries=self.LINK_UP_TIMEOUT // self.POLL_INTERVAL,
            delay_seconds=self.POLL_INTERVAL,
        ),
        exceptions=(dongle.InterfaceNotFoundError,),
    )

    if final_state != expected_state:
      raise TimeoutError(
          f"Dongle {dongle_obj.mac} interface did not reach connection state "
          f"'{expected_state.name}' within {self.LINK_UP_TIMEOUT}s."
      )


class DesktopInternalEthernetSpeedTestCasesSuite(base_suite.BaseSuite):
  """Test suite for the Ethernet speed tests."""

  def setup_suite(self, config: config_parser.TestRunConfig):
    passport_host.update_passport_host_config(config)
    self.add_test_class(DesktopInternalEthernetSpeedTestCases, config)


def main() -> None:
  suite_runner.run_suite_class()


if __name__ == "__main__":
  main()
