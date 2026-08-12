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

"""Unit tests for USBDisablePolicy in device_specific_policy."""

import unittest
from unittest import mock
from lib.pasit.android import android_pasit_file
from lib.pasit.android import device_specific_policy


class USBDisablePolicyTest(unittest.TestCase):
  """Unit test cases verifying USB device disabling across model policy rules."""

  @mock.patch.object(android_pasit_file, 'AndroidPasitFile', autospec=True)
  def test_disable_usb_devices_for_sapphire_match(self, mock_file_class):
    mock_device = mock.MagicMock()
    mock_device.model = 'sapphire'
    mock_file_tools = mock_file_class.return_value
    mock_file_tools.list_files.return_value = ['/sys/bus/usb/devices/1-1']
    mock_file_tools.exists.side_effect = lambda path: True
    mock_device.controller.adb.shell.side_effect = [
        # cat idVendor idProduct for first policy
        b'18d1 5404\n',
        # echo 1 > remove for first policy
        b'',
        # cat idVendor idProduct for second policy check (no match)
        b'18d1 5404\n',
    ]

    device_specific_policy.USBDisablePolicy.disable_usb_devices(mock_device)

    mock_device.controller.adb.shell.assert_has_calls([
        mock.call([
            'cat',
            '/sys/bus/usb/devices/1-1/idVendor',
            '/sys/bus/usb/devices/1-1/idProduct',
        ]),
        mock.call(['echo 1 > /sys/bus/usb/devices/1-1/remove']),
        mock.call([
            'cat',
            '/sys/bus/usb/devices/1-1/idVendor',
            '/sys/bus/usb/devices/1-1/idProduct',
        ]),
    ])

  @mock.patch.object(android_pasit_file, 'AndroidPasitFile', autospec=True)
  def test_disable_usb_devices_non_matching_model_ignored(
      self, mock_file_class
  ):
    mock_device = mock.MagicMock()
    mock_device.model = 'brya'
    mock_file_tools = mock_file_class.return_value

    device_specific_policy.USBDisablePolicy.disable_usb_devices(mock_device)
    mock_file_tools.list_files.assert_not_called()


if __name__ == '__main__':
  unittest.main()
