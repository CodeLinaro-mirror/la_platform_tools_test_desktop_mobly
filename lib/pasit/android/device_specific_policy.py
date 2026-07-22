# Copyright (C) 2026 The Android Open Source Project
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

"""Device-specific USB management policies across PASIT configurations."""

from __future__ import annotations

import logging
import os
from typing import TYPE_CHECKING

from lib.pasit.android import android_pasit_file
from mobly.controllers.android_device_lib import adb

if TYPE_CHECKING:
  from lib.pasit.android import android_pasit_device  # pylint: disable=g-import-not-at-top


class USBDisablePolicy:
  """Defines model-specific USB disabling rules and execution policies."""

  DISABLE_USB_POLICY = [
      {'model': 'sapphire', 'vid': '18d1', 'pid': '5404'},
      {'model': 'sapphire', 'vid': '2808', 'pid': '0001'},
  ]

  @classmethod
  def disable_usb_devices(
      cls, device: android_pasit_device.AndroidPasitDevice
  ) -> None:
    """Disables model-specific USB devices matching configured table policies."""
    file_tools = android_pasit_file.AndroidPasitFile(device.controller)
    for policy in cls.DISABLE_USB_POLICY:
      if policy['model'] == device.model:
        cls._disable_usb_device(
            device, file_tools, policy['vid'], policy['pid']
        )

  @classmethod
  def _find_usb_device_dir(
      cls,
      device: android_pasit_device.AndroidPasitDevice,
      file_tools: android_pasit_file.AndroidPasitFile,
      vendor_id: str,
      product_id: str,
  ) -> str | None:
    """Finds the USB device directory matching VID:PID across /sys/bus/usb/devices/."""
    try:
      paths = file_tools.list_files('/sys/bus/usb/devices/')
    except (FileNotFoundError, adb.AdbError) as e:
      logging.error('Failed to list USB device directories: %s', e)
      return None

    device_paths = [p for p in paths if ':' not in os.path.basename(p)]
    for path in device_paths:
      vendor_path = os.path.join(path, 'idVendor')
      product_path = os.path.join(path, 'idProduct')
      if file_tools.exists(vendor_path) and file_tools.exists(product_path):
        try:
          vid_pid = (
              device.controller.adb.shell(['cat', vendor_path, product_path])
              .decode()
              .strip()
              .split()
          )
          if (
              len(vid_pid) == 2
              and vid_pid[0] == vendor_id
              and vid_pid[1] == product_id
          ):
            return os.path.basename(path)
        except adb.AdbError as e:
          logging.warning(
              'Failed to read USB attributes right across %s: %s', path, e
          )
          continue
    return None

  @classmethod
  def _disable_usb_device(
      cls,
      device: android_pasit_device.AndroidPasitDevice,
      file_tools: android_pasit_file.AndroidPasitFile,
      vendor_id: str,
      product_id: str,
  ) -> None:
    """Disables a USB device by writing 1 to its 'remove' system node."""
    device_name = cls._find_usb_device_dir(
        device, file_tools, vendor_id, product_id
    )
    if not device_name:
      logging.info('USB device %s:%s not found', vendor_id, product_id)
      return

    remove_path = f'/sys/bus/usb/devices/{device_name}/remove'
    if not file_tools.exists(remove_path):
      logging.warning('Remove path %s does not exist', remove_path)
      return

    logging.info(
        'Removing USB device %s (%s:%s)', device_name, vendor_id, product_id
    )
    try:
      device.controller.adb.shell([f'echo 1 > {remove_path}'])
      logging.info('Successfully removed USB device %s', device_name)
    except adb.AdbError as e:
      logging.error('Failed to remove USB device %s: %s', device_name, e)
