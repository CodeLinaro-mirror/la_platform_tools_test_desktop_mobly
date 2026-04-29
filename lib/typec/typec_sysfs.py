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

  def __init__(self, ad: android_device.AndroidDevice):
    self._ad = ad
    self._ad.adb = self._ad.controller.adb

  def get_all_ports_with_partners(self) -> List[str]:
    """Returns a list of all Type-C port names that have a partner connected."""
    connected_ports = []
    try:
      ports = self._ad.adb.shell('ls /sys/class/typec').decode('utf-8').split()
      for port in ports:
        if port.startswith('port') and '-' not in port:
          try:
            res = (
                self._ad.adb.shell(
                    f'ls /sys/class/typec/{port}-partner 2>/dev/null'
                )
                .decode('utf-8')
                .strip()
            )
            if res:
              connected_ports.append(port)
              continue
          except adb.AdbError:
            logging.warning(
                'Failed to read Type-C port %s', port, exc_info=True
            )
            pass

          try:
            res = (
                self._ad.adb.shell(
                    f'ls /sys/class/typec/{port}/{port}-partner* 2>/dev/null'
                )
                .decode('utf-8')
                .strip()
            )
            if res:
              connected_ports.append(port)
          except adb.AdbError:
            logging.warning(
                'Failed to read Type-C port-partner %s-partner',
                port,
                exc_info=True,
            )
            pass
    except adb.AdbError:
      logging.warning('Failed to list Type-C sysfs directory', exc_info=True)
      pass
    return connected_ports

  def get_typec_port_with_partner(self) -> Optional[str]:
    """Finds the first Type-C port name that has a partner connected."""
    ports = self.get_all_ports_with_partners()
    return ports[0] if ports else None

  def is_tbt_mode_active(self, port: str) -> bool:
    """Checks if TBT mode is active for any partner of the given port."""
    path_pattern = f'/sys/class/typec/{port}-partner*'
    partner_dirs = (
        self._ad.adb.shell(f'ls -d {path_pattern}').decode('utf-8').split()
    )

    for p_dir in partner_dirs:
      svid_path = f'{p_dir}/svid'
      try:
        svid = self._ad.adb.shell(f'cat {svid_path}').decode('utf-8').strip()
        if svid == self.TBT_SVID:
          active_path = f'{p_dir}/active'
          active = (
              self._ad.adb.shell(f'cat {active_path}').decode('utf-8').strip()
          )
          if active == 'yes':
            return True
      except adb.AdbError:
        logging.warning(
            'Failed while trying partner directory %s', svid_path, exc_info=True
        )

    return False

  def is_usb4_mode_active(self, port: str) -> bool:
    """Checks if USB4 mode is active for a given port's partner."""
    path = (f'/sys/class/typec/{port}-partner/usb_mode',)
    try:
      mode = self._ad.adb.shell(f'cat {path}').decode('utf-8').strip()
      if '[usb4]' in mode:
        return True
    except adb.AdbError:
      logging.warning(
          'Failed to read Type-C sysfs file %s', path, exc_info=True
      )

    return False
