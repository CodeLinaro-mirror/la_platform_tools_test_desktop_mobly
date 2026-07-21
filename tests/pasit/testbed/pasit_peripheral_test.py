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

"""A smoke test that validates PASIT periphal functionality.

These are intended to be the most basic tests that we can run to validate that
the testbed setup is and that all the connections are working.

It is still prone to failure due to things outside of the testbed, however,
these are meant to be the first tests to run when setting up a new testbed or
when a testbed is suspected to be in a bad state to help with debugging.
"""

import logging
import time

from chromiumos.test.lab.api import pasit_host_pb2
from google.protobuf import json_format
from lib.pasit import display_camera_mapper
from lib.pasit import display_helper
from lib.pasit import display_painter
from lib.pasit import network_helper
from lib.pasit import pasit_camera
from lib.pasit import pasit_display
from lib.pasit import pasit_fwupd
from lib.pasit import pasit_hid
from lib.pasit import pasit_network
from lib.pasit import pasit_storage
from lib.pasit import pasit_tags
from lib.pasit import pasit_test
from lib.pasit import pasit_test_config
from lib.pasit import peripheral_connector
from lib.pasit import test_policy
from lib.pasit.passport import utils
from lib.utils import image
from lib.utils import retry
from lib.utils import skip_helpers
from mobly import asserts
from mobly import signals
from mobly import test_runner


