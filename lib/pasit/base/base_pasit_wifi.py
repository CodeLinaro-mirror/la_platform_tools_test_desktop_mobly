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

"""Interface for Wifi operations for PASIT testing."""

import abc
import dataclasses
from typing import Any, List


class BasePasitWifi(metaclass=abc.ABCMeta):
  """Interface for WiFi operations for PASIT testing."""

  class Error(Exception):
    """Base exception for WiFi tool operations."""

  @dataclasses.dataclass
  class WifiNetworkInfo:
    """Represents metadata from WifiInfo and ScanResult."""

    ssid: str
    bssid: str | None
    frequency: int | None
    signal_strength: int | None

  def __init__(self, controller: Any):
    self.controller = controller

  @abc.abstractmethod
  def cleanup(self) -> None:
    """Cleans up WiFi state (disconnects and clears profiles)."""
    raise NotImplementedError

  @abc.abstractmethod
  def set_wifi_enabled(self, enabled: bool) -> None:
    """Toggles the WiFi radio state.

    Args:
      enabled: True to enable WiFi, False to disable it.
    """
    raise NotImplementedError

  @abc.abstractmethod
  def is_connected(self) -> bool:
    """Checks if device has an active WiFi connection.

    Returns:
      True if connected, False otherwise.
    """
    raise NotImplementedError

  @abc.abstractmethod
  def scan(self) -> List[WifiNetworkInfo]:
    """Triggers a scan for nearby WiFi networks and retrieves results.

    Returns:
      A list of WifiNetworkInfo objects representing available access points.
    """
    raise NotImplementedError

  @abc.abstractmethod
  def connect(self, ssid: str, password: str | None) -> bool:
    """Connects the device to a WiFi network.

    This method handles both secured and open networks. If a `password` is
    provided, it is used to authenticate against the network.
    If `password` is None or an empty string, the implementation will
    treat the target as an open network.

    Args:
      ssid: The SSID of the network to connect to.
      password: The password for the network, if required.

    Returns:
      True if the connection was successful, False otherwise.
    """
    raise NotImplementedError

  @abc.abstractmethod
  def get_connection_info(self) -> WifiNetworkInfo | None:
    """Retrieves metadata for the current active WiFi connection.

    Returns:
      A WifiNetworkInfo object containing active connection details, or None
      if the device is not connected.
    """
    raise NotImplementedError

  @abc.abstractmethod
  def is_wifi_enabled(self) -> bool:
    """Checks if the WiFi radio is currently enabled."""
    raise NotImplementedError
