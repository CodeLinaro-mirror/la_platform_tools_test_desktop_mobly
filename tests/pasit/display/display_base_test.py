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

"""Base test for PASIT display tests."""

import logging

from lib.pasit import display_camera_mapper
from lib.pasit import display_helper
from lib.pasit import display_painter
from lib.pasit import pasit_display
from lib.pasit import pasit_test
from lib.pasit import peripheral_connector
from lib.pasit import test_policy
from lib.utils import image
from lib.utils import retry
from mobly import asserts


class DisplayBaseTest(pasit_test.PasitTestClass):
  """Base test for PASIT display tests."""

  display: pasit_display.PasitDisplay
  painter: display_painter.DisplayPainter
  helper: display_helper.DisplayHelper
  camera_mapper: display_camera_mapper.DisplayCameraMapper
  peripheral_connector: peripheral_connector.PeripheralConnector
  requires_device_type = pasit_test.PasitTestClass.DEVICE_TYPE_MONITOR
  reboot_policy = test_policy.DisplayTestPolicy.REBOOT_POLICY
  camera_recording_policy = (
      test_policy.DisplayTestPolicy.CAMERA_RECORDING_POLICY
  )

  def setup_class(self):
    """Handle the setup for the test.

    Create PasitDisplay for the interacting with displays.
    """
    super().setup_class()
    self.display = self.create(pasit_display)
    self.painter = self.create(display_painter)
    self.peripheral_connector = peripheral_connector.PeripheralConnector(
        self.passport_host
    )

  def setup_test(self):
    """Handle the setup for the test."""
    super().setup_test()
    self.helper = display_helper.DisplayHelper(self.display)
    self.camera_mapper = display_camera_mapper.DisplayCameraMapper(
        self.passport_host,
        self.display,
        self.painter,
        self.current_test_info.output_path,
    )

  def teardown_test(self):
    """Handle the teardown for the test."""
    teardown_display_count_matches_expected = True
    error_message = None
    try:
      self.display.save_debug_info(self.current_test_info.output_path)
      self.painter.safe_clean_color_on_display()

      if hasattr(self, 'helper'):
        self.passport_host.reset()
        is_display_setup_correct, error_message = (
            self.helper.is_display_setup_correct(expected_display_count=1)
        )
        if not is_display_setup_correct:
          teardown_display_count_matches_expected = False
          # ensure that reboot policy is triggered if the display count is not
          # as expected.
          self.mark_test_failed()
    finally:
      super().teardown_test()
      # Assert for the failure after super().teardown_test() which will trigger
      # the reboot policy.
      asserts.assert_true(
          teardown_display_count_matches_expected,
          error_message,
      )

  def teardown_class(self):
    """Handle the teardown for the class."""
    if hasattr(self, 'painter'):
      self.painter.cleanup()
    super().teardown_class()

  def _get_display_path_tag(
      self,
      connection_type: peripheral_connector.ConnectionType,
      min_display_count: int = 1,
  ) -> peripheral_connector.ConnectionTag | None:
    """Get the connection tag to use for the display path.

    This will determine the tag to use when enabling/disabling the display. And
    will skip the test if the display path cannot be determined.

    Args:
      connection_type: The type of connection to use for the display.
      min_display_count: The minimum number of displays required for the test.

    Returns:
      The connection tag to use for the display.
    """
    try:
      return self.peripheral_connector.get_peripheral_path_tag(
          self.DEVICE_TYPE_MONITOR, connection_type, min_display_count
      )
    except (
        peripheral_connector.PeripheralNotFoundError,
        peripheral_connector.PeripheralPathNotFoundError,
    ) as e:
      asserts.skip(f'No display path found: {e}')
    except peripheral_connector.PeripheralCountMismatchError as e:
      asserts.skip(
          f'Display count {e.peripheral_count} is less than minimum required'
          f' count of {e.min_peripheral_count} displays for this test.'
      )

  def plug_in_external_displays(
      self,
      external_display_count: int,
      connection_type: peripheral_connector.ConnectionType = peripheral_connector.ConnectionType.ANY,
  ):
    """Emulate multiple external display plug in using passport.

    Skips the test if the number of monitors in the topology is less than the
    given display count.

    Args:
      external_display_count: The number of external displays to plug in.
      connection_type: The type of connection to use for the displays.
    """
    display_path_tag = self._get_display_path_tag(
        connection_type, external_display_count
    )
    monitor_ids = self.peripheral_connector.get_peripheral_ids(
        self.DEVICE_TYPE_MONITOR, display_path_tag
    )

    for monitor_id in monitor_ids[:external_display_count]:
      logging.info('Plugging in external display %s', monitor_id)
      self.passport_host.activate_device_by_id(monitor_id, display_path_tag)

  def plug_in_external_display(
      self,
      connection_type: peripheral_connector.ConnectionType = peripheral_connector.ConnectionType.ANY,
  ):
    """Emulate external display plug in using passport."""
    display_path_tag = self._get_display_path_tag(connection_type)

    logging.info('Plugging in external display')
    self.passport_host.activate_device_by_type(
        self.DEVICE_TYPE_MONITOR, display_path_tag
    )

  def unplug_external_display(
      self,
      connection_type: peripheral_connector.ConnectionType = peripheral_connector.ConnectionType.ANY,
  ):
    """Emulate external display unplug using passport."""
    display_path_tag = self._get_display_path_tag(connection_type)

    logging.info('Unplugging external display')
    self.passport_host.deactivate_device_by_type(
        self.DEVICE_TYPE_MONITOR, display_path_tag
    )

  def unplug_external_displays(
      self,
      external_display_count: int,
      connection_type: peripheral_connector.ConnectionType = peripheral_connector.ConnectionType.ANY,
  ) -> None:
    """Emulate multiple external display un-plug using passport.

    Args:
      external_display_count: The number of external displays to un-plug.
      connection_type: The type of connection to use for the displays.
    """
    display_path_tag = self._get_display_path_tag(
        connection_type, external_display_count
    )
    monitor_ids = self.peripheral_connector.get_peripheral_ids(
        self.DEVICE_TYPE_MONITOR, display_path_tag
    )

    for monitor_id in monitor_ids[:external_display_count]:
      logging.info('Unplugging external display %s', monitor_id)
      self.passport_host.deactivate_device_by_id(monitor_id, display_path_tag)

  def verify_display_count(
      self,
      expected_count: int,
      event_to_log: str,
      expected_off: list[pasit_display.PasitDisplay.DisplayId] | None = None,
  ):
    """Verifies that the display count and states are as expected.

    Args:
      expected_count: The expected number of displays.
      event_to_log: The event to log for the verification.
      expected_off: A list of display IDs expected to be OFF. All other detected
        displays are expected to be ON.
    """
    is_display_setup_correct, error_message = (
        self.helper.is_display_setup_correct(expected_count, expected_off)
    )
    asserts.assert_true(
        is_display_setup_correct,
        f'The display setup is not correct {event_to_log}: {error_message}',
    )
    logging.info(
        'The display count is %s and %s displays are OFF as expected.',
        expected_count,
        expected_off,
    )

  def verify_captured_color(
      self,
      camera_id: str,
      expected_color: image.NamedColor,
      camera_capture_name: str,
      failure_message: str,
  ):
    """Verifies that the camera captured the expected color.

    Fails the test if the verification fails.

    Args:
      camera_id: The camera ID to use for the verification.
      expected_color: The expected color to verify.
      camera_capture_name: Prefix for the image name to use for the capture. The
        capture will be saved as
        {log_path}/{timestamp}_{camera_capture_name}_from_camera{camera_id}.
      failure_message: The message to use for the assertion if the verification
        fails.
    """

    match_status = self.is_color_captured(
        camera_id, expected_color, camera_capture_name
    )
    if not match_status:
      logging.error(
          'Camera %s did not detect expected color %s',
          camera_id,
          expected_color.name,
      )
      asserts.fail(failure_message)
    logging.info(
        'Camera %s detected color %s as expected',
        camera_id,
        expected_color.name,
    )

  def map_displays_to_cameras_with_retries(
      self,
      display_ids: list[pasit_display.PasitDisplay.DisplayId] | None = None,
  ) -> dict[pasit_display.PasitDisplay.DisplayId, str]:
    """Maps the displays to cameras with retry every 10 seconds.

    Args:
      display_ids: Optional list of display IDs to be mapped. If None, defaults
        to all detected displays.

    Returns:
      A dictionary mapping PasitDisplay.DisplayId to camera.
    """
    # TODO: b/431215234 - Remove the retry once the bug is fixed.
    return retry.retry(
        lambda: self.camera_mapper.map_displays_to_cameras(display_ids),
        policy=test_policy.DisplayTestPolicy.MAP_DISPLAYS_TO_CAMERAS_RETRY_POLICY,
        exceptions=(display_camera_mapper.MapDisplaysToCamerasError,),
    )

  def verify_display_colors(
      self,
      display_id_to_camera_id: dict[pasit_display.PasitDisplay.DisplayId, str],
      display_ids: list[pasit_display.PasitDisplay.DisplayId],
      context: str,
  ) -> None:
    """Verifies that displays show the correct colors.

    Displays a sequence of colors on the provided displays and uses the
    corresponding cameras to verify the output.

    Args:
      display_id_to_camera_id: Mapping of display IDs to their camera IDs.
      display_ids: List of display IDs to be tested.
      context: Context string for assertion logging.
    """

    logging.info('Verifying background colors on displays %s', context)

    colors = [
        image.NamedColor.RED,
        image.NamedColor.GREEN,
        image.NamedColor.BLUE,
    ]

    display_id_to_color = dict(zip(display_ids, colors))
    for display_id, color in display_id_to_color.items():
      logging.info('Showing color %s on display %r', color.name, display_id)
      self.painter.show_color_on_display(color.value, display_id)
      self.capture_screenshots(f'display_{display_id}_shows_{color.name}')

    # Capture images from all cameras for better debugging
    # (verify_captured_color captures images from the specified camera and may
    # fail an assertion before capturing images from other cameras)
    self.try_capture_images_from_all_cameras('color_verification')

    failed_displays = []
    for display_id, color in display_id_to_color.items():
      color_matched = self.is_color_captured(
          display_id_to_camera_id[display_id],
          color,
          f'{color.name}_on_display_{display_id}',
      )
      if not color_matched:
        failed_displays.append(display_id)
        logging.error(
            'Failed to detect %s on the display %r',
            color.name,
            display_id,
        )

    if not failed_displays:
      logging.info('All displays showed the expected colors %s', context)
      return

    internal_display_id = self.helper.get_internal_display_id()
    external_display_ids = [
        d
        for d in display_ids
        if not d.is_same_physical_display(internal_display_id)
    ]
    has_internal_failed = any(
        d.is_same_physical_display(internal_display_id) for d in failed_displays
    )
    failed_external_displays = [
        d
        for d in failed_displays
        if not d.is_same_physical_display(internal_display_id)
    ]
    all_external_failed = len(failed_external_displays) == len(
        external_display_ids
    )
    if len(failed_displays) == len(display_ids):
      asserts.fail(
          'None of the displays (internal or external) showed the expected'
          ' color {context}'
      )
    elif has_internal_failed and len(failed_external_displays) == 0:
      asserts.fail(f'Internal display did not show expected color {context}')
    elif not has_internal_failed and all_external_failed:
      asserts.fail(
          f'None of the external displays showed expected color {context}'
      )
    else:
      asserts.fail(f'Some displays did not show expected color {context}')

  def verify_mirror_mode(self, mirror_mode_enabled: bool, context: str) -> None:
    """Verifies mirror mode and logs status.

    Args:
      mirror_mode_enabled: Expected state of mirror mode.
      context: The scenario or state (e.g., 'before reboot', 'after suspend').
    """
    mode_name = 'Mirror Mode' if mirror_mode_enabled else 'Extended Mode'
    asserts.assert_equal(
        mirror_mode_enabled,
        self.display.get_mirror_mode(),
        msg=f'{mode_name} mode is not detected {context}',
    )
    logging.info('%s detected %s as expected', mode_name, context)

  def is_color_captured(
      self,
      camera_id: str,
      expected_color: image.NamedColor,
      camera_capture_name: str,
  ) -> bool:
    """Checks if a camera captured the expected color.

    Args:
      camera_id: ID of the camera validating the display.
      expected_color: The color to match.
      camera_capture_name: Prefix for the captured image filename.

    Returns:
      True if the color was successfully matched, False otherwise.
    """
    return retry.retry(
        lambda: self.camera_mapper.try_match_color(
            camera_id,
            expected_color,
            camera_capture_name,
        ),
        until=lambda status: status,
        policy=test_policy.DisplayTestPolicy.MATCH_COLOR_RETRY_POLICY,
    )