@skip_helpers.two_displays()
class PasitPeripheralTest(pasit_test.PasitTestClass):

  display: pasit_display.PasitDisplay
  # this test is use for frequently checking the testbed health so we don't
  # want to incur the time cost of collecting bugreports on failures.
  bugreport_policy: pasit_test_config.BugReportPolicy = (
      pasit_test_config.BugReportPolicy.NONE
  )
  screen_recording_policy = pasit_test_config.RecordingPolicy.DISABLED
  reboot_policy = pasit_test_config.RebootPolicy.ON_FAIL

  def teardown_test(self):
    """Handle the teardown for the test."""
    if hasattr(self, 'display'):
      self.display.save_debug_info(self.current_test_info.output_path)

    teardown_display_count_matches_expected = True
    error_message = None
    if hasattr(self, 'display'):
      self.passport_host.reset()
      helper = display_helper.DisplayHelper(self.display)
      is_display_setup_correct, error_message = helper.is_display_setup_correct(
          expected_display_count=1
      )
      if not is_display_setup_correct:
        teardown_display_count_matches_expected = False
        # ensure that reboot policy is triggered if the display count is not
        # as expected.
        self.mark_test_failed()

    super().teardown_test()

    if hasattr(self, 'network'):
      self.network.cleanup()
      delattr(self, 'network')

    if hasattr(self, 'hid'):
      self.hid.cleanup()
      delattr(self, 'hid')

    # Assert for the failure after super().teardown_test() which will trigger
    # the reboot policy.
    asserts.assert_true(
        teardown_display_count_matches_expected,
        error_message,
    )

  def _get_test_name(
      self, device_type: str, device_id: str, tag: str | None = None
  ) -> str:
    """Get the test name for the given device type and id."""
    path = '_' + tag.lower() if tag else ''
    return f'test_{device_type}{path}_device_{device_id}'

  def _storage_test_logic(self, device_id: str):
    """Tests that we can activate and detect a specific storage device."""
    storage = self.create(pasit_storage)
    logging.info('Testing storage device: %s', device_id)
    self.passport_host.activate_device_by_id(device_id)
    blkdevs = retry.retry(
        storage.get_external_storage_blkdevs,
        until=lambda blkdevs: blkdevs,
        policy=test_policy.StorageTestPolicy.EXTERNAL_STORAGE_DETECTED_RETRY_POLICY,
    )
    logging.info('Found storage devices: %s', blkdevs)
    asserts.assert_true(
        blkdevs,
        'No external storage device found.',
    )
    asserts.assert_equal(
        len(blkdevs),
        1,
        f'Expected exactly one external storage device, got {len(blkdevs)}.',
    )
    mount_point = _try_get_external_mount_point(storage)
    if not mount_point:
      logging.info('External storage not mounted, formatting and trying again.')
      asserts.assert_true(
          storage.format_external_storage(),
          'Formatting external storage failed: no USB storage device found.',
      )
      mount_point = _try_get_external_mount_point(storage)

    asserts.assert_true(mount_point, 'External storage not mounted.')
    logging.info('External storage mounted at: %s', mount_point)

  def _camera_test_logic(self, device_id: str):
    """Tests that we can activate and detect a specific camera device."""
    camera = self.create(pasit_camera)
    camera_devices = camera.get_connected_cameras()

    logging.info('Testing camera device: %s', device_id)
    self.passport_host.activate_device_by_id(device_id)
    newly_plugged_cameras = retry.retry(
        lambda: self._get_newly_plugged_cameras(camera, camera_devices),
        until=lambda result: result,
        policy=test_policy.CameraTestPolicy.DETECT_EXTERNAL_CAMERA_DEVICES_RETRY_POLICY,
    )
    asserts.assert_true(
        newly_plugged_cameras,
        'No camera devices were detected as being plugged in after activation.',
    )

  def _display_count_test_logic(self, device_id: str, tag: str | None):
    """Tests that we can activate and detect a specific display device and verify count."""
    self._test_display(device_id, False, tag)

  @pasit_tags.unstable(bug='b/525005737', test_regex=r'_daisy_chain_')
  def _display_mapping_test_logic(self, device_id: str, tag: str | None):
    """Tests that we can activate and detect a specific display device and verify mapping."""
    self._test_display(device_id, True, tag)

  def _test_display(
      self, device_id: str, test_display_mapping: bool, tag: str | None
  ) -> None:
    asserts.skip_if(
        not self.passport_host.is_device_type_present(
            pasit_test.PasitTestClass.DEVICE_TYPE_MONITOR,
            tag,
        ),
        'Display device is not present in the topology.',
    )
    self.display = self.create(pasit_display)
    helper = display_helper.DisplayHelper(self.display)
    logging.info(
        'Testing display device: %s with %s path',
        device_id,
        tag if tag else 'default',
    )
    self.passport_host.activate_device_by_id(device_id, tag)
    delay = 0
    expected_display_count = 2  # 1 internal + 1 external
    if tag == peripheral_connector.ConnectionTag.DAISY_CHAIN:
      # 1 internal + 2 external for daisy chain there is no way to connect just
      # 1 external display in daisy chain mode.
      expected_display_count = 3
      delay = 20
    is_display_setup_correct, error_message = helper.is_display_setup_correct(
        expected_display_count
    )
    self.capture_screenshots(f'after_display_activation_{device_id}')
    asserts.assert_true(
        is_display_setup_correct,
        f'Display count is not {expected_display_count}, expected 1 internal +'
        f' {expected_display_count - 1} external displays.',
        extras=error_message,
    )
    logging.info('Display count is %d', expected_display_count)
    time.sleep(delay)
    if test_display_mapping:
      self._check_display_mapping(expected_display_count)

  def _hid_test_logic(self, device_id: str):
    """Tests that we can activate and detect a specific HID emulator."""
    hid_client = self.passport_host.hid_client
    if hid_client is None:
      raise signals.TestError('Passport does not have a HID client.')
    self.hid = self.create(pasit_hid)

    logging.info('Testing HID device: %s', device_id)
    self.passport_host.activate_device_by_id(device_id)
    passport_hid_devices = retry.retry(
        hid_client.get_hid_devices,
        until=lambda emulator: emulator,
        policy=test_policy.HIDTestPolicy.DETECT_HID_EMULATOR_RETRY_POLICY,
    )
    logging.info('Passport HID devices: %s', passport_hid_devices)
    asserts.assert_true(
        passport_hid_devices,
        'Expected passport to have an HID device after activation.',
    )
    hid_emulator_devices = retry.retry(
        self.hid.get_hid_emulator_devices,
        until=lambda hid_devices: len(hid_devices)
        == test_policy.HIDTestPolicy.NUM_HID_DEVICES_EXPECTED,
        policy=test_policy.HIDTestPolicy.DETECT_EXTERNAL_HID_DEVICES_RETRY_POLICY,
    )
    logging.info('DUT HID emulator devices: %s', hid_emulator_devices)
    asserts.assert_equal(
        len(hid_emulator_devices),
        test_policy.HIDTestPolicy.NUM_HID_DEVICES_EXPECTED,
        'Expected DUT to have'
        f' {test_policy.HIDTestPolicy.NUM_HID_DEVICES_EXPECTED} HID emulator'
        ' devices after activation of HID emulator.',
    )

  def _network_test_logic(self, device_id: str) -> None:
    """Tests that we can activate and detect a specific Ethernet device."""
    self.network = self.create(pasit_network)
    helper = network_helper.NetworkHelper(self.network)
    network_devices_before_activation = self.network.get_network_infos()
    logging.info('Testing Ethernet device: %s', device_id)
    self.passport_host.activate_device_by_id(device_id)

    new_network_infos = helper.wait_for_new_network_detected(
        network_devices_before_activation
    )
    asserts.assert_equal(
        len(new_network_infos),
        1,
        'Expected exactly one Ethernet device after activation, got'
        f' {new_network_infos}.',
    )
    iface_name = next(iter(new_network_infos))
    logging.info(
        'Found new network: %s checking if cable is connected', iface_name
    )
    is_cable_connected = helper.wait_for_network_cable_connected(iface_name)
    asserts.assert_true(
        is_cable_connected,
        f'Cable is not detected as connected for network {iface_name}.',
    )
    logging.info(
        'Cable is connected for network %s, check if connected to internet',
        iface_name,
    )
    has_internet = helper.wait_for_network_connected_to_internet(iface_name)
    asserts.assert_true(
        has_internet,
        f'Network {iface_name} is not connected to internet.',
    )
    logging.info(
        'Network %s is connected to internet, passed',
        iface_name,
    )

  def _get_newly_plugged_cameras(
      self, camera: pasit_camera.PasitCamera, existing_camera_devices: list[str]
  ) -> list[str]:
    """Returns the newly plugged in cameras."""
    camera_devices = camera.get_connected_cameras()
    return [
        device
        for device in camera_devices
        if device not in existing_camera_devices
    ]

  def _verify_captured_color(
      self,
      camera_mapper: display_camera_mapper.DisplayCameraMapper,
      camera_id: str,
      expected_color: image.NamedColor,
      camera_capture_name: str,
      failure_message: str,
  ) -> None:
    """Verifies that the camera captured the expected color."""
    match_status = retry.retry(
        lambda: camera_mapper.try_match_color(
            camera_id,
            expected_color,
            f'{camera_capture_name}',
        ),
        until=lambda status: status,
        policy=test_policy.DisplayTestPolicy.MATCH_COLOR_RETRY_POLICY,
    )
    asserts.assert_true(
        match_status,
        failure_message,
    )
    logging.info(
        'Camera %s detected color %s as expected',
        camera_id,
        expected_color.name,
    )

  def _verify_external_display_colors(
      self,
      camera_mapper: display_camera_mapper.DisplayCameraMapper,
      painter: display_painter.DisplayPainter,
      display_id_to_camera_id: dict[pasit_display.PasitDisplay.DisplayId, str],
      external_display_ids: list[pasit_display.PasitDisplay.DisplayId],
  ) -> None:
    """Verifies that external displays show the correct colors."""
    logging.info('Verifying background color on external display')
    colors = [
        image.NamedColor.RED,
        image.NamedColor.GREEN,
        image.NamedColor.BLUE,
    ]

    display_id_to_color = dict(zip(external_display_ids, colors))
    for display_id, color in display_id_to_color.items():
      painter.show_color_on_display(color.value, display_id)
      self.capture_screenshots(
          f'external_display_{display_id}_shows_{color.name}_verification'
      )

    for display_id, color in display_id_to_color.items():
      camera_id = display_id_to_camera_id.get(display_id)
      if not camera_id:
        raise signals.TestError(
            f'No camera mapped to external display {display_id!r}'
        )
      self._verify_captured_color(
          camera_mapper,
          camera_id,
          color,
          f'{color.name}_on_external_{display_id}',
          f'The color {color.name} is not detected by display {display_id!r}.',
      )
    painter.safe_clean_color_on_display()

  def _check_display_mapping(self, expected_display_count: int) -> None:
    """Checks that the display mapping is correct and verifies rendering."""
    painter = self.create(display_painter)
    camera_mapper = display_camera_mapper.DisplayCameraMapper(
        self.passport_host,
        self.display,
        painter,
        self.current_test_info.output_path,
    )
    logging.info('Trying to map displays to cameras...')
    mapping = retry.retry(
        camera_mapper.map_displays_to_cameras,
        policy=test_policy.DisplayTestPolicy.MAP_DISPLAYS_TO_CAMERAS_RETRY_POLICY,
        exceptions=(display_camera_mapper.MapDisplaysToCamerasError,),
    )
    logging.info('Mapped displays to cameras: %s', mapping)
    asserts.assert_equal(
        len(mapping),
        expected_display_count,
        'Unexpected number of displays to camera mappings.',
    )

    helper = display_helper.DisplayHelper(self.display)
    expected_external_display_count = expected_display_count - 1
    external_display_ids = helper.get_external_display_ids(
        expected_external_display_count
    )
    self._verify_external_display_colors(
        camera_mapper, painter, mapping, external_display_ids
    )

  def _get_topology(self) -> pasit_host_pb2.PasitHost:
    """Reads and parses the topology from the test config."""
    # pre-run is run before setup_class, so we need to read from the config
    # instead of from the passport host.
    host_cfg = self.controller_configs.get('PassportHost')
    if not host_cfg:
      # Return an empty topology if there is no passport host to allow for
      # list tests to not crash, this means empty test list will be returned
      # for this module but will not cause any issues other than UX.
      return pasit_host_pb2.PasitHost()
    topology_cfg = host_cfg[0].get('host_topology')
    if not topology_cfg:
      raise signals.TestError(
          'No topology found, this test requires a topology.'
      )
    return json_format.ParseDict(topology_cfg, pasit_host_pb2.PasitHost())

  def _get_devices_from_topology(
      self,
      topology: pasit_host_pb2.PasitHost,
      device_type: pasit_host_pb2.PasitHost.Device.Type,
  ) -> list[tuple[str]]:  # pylint: disable=g-one-element-tuple
    """Gets a list of device ids from the topology for a given device type."""
    return [
        (device.id,)
        for device in topology.devices
        if device.type == device_type
    ]

  def _generate_storage_tests(self, topology: pasit_host_pb2.PasitHost) -> None:
    """Generates tests for storage devices."""
    storage_devices = self._get_devices_from_topology(
        topology, self.DEVICE_TYPE_STORAGE
    )
    if storage_devices:
      self.generate_tests(
          test_logic=self._storage_test_logic,
          name_func=lambda id: self._get_test_name('storage', id),
          arg_sets=storage_devices,
      )

  def _generate_camera_tests(self, topology: pasit_host_pb2.PasitHost) -> None:
    """Generates tests for camera devices."""
    camera_devices = self._get_devices_from_topology(
        topology, self.DEVICE_TYPE_CAMERA
    )
    if camera_devices:
      self.generate_tests(
          test_logic=self._camera_test_logic,
          name_func=lambda id: self._get_test_name('camera', id),
          arg_sets=camera_devices,
      )

  def _generate_display_tests(self, topology: pasit_host_pb2.PasitHost) -> None:
    """Generates tests for display devices."""
    display_count_test_devices = []
    display_mapping_devices = []
    display_devices = [
        d for d in topology.devices if d.type == self.DEVICE_TYPE_MONITOR
    ]

    # for each display device, generate the appropriate tests for it.
    # rules to generate test cases are
    # - generate display count test for all displays and paths except daisy
    #  chain where we only test the full chain.
    # - display mapping test generate for dock and dockless only, single
    #   display at a time, don't test on EDID devices
    for device in display_devices:
      # leaf node tags are used to determine what paths can be used to
      # enable a display
      tags = utils.get_child_tags(
          topology,
          device.id,
          [item for item in peripheral_connector.ConnectionTag],
      )
      if utils.is_edid(topology, device.id):
        # EDID devices do not work properly with DUTs, so skip them.
        continue
      for tag in tags:
        if (
            tag == peripheral_connector.ConnectionTag.DAISY_CHAIN
            and not utils.is_leaf_node(topology, device.id)
        ):
          # for daisy chain, we only test the full chain, so skip all the
          # intermediate displays and only test the leaf node.
          continue
        display_count_test_devices.append((device.id, tag))
        # Generate display mapping tests for all paths (dock, dockless, and
        # daisy chain).
        display_mapping_devices.append((device.id, tag))

    if display_count_test_devices:
      self.generate_tests(
          test_logic=self._display_count_test_logic,
          name_func=lambda id, tag: self._get_test_name(
              'display_count', id, tag
          ),
          arg_sets=display_count_test_devices,
      )
    if display_mapping_devices:
      self.generate_tests(
          test_logic=self._display_mapping_test_logic,
          name_func=lambda id, tag: self._get_test_name(
              'display_mapping', id, tag
          ),
          arg_sets=display_mapping_devices,
      )

  def _generate_hid_tests(self, topology: pasit_host_pb2.PasitHost) -> None:
    """Generates tests for HID devices."""
    hid_devices = self._get_devices_from_topology(
        topology, self.DEVICE_TYPE_HID
    )
    if hid_devices:
      self.generate_tests(
          test_logic=self._hid_test_logic,
          name_func=lambda id: self._get_test_name('hid', id),
          arg_sets=hid_devices,
      )

  def _generate_ethernet_tests(
      self, topology: pasit_host_pb2.PasitHost
  ) -> None:
    """Generates tests for Ethernet devices."""
    network_devices = self._get_devices_from_topology(
        topology, self.DEVICE_TYPE_NETWORK
    )
    if network_devices:
      self.generate_tests(
          test_logic=self._network_test_logic,
          name_func=lambda id: self._get_test_name('ethernet', id),
          arg_sets=network_devices,
      )

  def _generate_dock_tests(self, topology: pasit_host_pb2.PasitHost) -> None:
    """Generates tests for dock devices."""
    dock_devices = self._get_devices_from_topology(
        topology, self.DEVICE_TYPE_DOCK
    )
    if dock_devices:
      self.generate_tests(
          test_logic=self._dock_firmware_test_logic,
          name_func=lambda id: self._get_test_name('dock_fw', id),
          arg_sets=dock_devices,
      )

  def _dock_firmware_test_logic(self, device_id: str) -> None:
    """Tests that the dock firmware version matches the expected version."""
    topology = self._get_topology()
    dock_device = None
    for device in topology.devices:
      if device.id == device_id:
        dock_device = device
        break

    asserts.assert_is_not_none(
        dock_device, f'Device {device_id} not found in topology'
    )

    model = dock_device.model
    logging.info('Dock model from topology: %s', model)

    # Use golden docks definition from test policy
    golden_docks = test_policy.DockTestPolicy.GOLDEN_DOCKS

    model_lower = model.lower()
    matched_dock_key = None
    for key in golden_docks:
      if key in model_lower:
        matched_dock_key = key
        break

    if not matched_dock_key:
      asserts.skip(f'Dock model {model} is not a recognized golden dock.')

    expected_name_sub, expected_version, exact_match = golden_docks[
        matched_dock_key
    ]

    # Activate the dock
    logging.info('Activating dock: %s', device_id)
    self.passport_host.activate_device_by_id(device_id)

    fwupd = self.create(pasit_fwupd)

    def find_dock_in_fwupdmgr() -> pasit_fwupd.FwupdDevice | None:
      try:
        devices: list[pasit_fwupd.FwupdDevice] = fwupd.get_devices()
      except RuntimeError as e:
        logging.warning('Failed to get fwupd devices: %s', e)
        return None

      expected_lower = expected_name_sub.lower()
      matched_devices: list[pasit_fwupd.FwupdDevice] = []
      for dev in devices:
        name_lower = dev.name.lower()
        is_match = False
        if exact_match and name_lower == expected_lower:
          is_match = True
        elif not exact_match and expected_lower in name_lower:
          is_match = True

        if is_match:
          if expected_lower == 'g4' and not dev.serial_number:
            logging.info(
                'Ignoring G4 entry without serial number (likely TBT): %s',
                dev.device_id,
            )
            continue
          matched_devices.append(dev)

      if not matched_devices:
        return None

      # Prefer root device (parent_device_id is None or empty)
      for dev in matched_devices:
        if not dev.parent_device_id:
          return dev

      return matched_devices[0]

    logging.info('Waiting for dock to be detected by fwupdmgr...')
    dock_fw_info = retry.retry(
        find_dock_in_fwupdmgr,
        until=lambda info: info is not None,
        policy=test_policy.DockTestPolicy.DETECT_DOCK_FW_RETRY_POLICY,
    )

    asserts.assert_is_not_none(
        dock_fw_info,
        f'Dock {model} (expected name sub: {expected_name_sub}) not detected'
        ' by fwupdmgr after activation.',
    )

    actual_version = dock_fw_info.version
    logging.info(
        'Found dock: %s, Version: %s', dock_fw_info.name, actual_version
    )

    asserts.assert_equal(
        expected_version,
        actual_version,
        f'Dock {model} firmware version mismatch. Expected: {expected_version},'
        f' Actual: {actual_version}',
    )

  def pre_run(self):
    """Generate tests for each test case based on the topology."""
    topology = self._get_topology()
    self._generate_storage_tests(topology)
    self._generate_camera_tests(topology)
    self._generate_display_tests(topology)
    self._generate_hid_tests(topology)
    self._generate_ethernet_tests(topology)
    self._generate_dock_tests(topology)


def _try_get_external_mount_point(
    storage: pasit_storage.PasitStorage,
) -> str:
  """Blocks until an external removable storage mount point is found.

  Args:
    storage: The storage test interface.

  Returns:
    A path for the external removable storage. Empty string if not found.
  """
  logging.info('Waiting for external storage to mount...')
  return retry.retry(
      storage.get_external_mount_point,
      until=lambda mount_point: mount_point,
      policy=test_policy.StorageTestPolicy.EXTERNAL_STORAGE_MOUNTED_RETRY_POLICY,
  )


if __name__ == '__main__':
  test_runner.main()
