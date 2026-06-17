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
"""HMR Test Wrapper Suite."""

import logging
import math
import os
import time
import xmlrpc.client
import zipfile

from lib.input_robot import hmr_base_test
from mobly import asserts
from mobly import test_runner
from mobly.controllers.android_device_lib import adb

STYLUS_TESTS = [
    'grid_accuracy',
    'linearity',
    'tap_accuracy',
    'resolution_movement',
    'tilt_accuracy',
    'force',
]

TOUCH_TESTS = [
    'compass',
    'compass_with_taps',
    'drumroll',
    'finger_tracking',
    'force',
    'force_hysteresis',
    'palm_tap',
    'physical_click',
    'pinch',
    'repeated_taps',
    'stationary_then_move',
    'stationary_with_taps',
    'swipe',
    'tap',
    'stationary_with_noise',
    'single_line_with_noise',
    'walt',
]

TOUCH_INACTIVITY_TIMEOUT = 90
MAX_TEST_DURATION_TIMEOUT = 4800


class HmrTestWrapper(hmr_base_test.HmrTestClass):
  """HMR Test Wrapper Suite."""

  def setup_class(self):
    """Setup tests."""
    super().setup_class()

    # Verify input_device is provided
    self.input_device = self.user_flags.get('input_device')
    if not self.input_device:
      asserts.fail('No input_device provided in UserFlags. This is required.')

    # Generate test files
    logging.info('Triggering test generation...')
    try:
      self.output_dir = self.hmr.generate_test_files(self.user_flags)
      logging.info('Files generated in: %s', self.output_dir)

      # Pull all generated files back to host for review via zip
      logging.info('Pulling generated files from HMR to host...')
      remote_dir = self.output_dir

      zip_filename = self.hmr.zip_directory(remote_dir)
      if not zip_filename:
        logging.warning('Failed to zip directory on HMR: %s', remote_dir)
        return

      logging.info('Pulling zip file: %s', zip_filename)
      zip_data = self.hmr.get_file_bytes(zip_filename)

      if not zip_data:
        logging.warning('Failed to get contents for zip file: %s', zip_filename)
        return

      local_results_dir = os.path.join(self.log_path, 'hmr_artifacts')
      os.makedirs(local_results_dir, exist_ok=True)
      local_zip_path = os.path.join(local_results_dir, zip_filename)

      with open(local_zip_path, 'wb') as f:
        f.write(zip_data)
      logging.info('Saved zip to %s', local_zip_path)

      # Extract the zip file locally
      with zipfile.ZipFile(local_zip_path, 'r') as zip_ref:
        zip_ref.extractall(os.path.join(local_results_dir, remote_dir))
      logging.info(
          'Extracted artifacts to: %s',
          os.path.join(local_results_dir, remote_dir),
      )

      # Clean up the zip file locally
      os.remove(local_zip_path)

      # Delete zip on HMR
      self.hmr.delete_file(zip_filename)

    except (xmlrpc.client.Fault, OSError, zipfile.BadZipFile) as e:
      asserts.fail(f'Failed to generate or pull test files: {e}')

  def pre_run(self):
    """Generate tests for each test case."""
    # Read config directly from user_params and controller_configs
    # because self.hmr is not initialized yet (pre_run runs before setup_class).
    user_flags = self.user_params.get('UserFlags', {})
    stylus_options = user_flags.get('StylusTestOptions', {})
    touch_options = user_flags.get('TouchTestOptions', {})

    hmr_configs = self.controller_configs.get('HmrDevice', [])
    if not hmr_configs:
      asserts.fail('No HmrDevice configuration found in testbed.')
    tool_type = hmr_configs[0].get('tool_type')

    # Determine the expected tests based on tool type
    if tool_type == 'stylus':
      all_tests = STYLUS_TESTS
      test_options = stylus_options
    elif tool_type == 'touch':
      all_tests = TOUCH_TESTS
      test_options = touch_options
    else:
      asserts.fail(f'Unknown tool type: {tool_type}')

    # Filter tests if tests_to_run is specified
    tests_to_run = test_options.get('tests_to_run', [])
    if isinstance(tests_to_run, str):
      tests_to_run = [t.strip() for t in tests_to_run.split(',')]

    if not tests_to_run:
      tests_to_run = all_tests

    logging.info('Tests to generate: %s', tests_to_run)

    arg_sets = [(t.strip(),) for t in tests_to_run]

    self.generate_tests(
        test_logic=self._run_single_test_logic,
        name_func=self._test_name_func,
        arg_sets=arg_sets,
    )

  def test_initialize_suite(self):
    """Test case to trigger Mobly test discovery and dynamic generation."""
    logging.info('Suite initialization test executed.')

  def teardown_test(self):
    """Teardown steps after each test is executed."""
    if hasattr(self, 'current_log_path'):
      logging.info('== Teardown Test: Ensuring evemu logging is stopped ==')
      self.stop_evemu_record(self.current_log_path)

      logging.info('== Teardown Test: Cleaning up log file on DUT ==')
      self.dut.adb.shell(f'rm -f {self.current_log_path}')
    super().teardown_test()

  def _test_name_func(self, test_name: str) -> str:
    """Get the test name for the given test args."""
    return f'test_{test_name}'

  def _run_single_test_logic(self, test_name: str):
    """Run a single test sequence."""
    # Allow LinuxCNC a moment to transition to IDLE from any previous test
    time.sleep(10)

    filename = f'{self.output_dir}/{self.dut_name}_{test_name}.ngc'

    logging.info('Checking for test file: %s', filename)
    if not self.hmr.file_exists(filename):
      asserts.skip(f'Test file not found: {filename}. Skipping.')

    log_path = f'/data/local/tmp/{self.dut_name}_{test_name}.log'
    self.current_log_path = log_path

    logging.info('== Start logging evemu ==')
    self.start_evemu_record(self.input_device, log_path)

    logging.info('== Start HMR job: %s ==', filename)
    self.hmr.start_job(filename)

    # Wait for completion (heartbeat)
    start_time = time.time()
    last_known_progress = -1
    last_activity_time = time.time()
    last_size = 0
    current_size = 0

    time.sleep(2)  # Give it a moment to start

    while True:
      progress = self.hmr.get_progress()
      logging.debug('HMR Progress: %s', progress)

      if progress == 0.5:
        # Running
        if last_known_progress != 0.5:
          logging.info('Job is running...')
          last_known_progress = 0.5
        last_activity_time = time.time()
      elif progress == 0:
        # Not started or finished
        if math.isclose(last_known_progress, 0.5):
          # We were running, now we are not. Likely finished.
          logging.info('Job appears to have finished.')
          break
        elif last_known_progress == -1:
          # We haven't seen it start yet, but check if it already ran and
          # finished.
          # `741` is the size of the metadata reported by evemu at the beginning
          # of its output.
          if current_size > 741 and time.time() - last_activity_time > 15:
            logging.info(
                'Job appears to have finished (missed start transition).'
            )
            break

      # Check evemu log size on DUT for activity
      try:
        size_str = self.dut.adb.shell(f'stat -c %s {log_path}')
        size_str = (
            size_str.decode('utf-8').strip()
            if isinstance(size_str, bytes)
            else size_str.strip()
        )
        if size_str.isdigit():
          current_size = int(size_str)
          logging.debug('Evemu log size: %d', current_size)
          if current_size > last_size:
            last_activity_time = time.time()
            last_size = current_size
      except (adb.AdbError, adb.AdbTimeoutError, UnicodeDecodeError) as e:
        logging.warning('Failed to check evemu log size: %s', e)

      # Timeout logic
      if time.time() - last_activity_time > TOUCH_INACTIVITY_TIMEOUT:
        self.hmr.stop_job()
        asserts.fail(
            f'No touch activity detected on DUT for {TOUCH_INACTIVITY_TIMEOUT}'
            ' seconds. Test aborted.'
        )

      if time.time() - start_time > MAX_TEST_DURATION_TIMEOUT:
        self.hmr.stop_job()
        asserts.fail(
            f'Test execution exceeded the {MAX_TEST_DURATION_TIMEOUT} seconds'
            ' limit. Test aborted.'
        )

      time.sleep(5)

    logging.info('== Stop the logging process ==')
    self.stop_evemu_record(log_path)

    logging.info('== Pull the file from the DUT ==')
    local_output_dir = self.log_path
    local_log_path = os.path.join(
        local_output_dir, f'{self.dut_name}_{test_name}.log'
    )

    self.dut.adb.pull([log_path, local_log_path])
    logging.info('Pulled log to: %s', local_log_path)

    # Analysis Phase for THIS test
    logging.info('== Starting analysis phase for %s ==', test_name)

    if not os.path.exists(local_log_path):
      logging.warning(
          'Local log file not found for analysis: %s', local_log_path
      )
      return

    logging.info('Uploading log for analysis: %s', local_log_path)
    try:
      with open(local_log_path, 'rb') as f:
        log_data = f.read()
    except OSError as e:
      logging.exception(
          'Failed to read local log file for %s: %s', test_name, e
      )
      return

    remote_log_path = f'{self.dut_name}_{test_name}.log'
    if not self.hmr.upload_file(remote_log_path, log_data):
      logging.warning('Failed to upload log to HMR: %s', remote_log_path)
      return

    logging.info('Triggering analysis on HMR for: %s', remote_log_path)
    if not self.hmr.analyze_logs(remote_log_path):
      logging.warning('Analysis failed on HMR for: %s', remote_log_path)
      return


if __name__ == '__main__':
  test_runner.main()
