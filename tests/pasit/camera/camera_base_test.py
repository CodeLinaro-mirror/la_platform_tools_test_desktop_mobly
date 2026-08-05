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

"""Base test for camera tests."""

from collections.abc import Iterable, MutableSequence
import logging

from lib.pasit import display_camera_mapper
from lib.pasit import display_helper
from lib.pasit import display_painter
from lib.pasit import pasit_camera
from lib.pasit import pasit_device
from lib.pasit import pasit_display
from lib.pasit import pasit_test
from lib.pasit import test_policy
from lib.utils import image
from lib.utils import retry
from mobly import asserts
from mobly import signals


class CameraBaseTest(pasit_test.PasitTestClass):
  """Base test for camera tests."""

  _EXTERNAL_DISPLAY_TAG = 'EXT_CAMERA_DISPLAY'

  camera: pasit_camera.PasitCamera
  requires_device_type = pasit_test.PasitTestClass.DEVICE_TYPE_CAMERA

  helper: display_helper.DisplayHelper
  camera_mapper: display_camera_mapper.DisplayCameraMapper
  painter: display_painter.DisplayPainter
  display: pasit_display.PasitDisplay

  def setup_class(self):
    """Handle the setup for the test."""
    super().setup_class()
    self.camera = self.create(pasit_camera)
    self.display = self.create(pasit_display)
    self.painter = self.create(display_painter)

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
    try:
      self.painter.safe_clean_color_on_display()
      self.camera.close_camera_app()
    finally:
      super().teardown_test()

  def teardown_class(self):
    """Handle the teardown for the class."""
    if hasattr(self, 'painter'):
      self.painter.cleanup()
    super().teardown_class()

  def launch_camera_app_and_verify(
      self, expected_camera_devices: Iterable[str], device_name: str
  ) -> None:
    """Launches the camera app and verifies device usage.

    Args:
      expected_camera_devices: The list of internal or external camera devices
        to check if the camera app is using any of them.
      device_name: The name of the camera type (e.g. 'internal camera' or
        'external camera') to use in logging and error messages.

    Raises:
      signals.TestError: If the camera app fails to launch.
    """
    logging.info('Launching camera app')
    if not self.camera.launch_camera_app():
      raise signals.TestError('Failed to launch camera app.')
    self.capture_screenshots('camera_app_launched')
    self.verify_camera_app_is_using_any_device(
        expected_camera_devices, device_name
    )

  def verify_camera_app_is_open_after_suspend(
      self, expected_camera_devices: Iterable[str], device_name: str
  ) -> None:
    """Verifies that the camera app is open and using the expected camera device.

    Args:
      expected_camera_devices: The list of internal or external camera devices
        to check.
      device_name: The name of the camera type (e.g. 'internal camera' or
        'external camera') to use in logging and error messages.

    Raises:
      signals.TestError: If the camera app is not open after the DUT is woken up
        from suspend.
    """
    asserts.assert_true(
        self.dut.ui_tools.wait_app_open(pasit_device.UIApplication.CAMERA),
        'Camera app is not open after DUT is woken up from suspend.',
    )
    self.capture_screenshots('after_dut_woken_up_from_suspend')
    self.verify_camera_app_is_using_any_device(
        expected_camera_devices, device_name
    )

  def switch_camera_and_verify(
      self, expected_camera_devices: Iterable[str], device_name: str
  ) -> None:
    """Switches camera and verifies device usage.

    Args:
      expected_camera_devices: The list of internal or external camera devices
        to check if the camera app is using any of them.
      device_name: The name of the camera type (e.g. 'internal camera' or
        'external camera') to use in logging and error messages.

    Raises:
      signals.TestError: If the camera app fails to switch camera or is not
      using the expected camera device.
    """
    logging.info('Switching camera')
    retry.retry(
        self.camera.switch_camera,
        until=lambda _: self._wait_for_camera_app_to_use_any_device(
            expected_camera_devices
        ),
        # Retry twice to avoid flakiness.
        policy=retry.RetryPolicy(max_tries=2, delay_seconds=1),
    )
    self.capture_screenshots(f'after_switch_to_{device_name}')
    self.verify_camera_app_is_using_any_device(
        expected_camera_devices, device_name
    )

  def switch_mode(self, mode: pasit_camera.PasitCamera.Mode) -> None:
    """Switches to the photo or video mode.

    Args:
      mode: The mode to switch to.

    Raises:
      signals.TestError: If the camera app fails to switch to the specified
      mode.
    """
    logging.info('Switching to %s mode', mode.name)
    if not self.camera.switch_mode(mode):
      raise signals.TestError(f'Failed to switch to {mode.name} mode')
    self.capture_screenshots(f'{mode.value}_mode')

  def plug_in_external_camera(self) -> None:
    """Plugs in external camera."""
    logging.info('Plugging in external camera')
    self.passport_host.activate_device_by_type(self.DEVICE_TYPE_CAMERA)

  def unplug_external_camera(self) -> None:
    """Unplugs external camera."""
    logging.info('Unplugging external camera')
    self.passport_host.deactivate_device_by_type(self.DEVICE_TYPE_CAMERA)

  def _get_external_camera_devices(
      self, internal_camera_devices: Iterable[str]
  ) -> MutableSequence[str]:
    """Finds the external camera devices."""
    return [
        device
        for device in self.camera.get_connected_cameras()
        if device not in internal_camera_devices
    ]

  def _is_camera_app_using_any_device(self, devices: Iterable[str]) -> bool:
    """Checks if the camera app is using any of the given devices."""
    return any(
        self.camera.is_camera_app_using_camera(device) for device in devices
    )

  def get_cameras_in_use(self) -> list[str]:
    """Returns the list of devices that the camera app is using."""
    return [
        device
        for device in self.camera.get_connected_cameras()
        if self.camera.is_camera_app_using_camera(device)
    ]

  def wait_for_external_camera_devices(
      self, devices: Iterable[str]
  ) -> MutableSequence[str]:
    """Waits for the external camera devices to be detected."""
    try:
      result = self._wait_for_stable_external_camera_devices(devices)
    except retry.StabilizationTimeoutError as e:
      logging.exception(
          'Timed out waiting for external camera devices to stabilize.'
      )
      raise signals.TestError(
          'External camera devices are not detected.'
      ) from e
    logging.info(
        'Internal camera devices: %s, External camera devices: %s',
        devices,
        result,
    )
    return result

  def _wait_for_stable_external_camera_devices(
      self, devices: Iterable[str]
  ) -> MutableSequence[str]:
    """Waits for the stable external camera devices to be detected.

    Args:
      devices: The list of internal camera devices.

    Returns:
      A list of external camera devices.

    Raises:
      retry.StabilizationTimeoutError: If the external camera devices are not
      detected.
    """
    return retry.wait_for_stable_value(
        lambda: self._get_external_camera_devices(devices),
        timeout_seconds=test_policy.CameraTestPolicy.STABLE_TIMEOUT_SECONDS,
        delay_seconds=test_policy.CameraTestPolicy.STABLE_POLLING_INTERVAL_SECONDS,
        required_stable_duration_seconds=test_policy.CameraTestPolicy.STABLE_REQUIRED_DURATION_SECONDS,
        criteria=lambda result: result,
        value_name='external camera devices',
    )

  def connect_external_camera(
      self,
      internal_camera_devices: Iterable[str] | None = None,
  ) -> tuple[MutableSequence[str], MutableSequence[str]]:
    """Connects the external camera.

    Args:
      internal_camera_devices: The list of internal camera devices. If None, the
        internal camera devices will be detected.

    Returns:
      A tuple of the internal camera devices and the external camera devices.
    """
    if internal_camera_devices is None:
      internal_camera_devices = self.camera.get_connected_cameras()
    self.plug_in_external_camera()
    external_camera_devices = self.wait_for_external_camera_devices(
        internal_camera_devices
    )
    self.capture_screenshots('after_plug_in_external_camera')
    return internal_camera_devices, external_camera_devices

  def _wait_for_camera_app_to_use_any_device(
      self, devices: Iterable[str]
  ) -> bool:
    """Waits for the camera app to use any of the given devices.

    This method retries the verification until the camera app is using any of
    the
    given devices or the retry policy is exhausted.

    Args:
      devices: The list of internal or external camera devices to check.

    Returns:
      True if the camera app is using any of the given devices, False otherwise.
    """
    return retry.retry(
        lambda: self._is_camera_app_using_any_device(devices),
        until=lambda result: result,
        policy=test_policy.CameraTestPolicy.CAMERA_APP_IS_USING_DEVICE_RETRY_POLICY,
    )

  def verify_camera_app_is_using_any_device(
      self, devices: Iterable[str], device_name: str
  ) -> None:
    """Verifies that the camera app is using any of the given devices.

    This method retries the verification until the camera app is using any of
    the given devices or the retry policy is exhausted. If the verification
    fails, it logs the error and raises a TestError with the device name.

    Args:
      devices: The list of internal or external camera devices to check.
      device_name: The name of the camera type (e.g. 'internal camera' or
        'external camera') to use in logging and error messages.

    Raises:
      signals.TestError: If the camera app is not using any of the given
      devices.
    """
    if not self._wait_for_camera_app_to_use_any_device(devices):
      logging.error(
          'Camera app is not using any of %s. Devices camera app is using: %s',
          device_name,
          self.get_cameras_in_use(),
      )
      asserts.fail(f'Camera app is not using any of {device_name}')
    else:
      logging.info('Camera app is using %s', device_name)

  def show_color_for_external_camera_preview(
      self, color: image.NamedColor
  ) -> tuple[str, pasit_display.PasitDisplay.DisplayId]:
    """Show the color on the external display for external camera preview.

    Plug in external display and show the color on the external display for the
    external camera to capture and show on the camera app preview on the
    internal display.

    Args:
      color: The color to show on the external display.

    Returns:
      A tuple of (camera_id pointed at internal display, external_display_id).
    """
    internal_display_id = self.helper.get_internal_display_id()
    # Display-testing camera, pointed at internal display.
    internal_display_testing_camera_id = (
        self.camera_mapper.get_display_testing_camera_id(internal_display_id)
    )
    # Connect external display and show color on it.
    external_display_id = self.connect_external_display()
    # Display-testing camera, pointed at external display.
    external_display_testing_camera_id = (
        self.camera_mapper.get_display_testing_camera_id(external_display_id)
    )
    # Make sure that that internal display is still functioning.
    self._ensure_display_can_show_color(
        internal_display_id, internal_display_testing_camera_id
    )
    # Show color on external display to validate external camera captures it.
    self.painter.show_color_on_display(color.value, external_display_id)
    # Check that the external display is showing the color.
    self._ensure_camera_captures_color(
        external_display_id, external_display_testing_camera_id, color
    )
    return internal_display_testing_camera_id, external_display_id

  def connect_external_display(self) -> pasit_display.PasitDisplay.DisplayId:
    """Connects the external display.

    Returns:
      The external display id.
    """
    # External (tested) camera is pointed at external display.
    logging.info('Plugging in external display')
    # if there is only one external display, it will be activated by default.
    if (
        self.passport_host.get_device_count_by_type(self.DEVICE_TYPE_MONITOR)
        == 1
    ):
      self.passport_host.activate_device_by_type(self.DEVICE_TYPE_MONITOR)
    else:
      # skip test if external display path is not tagged in the topology.
      asserts.skip_if(
          not self.passport_host.is_device_type_present(
              self.DEVICE_TYPE_MONITOR, self._EXTERNAL_DISPLAY_TAG
          ),
          f'{self._EXTERNAL_DISPLAY_TAG} external display not found in'
          ' topology.',
      )
      self.passport_host.activate_device_by_type(
          self.DEVICE_TYPE_MONITOR, self._EXTERNAL_DISPLAY_TAG
      )
    external_display_ids = self.helper.get_external_display_ids(1)
    return external_display_ids[0]

  def _ensure_display_can_show_color(
      self,
      display_id: pasit_display.PasitDisplay.DisplayId,
      camera_id: str,
  ) -> None:
    """Verifies that the display can show the color."""
    color = image.NamedColor.BLUE
    self.painter.show_color_on_display(color.value, display_id)
    self._ensure_camera_captures_color(display_id, camera_id, color)
    self.painter.clean_color_on_display()

  def _ensure_camera_captures_color(
      self,
      display_id: pasit_display.PasitDisplay.DisplayId,
      camera_id: str,
      color: image.NamedColor,
  ) -> None:
    """Checks if the display shows the color.

    Args:
      display_id: The display id to check.
      camera_id: The camera id to use to check the display.
      color: The color to check.

    Raises:
      signals.TestError: If the display does not show the color.
    """
    color_matched = retry.retry(
        lambda: self.camera_mapper.try_match_color(
            camera_id,
            color,
            f'display_{display_id}_color_{color.name}',
        ),
        until=lambda status: status,
        policy=test_policy.DisplayTestPolicy.MATCH_COLOR_RETRY_POLICY,
    )
    if not color_matched:
      raise signals.TestError(
          f'Display {display_id} did not show expected color {color.name}'
      )
