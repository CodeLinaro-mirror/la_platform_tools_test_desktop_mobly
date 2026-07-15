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

"""AndroidPasitFwupd handles fwupd operations for PASIT testing on Android devices."""

import json
import logging
from lib.pasit.base import base_pasit_fwupd
from mobly.controllers import android_device


class AndroidPasitFwupd(base_pasit_fwupd.BasePasitFwupd):
  """PasitFwupd for Android devices."""

  def __init__(self, controller: android_device.AndroidDevice):
    super().__init__(controller)
    self.controller: android_device.AndroidDevice = controller

  def get_devices(self) -> list[base_pasit_fwupd.FwupdDevice]:
    logging.info('Getting fwupd devices from Android device.')
    cmd = ['fwupdmgr', 'get-devices', '--json']
    output = self.controller.adb.shell(cmd)
    if not output:
      logging.debug('No output from fwupdmgr.')
      return []
    decoded_output = output.decode('utf-8', errors='ignore').strip()
    try:
      data = json.loads(decoded_output)
      raw_devices = []
      if isinstance(data, list):
        raw_devices = data
      elif isinstance(data, dict) and 'Devices' in data:
        raw_devices = data['Devices']

      devices = []
      for dev in raw_devices:
        devices.append(
            base_pasit_fwupd.FwupdDevice(
                name=dev.get('Name', ''),
                device_id=dev.get('DeviceId', ''),
                parent_device_id=dev.get('ParentDeviceId'),
                composite_id=dev.get('CompositeId'),
                instance_ids=dev.get('InstanceIds', []),
                guid=dev.get('Guid', []),
                plugin=dev.get('Plugin', ''),
                protocols=dev.get('Protocols', []),
                flags=dev.get('Flags', []),
                vendor=dev.get('Vendor', ''),
                vendor_ids=dev.get('VendorIds', []),
                version=dev.get('Version', ''),
                version_format=dev.get('VersionFormat', ''),
                serial_number=dev.get('Serial', ''),
            )
        )
      logging.debug('Parsed fwupd devices: %s', devices)
      return devices
    except json.JSONDecodeError as e:
      raise RuntimeError(
          f'Failed to parse fwupdmgr output: {e}. Output: {decoded_output}'
      ) from e
