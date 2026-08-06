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

"""Unit tests for android_pasit_fwupd module, which handles fwupd operations."""

import os
import unittest
from unittest import mock
from lib.pasit.android import android_pasit_fwupd
from lib.pasit.base import base_pasit_fwupd


def get_testdata_path() -> str:
  """Locates the testdata directory, handling both packed and unpacked runs."""
  path: str = os.path.abspath(__file__)
  while path and not os.path.isdir(path):
    path = os.path.dirname(path)

  local_path: str = os.path.join(path, 'testdata')
  packed_path: str = os.path.join(path, 'android', 'testdata')

  if os.path.isdir(local_path):
    return local_path
  elif os.path.isdir(packed_path):
    return packed_path
  else:
    raise FileNotFoundError(
        f'Could not find testdata directory. Tried {local_path} and'
        f' {packed_path}'
    )


TESTDATA_PATH = get_testdata_path()


class AndroidPasitFwupdTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    self.mock_android_device = mock.MagicMock()
    self.fwupd = android_pasit_fwupd.AndroidPasitFwupd(self.mock_android_device)

  def test_get_devices_success(self):
    # Load test data
    file_path = os.path.join(TESTDATA_PATH, 'fwupmgr_devices.json')
    with open(file_path, 'rb') as f:
      mock_output = f.read()

    self.mock_android_device.adb.shell.return_value = mock_output

    devices = self.fwupd.get_devices()

    self.mock_android_device.adb.shell.assert_called_once_with(
        ['fwupdmgr', 'get-devices', '--json']
    )
    self.assertEqual(3, len(devices))

    expected_device_1 = base_pasit_fwupd.FwupdDevice(
        name='Acer D501 Dock HDMI Converter',
        device_id='b155ea855cf79a654025abc629aba9280ead1ff5',
        parent_device_id='ff75e69eba7f7bc73bf2e2524de4c41d32d61506',
        composite_id='ff75e69eba7f7bc73bf2e2524de4c41d32d61506',
        instance_ids=['USB\\VID_2BEF&PID_1009&I2C_01'],
        guid=['ec9f6cf0-5a31-56b4-8a58-07099e5af801'],
        plugin='rts54hub',
        protocols=['com.realtek.rts54.i2c'],
        flags=[
            'updatable',
            'dual-image',
            'usable-during-update',
            'signed-payload',
        ],
        vendor='Realtek',
        vendor_ids=['USB:0x2BEF'],
        version='5.0',
        version_format='pair',
    )
    expected_device_2 = base_pasit_fwupd.FwupdDevice(
        name='Acer D501 Dock USB Hub',
        device_id='ff75e69eba7f7bc73bf2e2524de4c41d32d61506',
        guid=['some-guid-for-usb-hub'],
        plugin='rts54hub',
        flags=['updatable', 'registered'],
        vendor='Realtek',
        version='0.9',
        version_format='pair',
    )
    expected_device_3 = base_pasit_fwupd.FwupdDevice(
        name='D501',
        device_id='some-other-device-id',
        guid=['guid-for-d501'],
        plugin='rts54hub',
        flags=['updatable', 'registered'],
        vendor='Realtek',
        version='2.0.10832',
        version_format='pair',
    )

    self.assertEqual(expected_device_1, devices[0])
    self.assertEqual(expected_device_2, devices[1])
    self.assertEqual(expected_device_3, devices[2])


if __name__ == '__main__':
  unittest.main()
