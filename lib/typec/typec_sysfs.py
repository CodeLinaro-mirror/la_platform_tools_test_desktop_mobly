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

"""Library for interacting with Type-C sysfs on Android devices."""

import logging
from typing import List, Optional

from mobly.controllers import android_device
from mobly.controllers.android_device_lib import adb


class TypeCSysfs:
  """Helper class to interact with Type-C sysfs."""

  TBT_SVID = '0x8087'
  DP_SVID = '0xff01'

  def __init__(self, ad: android_device.AndroidDevice):
    self._ad = ad
    self.adb = self._ad.controller.adb

  def get_all_ports_with_partners(self) -> List[str]:
    """Returns a list of all Type-C port names that have a partner connected."""
    connected_ports = []
    try:
      ports = self.adb.shell('ls /sys/class/typec').decode('utf-8').split()
    except adb.AdbError:
      logging.warning('Failed to list /sys/class/typec')
      return []

    for port in ports:
      if port.startswith('port') and '-' not in port:
        path = f'/sys/class/typec/{port}-partner'
        try:
          if self.adb.shell(f'ls {path} 2>/dev/null').decode('utf-8').strip():
            connected_ports.append(port)
        except adb.AdbError:
          logging.warning('Failed to read Type-C port %s-partner', port)

    return connected_ports

  def get_typec_port_with_partner(self) -> Optional[str]:
    """Finds the first Type-C port name that has a partner connected."""
    ports = self.get_all_ports_with_partners()
    return ports[0] if ports else None

  def is_tbt_mode_active(self, port: str) -> bool:
    """Checks if TBT mode is active for a given port's partner."""
    return self.is_mode_active(port, self.TBT_SVID)

  def is_dp_mode_active(self, port: str) -> bool:
    """Checks if DP mode is active for a given port's partner."""
    return self.is_mode_active(port, self.DP_SVID)

  def is_mode_active(self, port: str, mode: str) -> bool:
    """Checks if the given mode is active for a partner of the given port."""
    path_glob = f'/sys/class/typec/{port}-partner*'
    partner_dirs = self.adb.shell(f'ls -d {path_glob}').decode('utf-8').split()

    for p_dir in partner_dirs:
      svid_path = f'{p_dir}/svid'
      try:
        svid = self.adb.shell(f'cat {svid_path}').decode('utf-8').strip()
      except adb.AdbError:
        logging.warning(
            'Failed while trying to `cat` partner directory %s', svid_path
        )
        continue

      active_path = f'{p_dir}/active'
      try:
        if svid == mode:
          active = self.adb.shell(f'cat {active_path}').decode('utf-8').strip()
          if active == 'yes':
            return True
      except adb.AdbError:
        logging.warning('Failed to read Type-C sysfs file %s', active_path)

    return False

  def is_usb4_mode_active(self, port: str) -> bool:
    """Checks if USB4 mode is active for a given port's partner."""
    path = f'/sys/class/typec/{port}-partner/usb_mode'
    try:
      mode = self.adb.shell(f'cat {path}').decode('utf-8').strip()
    except adb.AdbError:
      logging.warning('Failed to read Type-C sysfs file %s', path)
      return False
    logging.info('USB mode: %s', mode)
    return '[usb4]' in mode
