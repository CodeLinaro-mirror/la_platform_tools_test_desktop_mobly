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

"""Unit tests for the DisplayCameraMapper caching and fixed mapping logic."""

import unittest
from unittest import mock

from chromiumos.test.lab.api import pasit_host_pb2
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
    self.mock_passport.topology = None

  def _setup_mock_passport(
      self,
      devices_with_cameras: list[tuple[str, int, str | None, str]],
  ):
    """Setups mock passport with devices.

    Args:
      devices_with_cameras: A list of tuples containing (device_id, device_type,
        model, camera_id). model can be None for DUT.
    """
    observing_cameras = {}
    mock_devices = {}

    for device_id, device_type, model, camera_id in devices_with_cameras:
      observing_cameras[device_id] = camera_id
      mock_device = mock.MagicMock()
      mock_device.id = device_id
      mock_device.type = device_type
      if model is not None:
        mock_device.model = model
      mock_devices[device_id] = mock_device

    self.mock_passport.get_observing_cameras.return_value = observing_cameras
    self.mock_passport.get_device_by_id.side_effect = (
        lambda dev_id, md=mock_devices: md[dev_id]
    )

  def test_fixed_mapping_resolves_cleanly(self):
    """Tests mapping internal and external display directly from static topology."""
    display_internal = FakeAndroidDisplayId('0', 'local:0', 'Built-in Screen')
    display_internal_new = FakeAndroidDisplayId(
        '2', 'local:2', 'Internal Display'
    )
    display_external = FakeAndroidDisplayId('1', 'local:1', 'DELL P2725DE')
    self.mock_display.get_display_ids.return_value = [
        display_internal,
        display_internal_new,
        display_external,
    ]

    self._setup_mock_passport([
        (
            'dut_id',
            pasit_host_pb2.PasitHost.Device.Type.DUT,
            None,
            'camera-serial-number-internal',
        ),
        (
            'monitor_id',
            pasit_host_pb2.PasitHost.Device.Type.MONITOR,
            'DELL P2725DE',
            'camera-serial-number-external',
        ),
    ])

    mapper = display_camera_mapper.DisplayCameraMapper(
        self.mock_passport, self.mock_display, self.mock_painter, '/tmp'
    )

    with mock.patch.object(
        mapper, '_run_runtime_color_mapping'
    ) as mock_runtime:
      result = mapper.map_displays_to_cameras()

      # Verify runtime color matching fallback is bypassed entirely
      mock_runtime.assert_not_called()
      self.assertEqual(
          result,
          {
              display_internal: 'camera-serial-number-internal',
              display_internal_new: 'camera-serial-number-internal',
              display_external: 'camera-serial-number-external',
          },
      )
      # Verify fixed mapping successfully populates persistent cache
      self.assertEqual(
          display_camera_mapper._display_to_camera_cache,
          {
              'Built-in Screen': 'camera-serial-number-internal',
              'Internal Display': 'camera-serial-number-internal',
              'DELL P2725DE': 'camera-serial-number-external',
          },
      )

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

  def test_fixed_mapping_fuzzy_match_ignores_dissimilar_models(self):
    """Tests that fuzzy matching ignores models that are too dissimilar (ratio < 0.65)."""
    display_external = FakeAndroidDisplayId('1', 'local:1', 'DELL P2725DE')
    self.mock_display.get_display_ids.return_value = [display_external]

    self._setup_mock_passport([
        (
            'monitor_id',
            pasit_host_pb2.PasitHost.Device.Type.MONITOR,
            'DELL P2419H',
            'camera-serial-number-external',
        ),
    ])

    mapper = display_camera_mapper.DisplayCameraMapper(
        self.mock_passport, self.mock_display, self.mock_painter, '/tmp'
    )

    with mock.patch.object(
        mapper, '_run_runtime_color_mapping'
    ) as mock_runtime:
      # We expect it to fallback to runtime mapping because fixed mapping
      # should fail
      mock_runtime.return_value = {display_external: 'camera-runtime'}
      result = mapper.map_displays_to_cameras()

      mock_runtime.assert_called_once()
      self.assertEqual(result, {display_external: 'camera-runtime'})

  def test_fixed_mapping_excludes_duplicate_models(self):
    """Tests that duplicate models in topology are excluded from fixed mapping."""
    display_1 = FakeAndroidDisplayId('1', 'local:1', 'DELL P2725DE')
    display_2 = FakeAndroidDisplayId('2', 'local:2', 'DELL P2725DE')
    self.mock_display.get_display_ids.return_value = [display_1, display_2]

    self._setup_mock_passport([
        (
            'monitor_1_id',
            pasit_host_pb2.PasitHost.Device.Type.MONITOR,
            'DELL P2725DE',
            'camera-1',
        ),
        (
            'monitor_2_id',
            pasit_host_pb2.PasitHost.Device.Type.MONITOR,
            'DELL P2725DE',
            'camera-2',
        ),
    ])

    mapper = display_camera_mapper.DisplayCameraMapper(
        self.mock_passport, self.mock_display, self.mock_painter, '/tmp'
    )

    with mock.patch.object(
        mapper, '_run_runtime_color_mapping'
    ) as mock_runtime:
      # Should fallback to runtime mapping for both because they are duplicate
      mock_runtime.return_value = {display_1: 'camera-1', display_2: 'camera-2'}
      result = mapper.map_displays_to_cameras()

      mock_runtime.assert_called_once()
      self.assertEqual(result, {display_1: 'camera-1', display_2: 'camera-2'})

  def test_fixed_mapping_known_models(self):
    """Tests matching for all known models from topology and EDID."""
    known_cases = [
        # (topo_model, edid_model, should_match)
        ('Dell_P2725DE', 'DELL P2725DE', True),
        ('T32UD-40', 'T32UD-40', True),
        ('DELL_3225QE', 'DELL 3225QE', True),
        ('T27QD-40', 'T27QD-40', True),
        ('DELL P2725DE', 'DELL P2419H', False),  # Dissimilar
        (
            'T32UD-40',
            'T27QD-40',
            False,
        ),  # Similar but should not match (ratio 0.625 < 0.65)
    ]

    for topo_model, edid_model, should_match in known_cases:
      with self.subTest(topo_model=topo_model, edid_model=edid_model):
        display_camera_mapper._display_to_camera_cache = {}
        display = FakeAndroidDisplayId('1', 'local:1', edid_model)
        self.mock_display.get_display_ids.return_value = [display]

        self._setup_mock_passport([
            (
                'monitor_id',
                pasit_host_pb2.PasitHost.Device.Type.MONITOR,
                topo_model,
                'camera-1',
            ),
        ])

        mapper = display_camera_mapper.DisplayCameraMapper(
            self.mock_passport, self.mock_display, self.mock_painter, '/tmp'
        )

        with mock.patch.object(
            mapper, '_run_runtime_color_mapping'
        ) as mock_runtime:
          if should_match:
            result = mapper.map_displays_to_cameras()
            mock_runtime.assert_not_called()
            self.assertEqual(result, {display: 'camera-1'})
          else:
            mock_runtime.return_value = {display: 'camera-runtime'}
            result = mapper.map_displays_to_cameras()
            mock_runtime.assert_called_once()
            self.assertEqual(result, {display: 'camera-runtime'})

  def test_fixed_mapping_raises_value_error_for_invalid_device_type(self):
    """Tests that ValueError is raised if a device with camera is not DUT/MONITOR."""
    display = FakeAndroidDisplayId('1', 'local:1', 'DELL P2725DE')
    self.mock_display.get_display_ids.return_value = [display]

    # Device type 2 (e.g. SWITCH or something else, not DUT or MONITOR)
    self._setup_mock_passport([
        ('invalid_device_id', 2, 'SomeModel', 'camera-1'),
    ])

    mapper = display_camera_mapper.DisplayCameraMapper(
        self.mock_passport, self.mock_display, self.mock_painter, '/tmp'
    )

    with self.assertRaisesRegex(ValueError, 'neither DUT nor MONITOR'):
      mapper.map_displays_to_cameras()

  def test_fixed_mapping_raises_value_error_for_monitor_without_model(self):
    """Tests that ValueError is raised if a MONITOR device has no model name."""
    display = FakeAndroidDisplayId('1', 'local:1', 'DELL P2725DE')
    self.mock_display.get_display_ids.return_value = [display]

    # MONITOR with empty model
    self._setup_mock_passport([
        (
            'monitor_id',
            pasit_host_pb2.PasitHost.Device.Type.MONITOR,
            '',
            'camera-1',
        ),
    ])

    mapper = display_camera_mapper.DisplayCameraMapper(
        self.mock_passport, self.mock_display, self.mock_painter, '/tmp'
    )

    with self.assertRaisesRegex(ValueError, 'has no model name'):
      mapper.map_displays_to_cameras()

  def test_process_observing_camera_dut(self):
    """Tests that _process_observing_camera correctly handles DUT devices."""
    self._setup_mock_passport([
        (
            'dut_id',
            pasit_host_pb2.PasitHost.Device.Type.DUT,
            None,
            'camera-1',
        ),
    ])
    mapper = display_camera_mapper.DisplayCameraMapper(
        self.mock_passport, self.mock_display, self.mock_painter, '/tmp'
    )
    monitor_models = {}
    duplicate_models = set()
    mapper._process_observing_camera(
        'dut_id', 'camera-1', monitor_models, duplicate_models
    )
    self.assertEqual(
        monitor_models,
        {
            'built-in screen': 'camera-1',
            'internal display': 'camera-1',
        },
    )
    self.assertEqual(duplicate_models, set())

  def test_process_observing_camera_duplicate_monitor(self):
    """Tests that duplicate models are correctly tracked."""
    self._setup_mock_passport([
        (
            'monitor_1',
            pasit_host_pb2.PasitHost.Device.Type.MONITOR,
            'DELL P2725DE',
            'camera-1',
        ),
        (
            'monitor_2',
            pasit_host_pb2.PasitHost.Device.Type.MONITOR,
            'DELL P2725DE',
            'camera-2',
        ),
    ])
    mapper = display_camera_mapper.DisplayCameraMapper(
        self.mock_passport, self.mock_display, self.mock_painter, '/tmp'
    )
    monitor_models = {}
    duplicate_models = set()
    mapper._process_observing_camera(
        'monitor_1', 'camera-1', monitor_models, duplicate_models
    )
    mapper._process_observing_camera(
        'monitor_2', 'camera-2', monitor_models, duplicate_models
    )
    self.assertEqual(monitor_models, {})
    self.assertEqual(duplicate_models, {'dell p2725de'})


if __name__ == '__main__':
  unittest.main()
