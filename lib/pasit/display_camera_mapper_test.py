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

"""Unit tests for the DisplayCameraMapper caching logic."""

import unittest
from unittest import mock

from lib.pasit import display_camera_mapper
from lib.pasit import display_painter
from lib.pasit import pasit_display
from lib.pasit.passport import passport_host


class FakeAndroidDisplayId(pasit_display.PasitDisplay.DisplayId):
  """Fake class simulating AndroidDisplayId with stable unique_id and human_readable_id."""

  def __new__(
      cls, display_id: str, unique_id: str, human_readable_id: str = ''
  ) -> 'FakeAndroidDisplayId':
    obj = pasit_display.PasitDisplay.DisplayId.__new__(
        cls, display_id, human_readable_id
    )
    obj._unique_id = unique_id
    return obj

  @property
  def unique_id(self) -> str:
    return self._unique_id


class DisplayCameraMapperCacheTest(unittest.TestCase):
  """Unit tests for DisplayCameraMapper caching logic."""

  def setUp(self):
    super().setUp()
    self.mock_passport = mock.create_autospec(passport_host.PassportHost)
    self.mock_display = mock.create_autospec(pasit_display.PasitDisplay)
    self.mock_painter = mock.create_autospec(display_painter.DisplayPainter)

    # Reset the module level cache before each test
    display_camera_mapper._display_to_camera_cache = {}

  def test_unique_human_readable_id_caches_cleanly(self):
    """Tests that unique display names are cached using human_readable_id."""
    display_id = FakeAndroidDisplayId('display_1', 'uid_1', 'DELL P2725DE')
    self.mock_display.get_display_ids.return_value = [display_id]

    mapper = display_camera_mapper.DisplayCameraMapper(
        self.mock_passport, self.mock_display, self.mock_painter, '/tmp'
    )

    with mock.patch.object(
        mapper,
        '_run_runtime_color_mapping',
        return_value={display_id: 'camera_1'},
    ) as mock_runtime:
      result = mapper.map_displays_to_cameras()

      mock_runtime.assert_called_once_with([display_id])
      self.assertEqual(result, {display_id: 'camera_1'})
      # Verify key is purely the stable human_readable_id
      self.assertEqual(
          display_camera_mapper._display_to_camera_cache,
          {'DELL P2725DE': 'camera_1'},
      )

  def test_duplicate_human_readable_ids_append_unique_id(self):
    """Tests disambiguation when identical models are connected simultaneously."""
    display_1 = FakeAndroidDisplayId('display_1', 'uid_1', 'DELL P2725DE')
    display_2 = FakeAndroidDisplayId('display_2', 'uid_2', 'DELL P2725DE')
    self.mock_display.get_display_ids.return_value = [display_1, display_2]

    mapper = display_camera_mapper.DisplayCameraMapper(
        self.mock_passport, self.mock_display, self.mock_painter, '/tmp'
    )

    with mock.patch.object(
        mapper,
        '_run_runtime_color_mapping',
        return_value={display_1: 'camera_1', display_2: 'camera_2'},
    ) as mock_runtime:
      result = mapper.map_displays_to_cameras()

      mock_runtime.assert_called_once_with([display_1, display_2])
      self.assertEqual(result, {display_1: 'camera_1', display_2: 'camera_2'})
      # Verify keys embed hardware UID to disambiguate active duplicates safely
      self.assertEqual(
          display_camera_mapper._display_to_camera_cache,
          {
              'DELL P2725DE_uid_1': 'camera_1',
              'DELL P2725DE_uid_2': 'camera_2',
          },
      )

  def test_cache_hit_skips_runtime_mapping(self):
    """Tests that when all displays are cached, runtime mapping is skipped."""
    display_id = FakeAndroidDisplayId('display_1', 'uid_1', 'DELL P2725DE')
    self.mock_display.get_display_ids.return_value = [display_id]

    display_camera_mapper._display_to_camera_cache = {
        'DELL P2725DE': 'camera_1'
    }

    mapper = display_camera_mapper.DisplayCameraMapper(
        self.mock_passport, self.mock_display, self.mock_painter, '/tmp'
    )

    with mock.patch.object(
        mapper, '_run_runtime_color_mapping'
    ) as mock_runtime:
      result = mapper.map_displays_to_cameras()

      mock_runtime.assert_not_called()
      self.assertEqual(result, {display_id: 'camera_1'})

  def test_partial_cache_hit_runs_full_runtime_mapping(self):
    """Tests that if one display is missing from cache, it runs full mapping."""
    display_1 = FakeAndroidDisplayId('display_1', 'uid_1', 'Built-in Screen')
    display_2 = FakeAndroidDisplayId('display_2', 'uid_2', 'DELL P2725DE')
    self.mock_display.get_display_ids.return_value = [display_1, display_2]

    display_camera_mapper._display_to_camera_cache = {
        'Built-in Screen': 'camera_1'
    }

    mapper = display_camera_mapper.DisplayCameraMapper(
        self.mock_passport, self.mock_display, self.mock_painter, '/tmp'
    )

    with mock.patch.object(
        mapper,
        '_run_runtime_color_mapping',
        return_value={display_1: 'camera_1', display_2: 'camera_2'},
    ) as mock_runtime:
      result = mapper.map_displays_to_cameras()

      mock_runtime.assert_called_once_with([display_1, display_2])
      self.assertEqual(result, {display_1: 'camera_1', display_2: 'camera_2'})
      self.assertEqual(
          display_camera_mapper._display_to_camera_cache,
          {'Built-in Screen': 'camera_1', 'DELL P2725DE': 'camera_2'},
      )


if __name__ == '__main__':
  unittest.main()
