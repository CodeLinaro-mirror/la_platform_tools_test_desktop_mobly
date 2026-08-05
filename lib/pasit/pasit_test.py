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

"""Base test class for PASIT Mobly tests."""

import enum
import logging
import re
import time
import types
from typing import Any

from chromiumos.test.lab.api import pasit_host_pb2
from lib.pasit import dut_state_manager
from lib.pasit import pasit_device
from lib.pasit import pasit_test_config
from lib.pasit.passport import passport_host as passport_host_module
from mobly import asserts
from mobly import base_test
from mobly import signals


def get_device_type_name(
    device_type: pasit_host_pb2.PasitHost.Device.Type,
) -> str:
  return (
      pasit_host_pb2.PasitHost.Device.Type.Name(device_type)
      if device_type
      else ''
  )


class PasitTestClass(base_test.BaseTestClass):
  """Base test class for PASIT Mobly tests."""

  class PasitEvents(enum.StrEnum):
    """Enum for PASIT events."""

    AFTER_PLUG_IN = 'after plug in'
    AFTER_UNPLUG = 'after unplug'
    AFTER_REPLUG = 'after replug'

  DEVICE_TYPE_DUT = pasit_host_pb2.PasitHost.Device.Type.DUT
  DEVICE_TYPE_STORAGE = pasit_host_pb2.PasitHost.Device.Type.STORAGE
  DEVICE_TYPE_CAMERA = pasit_host_pb2.PasitHost.Device.Type.CAMERA
  DEVICE_TYPE_MONITOR = pasit_host_pb2.PasitHost.Device.Type.MONITOR
  DEVICE_TYPE_HID = pasit_host_pb2.PasitHost.Device.Type.HID
  DEVICE_TYPE_DOCK = pasit_host_pb2.PasitHost.Device.Type.DOCKING_STATION
  DEVICE_TYPE_NETWORK = pasit_host_pb2.PasitHost.Device.Type.NETWORK
  DEVICE_TYPE_VIDEO_TESTER = (
      pasit_host_pb2.PasitHost.Device.Type.VIDEO_TESTER
  )

  dut: pasit_device.PasitDevice
  requires_device_type: pasit_host_pb2.PasitHost.Device.Type = None
  failure_pause_seconds: int
  passport_host: passport_host_module.PassportHost
  reboot_policy: pasit_test_config.RebootPolicy = (
      pasit_test_config.RebootPolicy.NONE
  )
  bugreport_policy: pasit_test_config.BugReportPolicy = (
      pasit_test_config.BugReportPolicy.ON_FAIL
  )
  failure_policy: pasit_test_config.FailurePolicy = (
      pasit_test_config.FailurePolicy.CONTINUE
  )
  screen_recording_policy: pasit_test_config.RecordingPolicy = (
      pasit_test_config.RecordingPolicy.ENABLED
  )
  input_recording_policy: pasit_test_config.RecordingPolicy = (
      pasit_test_config.RecordingPolicy.DISABLED
  )
  camera_recording_policy: pasit_test_config.CameraRecordingPolicy = (
      pasit_test_config.CameraRecordingPolicy.ON_FAIL
  )
  camera_recording_duration_seconds: int = 10
  _test_failed: bool = False

  def _get_test_methods(self, test_names):
    """Overrides Mobly _get_test_methods to filter tests based on tags."""
    test_methods = super()._get_test_methods(test_names)

    include_tags = self.user_params.get('include_tags', [])
    exclude_tags = self.user_params.get('exclude_tags', [])

    def _parse_tags(tags: Any) -> list[str]:
      if isinstance(tags, str):
        return [t.strip() for t in tags.split(';')]
      if isinstance(tags, list):
        return tags
      return []

    include_tags = _parse_tags(include_tags)
    exclude_tags = _parse_tags(exclude_tags)
    logging.info(
        'pasit_test running with tags: include_tags: %s, exclude_tags: %s',
        include_tags,
        exclude_tags,
    )

    def _matches_tags(method_tags, filter_tags):
      return any(t.get('tag_name') in filter_tags for t in method_tags)

    class_tags = getattr(self.__class__, 'tags', [])

    filtered_methods = []
    for test_name, method in test_methods:
      tags = list(getattr(method, 'tags', []))
      matching_class_tags = []
      for ct in class_tags:
        regex = ct.get('test_regex')
        if not regex or re.search(regex, test_name):
          matching_class_tags.append({
              'tag_name': ct['tag_name'],
              'bug': ct.get('bug'),
              'test_regex': None,
          })
      all_tags = tags + matching_class_tags

      # Check for invalid test_regex on single test methods
      for t in tags:
        if t.get('test_regex') is not None:
          raise ValueError(
              'test_regex is not supported on single test method'
              f" '{test_name}'."
          )

      # Exclude takes precedence
      if exclude_tags and _matches_tags(all_tags, exclude_tags):
        logging.info('Filtering out test %s (excluded).', test_name)
        continue

      if include_tags and not _matches_tags(all_tags, include_tags):
        logging.info('Filtering out test %s (not included).', test_name)
        continue

      filtered_methods.append((test_name, method))

    self.results.requested = [name for name, _ in filtered_methods]
    self._cached_test_methods = filtered_methods
    return filtered_methods

  def generate_tests(self, test_logic, name_func, arg_sets):
    """Overrides Mobly generate_tests to copy tags from test_logic."""
    super().generate_tests(test_logic, name_func, arg_sets)
    tags = getattr(test_logic, 'tags', [])
    if not tags:
      return

    for args in arg_sets:
      test_name = name_func(*args)
      method = self._generated_test_table.get(test_name)
      if method:
        matched_tags = []
        for t in tags:
          regex = t.get('test_regex')
          if not regex or re.search(regex, test_name):
            matched_tags.append({
                'tag_name': t['tag_name'],
                'bug': t.get('bug'),
                'test_regex': None,
            })
        if matched_tags:
          setattr(method, 'tags', matched_tags)

  def _setup_class(self):
    if hasattr(self, '_cached_test_methods') and not self._cached_test_methods:
      logging.info(
          'No tests to run after filtering, skipping PASIT _setup_class.'
      )
      return
    return super()._setup_class()

  def setup_class(self):
    """Setup steps before any test is executed."""
    super().setup_class()
    self.passport_host = self._create_passport_controller()
    asserts.abort_class_if(
        self.requires_device_type
        and not self.passport_host.is_device_type_present(
            self.requires_device_type, None
        ),
        'Device type '
        f'{get_device_type_name(self.requires_device_type)}'
        ' not found in topology.',
    )
    self._setup_bugreport_policy()
    self.failure_pause_seconds = int(
        self.user_params.get('on_fail_pause_seconds', '0')
    )
    self._setup_failure_policy()
    self._setup_camera_recording_policy()
    self._apply_retry_and_repeat_to_all_tests()

    self.dut = pasit_device.create(self)
    if self.passport_host.get_device_count_by_type(self.DEVICE_TYPE_DUT) > 1:
      self.passport_host.set_active_dut_id(self.dut.id)
    self.passport_host.reset()

    self.passport_host.save_topology_diagram(self.log_path)

  def mark_test_failed(self) -> None:
    """Marks the test as failed.

    This can be used to trigger the reboot policy and other teardown without
    immediately failing the test, it is expected that the assertion will be
    raised later in the teardown flow when this method is called.
    """
    self._test_failed = True

  def _setup_bugreport_policy(self):
    """Sets up the bugreport policy based on user parameters."""
    if 'bugreport' in self.user_params:
      try:
        self.bugreport_policy = pasit_test_config.BugReportPolicy(
            self.user_params['bugreport']
        )
      except ValueError as e:
        raise signals.TestError(
            'Invalid bugreport policy in user_params: '
            f'{self.user_params["bugreport"]}'
        ) from e

  def _setup_camera_recording_policy(self):
    """Sets up the camera recording policy based on user parameters."""
    if 'camera_recording' in self.user_params:
      try:
        self.camera_recording_policy = pasit_test_config.CameraRecordingPolicy(
            self.user_params['camera_recording']
        )
      except ValueError as e:
        raise signals.TestError(
            'Invalid camera recording policy in user_params: '
            f'{self.user_params["camera_recording"]}'
        ) from e
    if 'camera_recording_duration_seconds' in self.user_params:
      self.camera_recording_duration_seconds = int(
          self.user_params['camera_recording_duration_seconds']
      )

  def _setup_failure_policy(self):
    """Sets up the failure policy based on user parameters and class attributes."""
    if 'on_fail_drop_to_interpreter' in self.user_params:
      try:
        fail_drop_to_interpreter = bool(
            self.user_params['on_fail_drop_to_interpreter']
        )
        if fail_drop_to_interpreter:
          self.failure_policy = (
              pasit_test_config.FailurePolicy.DROP_TO_INTERPRETER
          )
      except ValueError as e:
        raise signals.TestError(
            'Invalid failure policy in user_params: '
            f'{self.user_params["on_fail_drop_to_interpreter"]}'
        ) from e

  def setup_test(self):
    """Setup steps before each test is executed."""
    super().setup_test()
    self._test_failed = False
    asserts.abort_class_if(
        not self.dut.is_device_online(),
        'DUT is offline at start of test, aborting remaining tests.',
    )
    if self.input_recording_policy.should_record():
      self.dut.start_input_recording()
    self.dut.start_dmesg_recording()
    if self.screen_recording_policy.should_record():
      self.dut.start_screen_recording()
    # login() will print an error if the launcher does not appear after login
    # so it is called here to make sure the error is visible within the test in
    # case missing launcher is causing any issues with the test
    self.dut.user_tools.login()

  def teardown_test(self):
    """Teardown steps after each test is executed."""
    # 1) Reset the passport host after each test to ensure that the passport
    #    fixtures are disabled.
    self._reset_passport_host()
    # 2) stop the recordings before cold reset in power_on_if_offline()
    self._stop_recordings()
    # 3) power on the DUT if it is offline after the test
    dut_offline_detected = self._handle_dut_offline_after_test()
    unexpected_reboot_detected = self._handle_unexpected_reboot()

    # 4) if the DUT is online, copy the screen recording files to the test
    #    output path.
    self._stop_recordings(self.current_test_info.output_path)
    # 5) if dut was detected offline ensure test is marked as failed
    if dut_offline_detected:
      asserts.fail('DUT offline at end of test.')
    # 6) handle the reboot policy
    self._handle_reboot_policy()
    # 7) if an unexpected behavior was detected, fail the test after the reboot
    #    policy is handled.
    if unexpected_reboot_detected:
      # don't fail until after the reboot policy is handled
      asserts.fail('DUT unexpectedly rebooted during test.')
    # 8) ensure that the DUT is logged in and unlocked after each test
    self.dut.user_tools.login()
    super().teardown_test()

  def _reset_passport_host(self):
    """Resets the passport host."""
    try:
      # ensure that the passport switches are disabled after the test
      self.passport_host.reset()
    except Exception as e:  # pylint: disable=broad-except
      logging.warning('Failed to reset passport host: %s', e)
      asserts.abort_class(
          'Failed to reset passport host, testbed may be in an unexpected'
          ' state.'
      )

  def _handle_unexpected_reboot(self) -> bool:
    """Checks if the DUT unexpectedly rebooted during the test.

    If a reboot is detected, an attempt will be made to recover the DUT. If
    recovery fails, then the test and any remaining tests in the class will be
    aborted.

    Returns:
      True if an unexpected reboot was detected, False otherwise.
    Raises:
      signals.TestAbortClass: If an unexpected reboot was detected and recovery
      failed.
    """
    unexpected_reboot_detected = False
    try:
      unexpected_reboot_detected = self.dut.unexpected_reboots()
    except pasit_device.PasitDeviceError as e:
      logging.warning('Failed to check for unexpected reboot: %s', e)
      asserts.abort_class(
          'Failed to check for unexpected reboot, DUT may be in an unexpected'
          ' state.'
      )
    if unexpected_reboot_detected:
      try:
        self.dut.recover_unexpected_reboot()
      except pasit_device.PasitDeviceError as e:
        # fail and don't run any other tests if recovery failed
        asserts.abort_class(f'Failed to recover from unexpected reboot: {e}')
    return unexpected_reboot_detected

  def _handle_dut_offline_after_test(self) -> bool:
    """Handles the DUT being offline after the test.

    If the DUT is offline after the test, an attempt will be made to recover the
    DUT. If recovery fails, then the test and any remaining tests in the class
    will be aborted.

    Returns:
      True if the DUT was offline after the test, False otherwise.
    Raises:
      signals.TestAbortClass: If the DUT is offline after the test and recovery
      failed.
    """
    dut_offline_after_test = False
    try:
      dut_offline_after_test = self.dut.power_on_if_offline()
    except pasit_device.PasitDeviceError as e:
      logging.warning('Failed to power on DUT: %s', e)
      asserts.abort_class(
          'The DUT is unexpectedly offline and recovery failed.'
      )
    return dut_offline_after_test

  def _teardown_class(self):
    if hasattr(self, '_cached_test_methods') and not self._cached_test_methods:
      logging.info(
          'No tests were run after filtering, skipping PASIT _teardown_class.'
      )
      return
    super()._teardown_class()

  def teardown_class(self):
    """Teardown steps after all tests are executed."""
    if hasattr(self, 'dut'):
      # stop the screen recording here in case teardown_test was not executed
      self._stop_recordings(self.root_output_path)
      self.dut.cleanup()
    super().teardown_class()

  def _stop_recordings(self, output_path: str | None = None) -> None:
    """Stops the screen recording and copies the files to the output path."""
    if self.screen_recording_policy.should_record():
      try:
        self.dut.stop_screen_recording(output_path)
      except Exception as e:  # pylint: disable=broad-except
        logging.warning('Failed to stop screen recording: %s', e)
    try:
      self.dut.stop_dmesg_recording(output_path)
    except Exception as e:  # pylint: disable=broad-except
      logging.warning('Failed to stop dmesg recording: %s', e)
    if self.input_recording_policy.should_record():
      try:
        self.dut.stop_input_recording(output_path)
      except Exception as e:  # pylint: disable=broad-except
        logging.warning('Failed to stop input recording: %s', e)

  def create(self, module: types.ModuleType) -> Any:
    """Create a component utility instance for the test Mobly controller.

    Args:
      module: The module must have a field named `registry` which is a
        dictionary of controller type as the key, and corresponding component
        utility class as the value.

    Returns:
      A component utility instance for particular Mobly controller.
    """
    controller = self.dut.controller
    for controller_type, func in module.registry.items():
      if isinstance(controller, controller_type):
        return func(controller)
    raise signals.TestError(
        f'Unknown controller type: {type(controller).__name__}'
    )

  def _create_passport_controller(self) -> passport_host_module.PassportHost:
    """Create passport host controller from the testbed configuration."""
    if 'PassportHost' in self.controller_configs:
      return self.register_controller(passport_host_module)[0]
    else:
      raise signals.TestError(
          'No PassportHost found for controller config:'
          f' {self.controller_configs}'
      )

  def skip_if_servo_needed_and_not_configured(
      self, desired_state: dut_state_manager.PowerState
  ):
    """Skip the test if servo is required and not configured."""
    asserts.skip_if(
        dut_state_manager.requires_servo(desired_state)
        and not self.dut.is_servo_configured(),
        'Test requires servo and servo is not configured.',
    )

  def capture_screenshots(self, name_prefix: str):
    """Capture screenshots and save them to the test output directory."""
    if hasattr(self, 'dut'):
      self.dut.capture_screenshots(
          self.current_test_info.output_path, name_prefix
      )

  def _capture_bugreport(self, test_failed: bool) -> None:
    """Captures a bug report if configured to."""
    if not self.bugreport_policy.should_collect_bugreport(test_failed):
      return
    logging.info('Collecting bug report for test.')
    if self.dut.is_device_offline():
      logging.warning('DUT is offline, cannot collect bug report.')
      return
    try:
      self.dut.controller.take_bug_report(
          test_name=self.current_test_info.name,
          begin_time=self.current_test_info.record.begin_time,
          destination=self.current_test_info.output_path,
      )
    except Exception as e:  # pylint: disable=broad-except
      logging.warning('Failed to collect bug report: %s', e)

  def _debug_on_test_failure(self, e: Exception) -> None:
    """Pauses the test for debugging on test failure."""
    if self.failure_policy.should_drop_to_interpreter():
      # must be assigned to a local variable to be accessible from the debugger
      test_instance = self
      logging.error('Dropping to interpreter due to test failure: %s.', e)
      logging.info(
          'You can access the test class from the debugger by using the'
          ' test_instance variable: %s',
          test_instance,
      )
      breakpoint()  # pylint: disable=forgotten-debug-statement
    elif self.failure_pause_seconds > 0:
      logging.error(
          'Pausing for %d seconds after test failure: %s.',
          self.failure_pause_seconds,
          e,
      )
      time.sleep(self.failure_pause_seconds)

  def _try_create_excerpts(self) -> None:
    """Creates excerpts for all Mobly Services."""
    try:
      self.dut.controller.services.create_output_excerpts_all(
          self.current_test_info
      )
    except Exception as e:  # pylint: disable=broad-except
      logging.warning('Failed to create excerpts: %s', e)

  def _try_capture_screenshots(self) -> None:
    """Captures screenshots for all displays."""
    if self.dut.is_device_offline():
      logging.warning('DUT is offline, cannot capture screenshots.')
      return
    try:
      self.dut.capture_screenshots(
          self.current_test_info.output_path, 'on_test_failure'
      )
    except Exception as e:  # pylint: disable=broad-except
      logging.warning('Failed to capture screenshots: %s', e)

  def try_capture_images_from_all_cameras(self, context: str) -> None:
    """Captures images from all cameras."""
    try:
      self.passport_host.capture_images_from_all_cameras(
          self.current_test_info.output_path, context
      )
    except Exception as e:  # pylint: disable=broad-except
      logging.warning('Failed to capture images from all cameras: %s', e)

  def _try_capture_camera_recordings(self) -> None:
    """Captures camera recordings from all cameras."""
    if not self.camera_recording_policy.should_record(self._test_failed):
      return
    try:
      logging.info('Capturing camera recordings on test failure.')
      self.passport_host.capture_video_from_all_cameras(
          self.current_test_info.output_path,
          'on_test_failure',
          self.camera_recording_duration_seconds,
      )
    except Exception as e:  # pylint: disable=broad-except
      # Recording video is not critical so just log error, don't raise any
      # exceptions.
      logging.warning('Failed to capture camera recordings: %s', e)

  def _apply_retry_and_repeat_to_all_tests(self):
    """Applies retry and repeat decorators to all tests if retry_count is set.

    This allows for mimicking the repeat and retry decorators for all tests
    without having to explicitly decorate each test with the retry and repeat
    decorators.  Mostly useful for testing and recreating failures/flakes in
    the lab.
    """
    retry_count = int(self.user_params.get('retry_count', 0))
    repeat_count = int(self.user_params.get('repeat_count', 0))
    max_consecutive_error = int(
        self.user_params.get('max_consecutive_error', 0)
    )
    if not retry_count and not repeat_count:
      return
    if retry_count and retry_count <= 1:
      raise signals.TestError(
          f'The retry_count must be larger than 1, got {retry_count}.'
      )
    if repeat_count and repeat_count <= 1:
      raise signals.TestError(
          f'The `repeat_count` must be larger than 1, got "{repeat_count}".'
      )
    if max_consecutive_error and not repeat_count:
      raise signals.TestError(
          '`max_consecutive_error` can only be set when `repeat_count` is set'
      )

    for test_name in self.get_existing_test_names():
      if test_name in self._generated_test_table:
        test_method = self._generated_test_table[test_name]
      else:
        test_method = getattr(type(self), test_name)

      # Do not override if already set by a decorator on a specific test.
      if not hasattr(test_method, base_test.ATTR_MAX_RETRY_CNT) and retry_count:
        setattr(test_method, base_test.ATTR_MAX_RETRY_CNT, retry_count)
      if not hasattr(test_method, base_test.ATTR_REPEAT_CNT) and repeat_count:
        setattr(test_method, base_test.ATTR_REPEAT_CNT, repeat_count)
      if (
          not hasattr(test_method, base_test.ATTR_MAX_CONSEC_ERROR)
          and max_consecutive_error
      ):
        setattr(
            test_method,
            base_test.ATTR_MAX_CONSEC_ERROR,
            max_consecutive_error,
        )

  # Note type hints intentionally not included to match underlying Mobly code
  # in base_test.py.
  def exec_one_test(self, test_name, test_method, record=None):
    """Override the Mobly exec_one_test method to allow for debugging."""

    def wrapped_test_method():
      try:
        test_method()
        # stop the screen recording before capturing the bugreport because
        # bugreport may take a DUT offline
        self._stop_recordings()
        self._capture_bugreport(False)
      # pylint: disable-next=try-except-raise
      except (signals.TestPass, signals.TestAbortSignal, signals.TestSkip):
        raise
      except Exception as e:
        self._test_failed = True
        self._stop_recordings()
        self._try_capture_camera_recordings()
        self._capture_bugreport(True)
        self._try_capture_screenshots()
        self._try_create_excerpts()
        self._debug_on_test_failure(e)
        raise e

    return super().exec_one_test(test_name, wrapped_test_method, record)

  def _handle_reboot_policy(self):
    """Reboots the DUT if the reboot policy is set to do so."""
    reboot = False
    if self.reboot_policy == pasit_test_config.RebootPolicy.ON_TEARDOWN_TEST:
      logging.info('Rebooting DUT at the end of the test.')
      reboot = True
    elif (
        self.reboot_policy == pasit_test_config.RebootPolicy.ON_FAIL
        and self._test_failed
    ):
      logging.warning('Rebooting DUT due to test failure.')
      reboot = True
    if reboot:
      if not self.dut.safe_reset():
        asserts.abort_class('Failed to reset DUT at the end of the test.')
