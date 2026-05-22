# Copyright 2025 Google LLC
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

"""Unit tests for dumpsys_display_parser."""

import os
import sys
import unittest
from unittest import mock
from lib.pasit.android import android_display_id
from lib.pasit.android import dumpsys_display_parser
from lib.pasit.base import base_pasit_display

DisplayId = android_display_id.AndroidDisplayId
DisplayResolution = base_pasit_display.BasePasitDisplay.DisplayResolution
TESTDATA_PATH = os.path.join(
    os.path.dirname(os.path.abspath(sys.argv[0])),
    'android',
    'testdata',
)


class DumpsysDisplayParserTest(unittest.TestCase):
  _INTERNAL_DISPLAY_ID = DisplayId(
      display_id='0',
      unique_id='4613568013223667456',
      human_readable_id='Built-in Screen',
  )
  _EXTERNAL_DISPLAY_ID = DisplayId(
      display_id='6',
      unique_id='-3244557860248354816',
      human_readable_id='HDMI Screen',
  )
  _LID_CLOSED_INTERNAL_DISPLAY_ID = DisplayId(
      display_id='6',
      unique_id='4614471246939239936',
      human_readable_id='Built-in Screen',
  )
  _LID_CLOSED_EXTERNAL_DISPLAY_ID = DisplayId(
      display_id='0',
      unique_id='-5113623805080084878',
      human_readable_id='DELL P2214H',
  )
  _INTERNAL_DISPLAY_RESOLUTION = DisplayResolution(
      width=1920, height=1200, refresh_rate=60.03
  )
  _EXTERNAL_DISPLAY_RESOLUTION = DisplayResolution(
      width=1920, height=1080, refresh_rate=60.0
  )
  _EXTERNAL_2_INTERNAL_DISPLAY_ID = DisplayId(
      display_id='0',
      unique_id='4633222389741387008',
      human_readable_id='Internal Display',
  )
  _EXTERNAL_2_EXTERNAL_DISPLAY_ID = DisplayId(
      display_id='2',
      unique_id='7834298855398834176',
      human_readable_id='P27h-20',
  )

  def setUp(self):
    self.internal_display_lines = self._get_test_data(
        'dumpsys_display_internal.txt'
    ).splitlines()
    self.external_display_lines = self._get_test_data(
        'dumpsys_display_external.txt'
    ).splitlines()
    self.lid_closed_display_lines = self._get_test_data(
        'dumpsys_display_lid_closed.txt'
    ).splitlines()
    self.external_2_display_lines = self._get_test_data(
        'dumpsys_display_external_2.txt'
    ).splitlines()

  def test_get_display_ids_internal_display(self):
    self.parser = self._get_parser(self.internal_display_lines)
    self.assertEqual(
        self.parser.get_display_ids(),
        [
            self._INTERNAL_DISPLAY_ID,
        ],
    )

  def test_get_display_ids_external_display(self):
    self.parser = self._get_parser(self.external_display_lines)
    self.assertEqual(
        self.parser.get_display_ids(),
        [
            self._INTERNAL_DISPLAY_ID,
            self._EXTERNAL_DISPLAY_ID,
        ],
    )

  def test_get_display_ids_lid_closed(self):
    self.parser = self._get_parser(self.lid_closed_display_lines)
    self.assertEqual(
        self.parser.get_display_ids(),
        [
            self._LID_CLOSED_EXTERNAL_DISPLAY_ID,
            self._LID_CLOSED_INTERNAL_DISPLAY_ID,
        ],
    )

  def test_get_display_resolution_internal_display(self):
    self.parser = self._get_parser(self.internal_display_lines)
    self.assertEqual(
        self.parser.get_display_resolution(),
        self._INTERNAL_DISPLAY_RESOLUTION,
    )
    self.assertEqual(
        self.parser.get_display_resolution(self._INTERNAL_DISPLAY_ID),
        self._INTERNAL_DISPLAY_RESOLUTION,
    )

  def test_get_display_resolution_external_display(self):
    self.parser = self._get_parser(self.external_display_lines)
    self.assertEqual(
        self.parser.get_display_resolution(self._EXTERNAL_DISPLAY_ID),
        self._EXTERNAL_DISPLAY_RESOLUTION,
    )

  def test_get_supported_display_resolutions_internal_display(self):
    self.parser = self._get_parser(self.internal_display_lines)
    self.assertEqual(
        self.parser.get_supported_display_resolutions(),
        {
            '1': DisplayResolution(width=1920, height=1200, refresh_rate=60.03),
            '2': DisplayResolution(width=1920, height=1200, refresh_rate=48.02),
        },
    )
    self.assertEqual(
        self.parser.get_supported_display_resolutions(
            self._INTERNAL_DISPLAY_ID
        ),
        {
            '1': DisplayResolution(width=1920, height=1200, refresh_rate=60.03),
            '2': DisplayResolution(width=1920, height=1200, refresh_rate=48.02),
        },
    )

  def test_get_supported_display_resolutions_external_display(self):
    self.parser = self._get_parser(self.external_display_lines)
    self.assertEqual(
        self.parser.get_supported_display_resolutions(
            self._EXTERNAL_DISPLAY_ID
        ),
        {
            id: DisplayResolution(width, height, refresh_rate)
            for id, width, height, refresh_rate in [
                ('51', 1920, 1080, 60.0),
                ('52', 1600, 900, 60.0),
                ('53', 1280, 1024, 75.02),
                ('54', 1280, 1024, 60.02),
                ('55', 1152, 864, 75.0),
                ('56', 1024, 768, 75.03),
                ('57', 1024, 768, 60.0),
                ('58', 800, 600, 75.0),
                ('59', 800, 600, 60.32),
                ('60', 640, 480, 75.0),
                ('61', 640, 480, 59.94),
                ('62', 720, 400, 70.08),
            ]
        },
    )

  def test_get_internal_display_id_internal_display(self):
    self.parser = self._get_parser(self.internal_display_lines)
    self.assertEqual(
        self.parser.get_internal_display_id(),
        self._INTERNAL_DISPLAY_ID,
    )

  def test_get_internal_display_id_external_display(self):
    self.parser = self._get_parser(self.external_display_lines)
    self.assertEqual(
        self.parser.get_internal_display_id(),
        self._INTERNAL_DISPLAY_ID,
    )

  def test_get_internal_display_id_lid_closed(self):
    self.parser = self._get_parser(self.lid_closed_display_lines)
    self.assertEqual(
        self.parser.get_internal_display_id(),
        self._LID_CLOSED_INTERNAL_DISPLAY_ID,
    )

  def test_get_external_display_ids_internal_display(self):
    self.parser = self._get_parser(self.internal_display_lines)
    self.assertEqual(self.parser.get_external_display_ids(), [])

  def test_get_external_display_ids_external_display(self):
    self.parser = self._get_parser(self.external_display_lines)
    self.assertEqual(
        self.parser.get_external_display_ids(),
        [
            self._EXTERNAL_DISPLAY_ID,
        ],
    )

  def test_get_external_display_ids_lid_closed(self):
    self.parser = self._get_parser(self.lid_closed_display_lines)
    self.assertEqual(
        self.parser.get_external_display_ids(),
        [
            self._LID_CLOSED_EXTERNAL_DISPLAY_ID,
        ],
    )

  def test_is_display_on(self):
    self.parser = self._get_parser(self.external_display_lines)
    self.assertTrue(self.parser.is_display_on())
    self.assertTrue(self.parser.is_display_on(self._INTERNAL_DISPLAY_ID))
    self.assertTrue(self.parser.is_display_on(self._EXTERNAL_DISPLAY_ID))

  def test_is_display_on_lid_closed(self):
    self.parser = self._get_parser(self.lid_closed_display_lines)
    self.assertFalse(
        self.parser.is_display_on(self._LID_CLOSED_INTERNAL_DISPLAY_ID)
    )
    self.assertTrue(
        self.parser.is_display_on(self._LID_CLOSED_EXTERNAL_DISPLAY_ID)
    )

  def test_get_internal_display_id_external_2(self):
    self.parser = self._get_parser(self.external_2_display_lines)
    self.assertEqual(
        self.parser.get_internal_display_id(),
        self._EXTERNAL_2_INTERNAL_DISPLAY_ID,
    )

  def test_get_external_display_ids_external_2(self):
    self.parser = self._get_parser(self.external_2_display_lines)
    self.assertEqual(
        self.parser.get_external_display_ids(),
        [self._EXTERNAL_2_EXTERNAL_DISPLAY_ID],
    )

  def test_get_display_resolution_external_2(self):
    self.parser = self._get_parser(self.external_2_display_lines)
    expected_internal_resolution = DisplayResolution(
        width=2880, height=1800, refresh_rate=120.0
    )
    expected_external_resolution = DisplayResolution(
        width=2560, height=1440, refresh_rate=59.95
    )
    self.assertEqual(
        self.parser.get_display_resolution(
            self._EXTERNAL_2_INTERNAL_DISPLAY_ID
        ),
        expected_internal_resolution,
    )
    self.assertEqual(
        self.parser.get_display_resolution(
            self._EXTERNAL_2_EXTERNAL_DISPLAY_ID
        ),
        expected_external_resolution,
    )

  def _get_parser(self, display_lines):
    controller = mock.MagicMock()
    controller.adb.shell.return_value = '\n'.join(display_lines).encode('utf-8')
    return dumpsys_display_parser.DumpsysDisplayParser(controller)

  def _get_test_data(self, file_name):
    file_path = os.path.join(TESTDATA_PATH, file_name)
    with open(file_path, 'r') as f:
      return f.read()


if __name__ == '__main__':
  unittest.main()
