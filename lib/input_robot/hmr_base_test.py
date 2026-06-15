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
"""Base test class for HMR Mobly tests."""

import logging
import types
from typing import Any

from lib.input_robot import hmr_device
from mobly import base_test
from mobly import records
from mobly import signals
from mobly.controllers import android_device
from mobly.controllers.android_device_lib import adb


class HmrTestClass(base_test.BaseTestClass):
  """Base test class for HMR Mobly tests."""

  def setup_class(self):
    """Setup steps before any test is executed."""
    super().setup_class()

    self.dut = self.register_controller(android_device)[0]
    self.hmr = self.register_controller(hmr_device)[0]

    # Ingest user params
    self.user_flags = self.user_params.get('UserFlags', {})
    self.dut_name = self.user_flags.get('dut_name', '')
    self.input_surface_width = self.user_flags.get('input_surface_width', 0.0)
    self.input_surface_height = self.user_flags.get('input_surface_height', 0.0)
    self.output_dir = self.user_flags.get('output_dir', '')
    self.stylus_options = self.user_flags.get('StylusTestOptions', {})
    self.touch_options = self.user_flags.get('TouchTestOptions', {})

    logging.info('Loaded HMR Test Configuration:')
    logging.info('  DUT Name: %s', self.dut_name)
    logging.info(
        '  DUT Input Surface Dimensions: %fx%f mm',
        self.input_surface_width,
        self.input_surface_height,
    )
    logging.info('  Output Directory: %s', self.output_dir)
    logging.info('  HMR Address: %s', self.hmr.address)
    logging.info('  HMR Tool Type: %s', self.hmr.tool_type)

  def on_fail(self, record: records.TestResultRecord):
    """Called on test failure."""
    if hasattr(self, 'hmr'):
      hmr_errs = self.hmr.get_errors()
      if hmr_errs:
        logging.debug('HMR errors: %s', hmr_errs)
    super().on_fail(record)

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

  def start_evemu_record(self, input_device: int, log_path: str) -> None:
    """Start logging evemu events in the background.

    Uses `evemu-record` to log the events from input_device while redirecting
    them to the log path. Runs in the background on the device.

    Args:
      input_device: The index of the device to record evemu events from.
      log_path: The path of the log file to write to.
    """
    try:
      # Run in background and save PID
      evemu_record_cmd = (
          f'evemu-record /dev/input/event{input_device} > {log_path} 2>&1 & '
          f'echo $! > {log_path}.pid'
      )
      logging.debug('Starting evemu logging in background')
      self.dut.adb.shell(evemu_record_cmd)
    except adb.AdbError as e:
      logging.warning('Failed to start evemu record: %s', e)

  def stop_evemu_record(self, log_path: str) -> None:
    """Stop logging evemu events.

    Reads the PID from the file created in start_evemu_record and kills it.

    Args:
      log_path: The path of the log file that was written to.
    """
    try:
      pid_file = f'{log_path}.pid'
      pid_str = self.dut.adb.shell(f'cat {pid_file}')
      pid_str = (
          pid_str.decode('utf-8').strip()
          if isinstance(pid_str, bytes)
          else pid_str.strip()
      )
      if pid_str.isdigit():
        logging.debug('Stopping evemu logging for PID %s', pid_str)
        # Send SIGINT (2) to allow clean exit and flush buffers
        self.dut.adb.shell(f'kill -2 {pid_str}')
        # Clean up pid file
        self.dut.adb.shell(f'rm {pid_file}')
      else:
        logging.warning(
            'PID file %s did not contain a valid PID: %s', pid_file, pid_str
        )
    except adb.AdbError as e:
      logging.warning('Failed to stop evemu record: %s', e)
