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

"""Unit tests for lib/utils/skip_helpers.py."""

import unittest
from unittest import mock

from lib.pasit import pasit_test
from lib.utils import skip_helpers


class SkipHelpersTest(unittest.TestCase):

  def test_two_displays_filters_matching_methods(self):
    @skip_helpers.two_displays()
    class DummyDisplayTestClass(pasit_test.PasitTestClass):
      pass

    inst = DummyDisplayTestClass(mock.MagicMock())
    inst.user_params = {'exclude_tags': ['two_displays']}

    def test_plug_in_one_display_dock():
      pass

    def test_plug_in_two_displays_dock():
      pass

    def test_plug_in_two_displays_daisychain():
      pass

    def test_display_count_device_1_daisy_chain_1():
      pass

    def test_display_count_device_1_dock_1():
      pass

    inst.test_plug_in_one_display_dock = test_plug_in_one_display_dock
    inst.test_plug_in_two_displays_dock = test_plug_in_two_displays_dock
    inst.test_plug_in_two_displays_daisychain = (
        test_plug_in_two_displays_daisychain
    )
    inst.test_display_count_device_1_daisy_chain_1 = (
        test_display_count_device_1_daisy_chain_1
    )
    inst.test_display_count_device_1_dock_1 = test_display_count_device_1_dock_1

    test_names = [
        'test_plug_in_one_display_dock',
        'test_plug_in_two_displays_dock',
        'test_plug_in_two_displays_daisychain',
        'test_display_count_device_1_daisy_chain_1',
        'test_display_count_device_1_dock_1',
    ]
    inst.get_existing_test_names = mock.MagicMock(return_value=test_names)

    methods = inst._get_test_methods(test_names)
    filtered_method_names = [m[0] for m in methods]

    self.assertEqual(
        filtered_method_names,
        [
            'test_plug_in_one_display_dock',
            'test_display_count_device_1_dock_1',
        ],
    )

  def test_usb_check_after_power_filters_matching_methods(self):
    @skip_helpers.usb_check_after_power()
    class DummyUsbPowerTestClass(pasit_test.PasitTestClass):
      pass

    inst = DummyUsbPowerTestClass(mock.MagicMock())
    inst.user_params = {'exclude_tags': ['usb_check_after_power']}

    def test_camera_plug_in_on():
      pass

    def test_camera_plug_in_off():
      pass

    def test_camera_plug_in_reboot():
      pass

    inst.test_camera_plug_in_on = test_camera_plug_in_on
    inst.test_camera_plug_in_off = test_camera_plug_in_off
    inst.test_camera_plug_in_reboot = test_camera_plug_in_reboot

    test_names = [
        'test_camera_plug_in_on',
        'test_camera_plug_in_off',
        'test_camera_plug_in_reboot',
    ]
    inst.get_existing_test_names = mock.MagicMock(return_value=test_names)

    methods = inst._get_test_methods(test_names)
    filtered_method_names = [m[0] for m in methods]

    self.assertEqual(filtered_method_names, ['test_camera_plug_in_on'])

  def test_usb_dock_check_after_power_filters_matching_methods(self):
    @skip_helpers.usb_dock_check_after_power()
    class DummyUsbDockPowerTestClass(pasit_test.PasitTestClass):
      pass

    inst = DummyUsbDockPowerTestClass(mock.MagicMock())
    inst.user_params = {'exclude_tags': ['usb_dock_check_after_power']}

    def test_storage_off_dock():
      pass

    def test_storage_off_dockless():
      pass

    inst.test_storage_off_dock = test_storage_off_dock
    inst.test_storage_off_dockless = test_storage_off_dockless

    test_names = ['test_storage_off_dock', 'test_storage_off_dockless']
    inst.get_existing_test_names = mock.MagicMock(return_value=test_names)

    methods = inst._get_test_methods(test_names)
    filtered_method_names = [m[0] for m in methods]

    self.assertEqual(filtered_method_names, ['test_storage_off_dockless'])


if __name__ == '__main__':
  unittest.main()
