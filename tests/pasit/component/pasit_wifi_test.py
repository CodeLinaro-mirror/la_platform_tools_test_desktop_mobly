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

"""A test that exercises PASIT WiFi component functionality."""

import logging
from lib.pasit import pasit_tags
from lib.pasit import pasit_test
from lib.pasit import pasit_wifi
from mobly import asserts
from mobly import base_test
from mobly import test_runner

test_class = base_test.BaseTestClass


@pasit_tags.disabled(bug='b/476089640')
class PasitWifiTest(pasit_test.PasitTestClass):
  """A test that exercises PASIT WiFi component functionality."""

  wifi: pasit_wifi.PasitWifi

  def setup_class(self):
    """Handle the setup for the test class."""
    super().setup_class()
    self.wifi = self.create(pasit_wifi)

  def setup_test(self):
    """Handle the setup for each test case."""
    super().setup_test()
    self.wifi.set_wifi_enabled(True)

  def teardown_test(self):
    """Handle the teardown for each test case."""
    try:
      # Reset WiFi state by clearing configured networks and profiles.
      self.wifi.cleanup()
      self.wifi.set_wifi_enabled(False)
    finally:
      super().teardown_test()

  def test_wifi_enable_disable(self):
    """Verifies that the WiFi radio can be toggled on and off."""
    logging.info('Disabling WiFi')
    self.wifi.set_wifi_enabled(False)
    asserts.assert_false(
        self.wifi.is_wifi_enabled(), 'WiFi radio should be disabled.'
    )

    logging.info('Enabling WiFi')
    self.wifi.set_wifi_enabled(True)
    asserts.assert_true(
        self.wifi.is_wifi_enabled(), 'WiFi radio should be enabled.'
    )

  def test_scan_and_get_results(self):
    """Verifies that WiFi scanning retrieves available networks."""
    results = self.wifi.scan()
    logging.info('Found %d WiFi networks in scan.', len(results))
    asserts.assert_true(len(results) > 0, 'No WiFi networks found in scan.')

    for network in results:
      logging.debug('Scan Result: %s (BSSID: %s)', network.ssid, network.bssid)
      asserts.assert_true(network.bssid, 'Scan result contains empty BSSID.')

  def test_connect_using_defaults(self):
    """Verifies connection by passing credentials at call time."""
    ssid = self.user_params.get('wifi_ssid')
    pwd = self.user_params.get('wifi_password')
    asserts.skip_if(
        not ssid, 'Skipping: "wifi_ssid" not provided in user_params.'
    )

    success = self.wifi.connect(ssid=ssid, password=pwd)

    asserts.assert_true(success, f'Failed to connect to {ssid}')
    asserts.assert_true(
        self.wifi.is_connected(), 'Device reports disconnected.'
    )


if __name__ == '__main__':
  test_runner.main()
