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

"""AndroidPasitWifi handles Wifi methods for testing on Android devices."""

import logging
from typing import Any, Dict, List

from lib.pasit.base import base_pasit_wifi
from mobly.controllers import android_device
from mobly.snippet import errors


class AndroidPasitWifi(base_pasit_wifi.BasePasitWifi):
  """Android-specific WiFi operations using Mobly Bundled Snippets.

  This class implements the BasePasitWifi interface using Mobly RPCs to
  control WiFi state and connectivity on Android devices.
  """

  def __init__(
      self,
      controller: android_device.AndroidDevice,
  ):
    """Initializes the Android WiFi tool.

    Args:
      controller: The Android device controller object.

    Raises:
      base_pasit_wifi.BasePasitWifi.Error: If the 'mbs' snippet is not
        registered on the controller.
    """
    super().__init__(controller)
    # Clear any lingering WiFi configurations from previous runs.
    self.cleanup()

    if not hasattr(self.controller, 'mbs'):
      raise self.Error(
          "MBS snippet not loaded. Ensure SnippetTools registered 'mbs'."
      )

  def cleanup(self) -> None:
    """Cleans up the WiFi state on the Android device.

    Removes all configured networks to ensure a clean
    state for subsequent tests.

    Raises:
      base_pasit_wifi.BasePasitWifi.Error: If the cleanup RPC fails.
    """
    try:
      self.controller.mbs.wifiClearConfiguredNetworks()
    except errors.ApiError as e:
      raise base_pasit_wifi.BasePasitWifi.Error(f'Failed to cleanup WiFi: {e}')

  def set_wifi_enabled(self, enabled: bool) -> None:
    logging.info('Setting WiFi enabled state to %s', enabled)
    if enabled:
      self.controller.mbs.wifiEnable()
    else:
      self.controller.mbs.wifiDisable()

  def is_wifi_enabled(self) -> bool:
    return self.controller.mbs.wifiIsEnabled()

  def scan(self) -> List[base_pasit_wifi.BasePasitWifi.WifiNetworkInfo]:
    results = self.controller.mbs.wifiScanAndGetResults()
    return [self._create_wifi_network_info(r) for r in results]

  def connect(self, ssid: str, password: str | None) -> bool:
    logging.info('Connecting to WiFi network: %s', ssid)
    self.controller.mbs.wifiConnectSimple(ssid, password)
    return self.is_connected()

  def is_connected(self) -> bool:
    return self.controller.mbs.isWifiConnected()

  def get_connection_info(
      self,
  ) -> base_pasit_wifi.BasePasitWifi.WifiNetworkInfo | None:
    if not self.is_connected():
      return None

    info = self.controller.mbs.wifiGetConnectionInfo()
    # Handle default 'unknown' strings or missing SSIDs
    ssid = info.get('SSID')
    if not ssid or ssid == '<unknown ssid>':
      return None

    return self._create_wifi_network_info(info) if info else None

  def _create_wifi_network_info(
      self, data: Dict[str, Any]
  ) -> base_pasit_wifi.BasePasitWifi.WifiNetworkInfo:
    """Instantiates a WifiNetworkInfo object from raw snippet data.

    Args:
      data: The raw dictionary returned by the Mobly RPC.

    Returns:
      A populated BasePasitWifi.WifiNetworkInfo dataclass instance.
    """
    ssid = (
        data.get('SSID', '').strip('"')
        if isinstance(data.get('SSID'), str)
        else ''
    )

    signal_keys = ('RSSI', 'rssi', 'Level', 'level')
    signal = next(
        (data[k] for k in signal_keys if data.get(k) is not None), None
    )

    return base_pasit_wifi.BasePasitWifi.WifiNetworkInfo(
        ssid=ssid,
        bssid=data.get('BSSID', None),
        frequency=data.get('frequency', None),
        signal_strength=signal,
    )
