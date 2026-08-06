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

"""Base test class for tests requiring connected displays."""

import dataclasses
import logging
import os
import re
import sys
from typing import Sequence

from display.utils import connected_display_manager
from display.utils import modetest_helper
from lib.pasit import pasit_test
from lib.pasit.base import base_pasit_device
from mobly import asserts
from mobly import base_instrumentation_test
from mobly import records
from mobly import signals


@dataclasses.dataclass
class GTestSuite:
  name: str
  methods: Sequence[str]


class WrappedDisplayBaseTest(
    pasit_test.PasitTestClass,
    base_instrumentation_test.InstrumentationTestMixin,
):
  """Base class that provides utilities for running wrapped display tests."""
  DEFAULT_DATA_PATH: str = os.path.dirname(os.path.abspath(sys.argv[0]))
  DEVICE_TMP_DIR: str = '/data/local/tmp'

  display_manager: connected_display_manager.DisplayManager | None = None
  num_default_displays: int = 1
  max_tested_displays: int = 0
  # Explicit mapping dictionary of test_name -> required display count.
  # When wrapped tests run (such as IGT KMS atomic tests), they stop
  # system UI services ('vendor.hwcomposer-3'). If a multi-display test
  # skips *after* these services are stopped, background Mobly snippet
  # listeners attempt to reconnect to the dead system server, causing
  # severe 20 to 39-second socket deadlock hangs.
  # Populating this dictionary allows setup_test() to inspect the
  # requirement and skip unsupported multi-display tests early in the
  # lifecycle, completely bypassing the framework deadlocks.
  test_display_counts: dict[str, int] = {}

  apks: Sequence[str] = []
  native_modules: Sequence[str] = []
  stop_services: Sequence[str] = []

  def __init__(self, *args, **kwargs):
    super().__init__(*args, **kwargs)
    self.test_display_counts = {}

  def setup_class(self):
    super().setup_class()

    if self.passport_host:
      # Check if any video tester is present in the topology
      if self.passport_host.video_tester_client.get_connected_video_testers():
        logging.info('Video tester detected. Using VideoTesterDisplayManager.')
        self.display_manager = (
            connected_display_manager.VideoTesterDisplayManager(
                self.passport_host, self.dut
            )
        )
      else:
        logging.info('No video tester detected. Using SwitchDisplayManager.')
        self.display_manager = connected_display_manager.SwitchDisplayManager(
            self.passport_host
        )
      self.display_manager.Reset()
    else:
      logging.info(
          'No Passport topology. Assuming static display connected.'
      )
      self.max_tested_displays = self.num_default_displays

    for module in self.native_modules:
      path = self.get_resource_path(module)
      device_path = self.get_install_path(module)
      self.install_native_binary(path, device_path)
    for apk in self.apks:
      path = self.get_resource_path(apk, extension='.apk')
      self.install_apk(path)
    self._check_display_count()

  def _check_display_count(self):
    max_crtc_on_dut = modetest_helper.get_crtcs_count(self.dut)
    max_supported = (
        self.display_manager.GetMaxDisplays()
        if self.display_manager
        else self.num_default_displays
    )
    self.max_tested_displays = min(
        max_supported,
        max_crtc_on_dut - 1,  # 1 is used by eDP
    )
    logging.info('max_tested_displays: %d', self.max_tested_displays)
    asserts.assert_greater(
        self.max_tested_displays,
        0,
        'No displays are supported by the system: max_crtc_on_dut:'
        f'{max_crtc_on_dut}, max_supported_displays:{max_supported}',
    )

  def skip_if_display_count_not_supported(self, display_count: int):
    """Skips test if display count is greater than max supported displays."""
    asserts.skip_if(
        display_count > self.max_tested_displays,
        f'{display_count} is greater than the maximum supported'
        f' {self.max_tested_displays}.',
    )

  def setup_test(self):
    if self.current_test_info and hasattr(self, 'max_tested_displays'):
      if self.current_test_info.name not in self.test_display_counts:
        asserts.abort_class(
            f'Test {self.current_test_info.name} is missing from'
            ' self.test_display_counts. Every wrapped display test must clearly'
            ' register its display count requirement so early skipping is'
            ' guaranteed.'
        )
      display_count = self.test_display_counts[self.current_test_info.name]
      asserts.assert_greater(
          display_count,
          0,
          f'Test {self.current_test_info.name} registered a display count of'
          f' {display_count}. Every test must require at least 1 display.',
      )
      if display_count > self.max_tested_displays:
        self.skip_if_display_count_not_supported(display_count)

    super().setup_test()
    if self.display_manager and self.num_default_displays > 0:
      logging.info('Connecting %d display(s).', self.num_default_displays)
      self.display_manager.ConnectDisplays(self.num_default_displays)

    for service in self.stop_services:
      try:
        self.dut.shell(['stop', service])
      except base_pasit_device.ShellError as e:
        logging.warning('failed to stop service: %s: %s', service, e)

  def teardown_test(self):
    if self.display_manager:
      logging.info('Resetting display manager.')
      self.display_manager.Reset()

    for service in self.stop_services:
      try:
        self.dut.shell(['start', service])
      except base_pasit_device.ShellError as e:
        logging.warning('failed to start service: %s: %s', service, e)

    super().teardown_test()

  def get_resource_path(self, resource_name: str, extension: str = '') -> str:
    """Gets the absolute path to a test resource.

    Args:
      resource_name: Name of the resource.
      extension: Optional extension to append to the resource name.

    Returns:
      The absolute path to the resource.

    Raises:
      signals.TestError: If the resource cannot be found.
    """
    path = os.path.join(self.DEFAULT_DATA_PATH, resource_name + extension)

    files = self.user_params.get('files', {})
    if resource_name in files:
      path = files[resource_name][0]

    if not os.path.exists(path):
      raise signals.TestError(
          f"Unable to find binary at path '{resource_name}'"
      )
    return path

  def get_install_path(self, module_name: str) -> str:
    """Gets the installation path for a module on the device.

    Args:
      module_name: Name of the module.

    Returns:
      The path where the module should be installed on the device.
    """
    return os.path.join(self.DEVICE_TMP_DIR, module_name)

  def install_apk(self, path: str) -> None:
    """Installs an APK on the DUT.

    Args:
      path: Path to the APK file.
    """
    logging.info('Installing apk: %s from: %s', os.path.basename(path), path)
    self.dut.controller.adb.install(['-r', '-g', path])

  def install_native_binary(self, path: str, device_path: str) -> None:
    """Installs a native binary on the DUT.

    Args:
      path: Path to the binary on the host.
      device_path: Destination path on the device.
    """
    logging.info(
        'Installing native binary %s from %s at %s',
        os.path.basename(path),
        path,
        device_path,
    )
    self.dut.shell(['mkdir', '-p', os.path.dirname(device_path)])
    self.dut.controller.adb.push([path, device_path])
    self.dut.shell(['chmod', '+x', device_path])

  def run_all_gtest_test(self, path, test_name_suffix: str = '') -> bool:
    """Runs all tests in a GTest binary and creates a record for each subtest.

    Args:
      path: Path to the GTest binary on the DUT.
      test_name_suffix: Suffix to append to the test name in reports.

    Returns:
      a bool indicating if all tests in the binary passed
    """
    cmd = [path]
    logging.info('Running native test command: %s', ' '.join(cmd))
    output = self.dut.shell(cmd).decode('utf-8')
    logging.info('Got GTest output:\n%s', output)

    all_pass = True
    results = self._parse_gtest_result(output, test_name_suffix)
    logging.debug('Parsed GTest result: %s', results)

    # Consolidate results into logs and check for overall success.
    # We do NOT add individual subtest records to self.results to avoid
    # redundancy in the runner output (e.g. atest summary). The parent Mobly
    # test will represent the status of all internal IGT subtests.
    for method, record in results.items():
      details = getattr(record.termination_signal, 'details', '')
      if record.result == records.TestResultEnums.TEST_RESULT_SKIP:
        logging.info('[IGT SKIP] %s: %s', method, details)
      elif record.result == records.TestResultEnums.TEST_RESULT_FAIL:
        logging.error('[IGT FAIL] %s: %s', method, details)

      if record.result not in (
          records.TestResultEnums.TEST_RESULT_PASS,
          records.TestResultEnums.TEST_RESULT_SKIP,
      ):
        all_pass = False

    return all_pass

  def _create_record(self, test_name: str) -> records.TestResultRecord:
    """Creates a new TestResultRecord."""
    return records.TestResultRecord(
        t_name=test_name,
        t_class=self.TAG,
    )

  def _parse_gtest_result(
      self, output: str, test_name_suffix: str = ''
  ) -> dict[str, records.TestResultRecord]:
    # pylint: disable=line-too-long
    """Parses the output of a GTest run, including potential IGT subtests.

    Sample format of output expected:
      Running main() from external/googletest/googletest/src/gtest_main.cc
      [==========] Running 5 tests from 1 test suite.
      [----------] Global test environment set-up.
      [----------] 5 tests from KmsAtomicTests/KmsAtomicTests
      [ RUN      ] KmsAtomicTests/KmsAtomicTests.RunSubTests/AtomicInvalidParams
      [       OK ] KmsAtomicTests/KmsAtomicTests.RunSubTests/AtomicInvalidParams (953 ms)
      [ RUN      ] KmsAtomicTests/KmsAtomicTests.RunSubTests/AtomicPlaneDamage
      [       OK ] KmsAtomicTests/KmsAtomicTests.RunSubTests/AtomicPlaneDamage (1684 ms)
      [ RUN      ] KmsAtomicTests/KmsAtomicTests.RunSubTests/TestOnly
      [       OK ] KmsAtomicTests/KmsAtomicTests.RunSubTests/TestOnly (3995 ms)
      [ RUN      ] KmsAtomicTests/KmsAtomicTests.RunSubTests/PlanePrimaryOverlayMutableZpos
      platform_testing/tests/display/igt/src/igt_test_helper.cpp:118: Skipped
      IGT-Version: IGT_VERSION-GIT (x86_64) (Linux: 6.12.58-android16-6-gda2da0badf05-ab14590243 x86_64)
      Using IGT_SRANDOM=1767815670 for randomisation
      Opened device: /dev/dri/card0
      Starting subtest: plane-primary-overlay-mutable-zpos
      No dynamic tests executed.
      Subtest plane-primary-overlay-mutable-zpos: SKIP (4.068s)

      [  SKIPPED ] KmsAtomicTests/KmsAtomicTests.RunSubTests/PlanePrimaryOverlayMutableZpos (4911 ms)
      [ RUN      ] KmsAtomicTests/KmsAtomicTests.RunSubTests/PlaneImmutableZpos
      [       OK ] KmsAtomicTests/KmsAtomicTests.RunSubTests/PlaneImmutableZpos (1883 ms)
      [----------] 5 tests from KmsAtomicTests/KmsAtomicTests (13428 ms total)

    Args:
      output: The stdout from the GTest binary.
      test_name_suffix: Suffix to append to the parsed test names.

    Returns:
      A dictionary mapping test names to their result records.
    """
    # See: tools/tradefederation/core/test_framework/com/android/tradefed/testtype/GTestResultParser.java;l=229-242?
    # pylint: enable=line-too-long
    test_name_pattern = r'[\w./:;-]+'
    run_pattern = re.compile(rf'\[ RUN      \] ({test_name_pattern})')
    ok_pattern = re.compile(rf'\[       OK \] ({test_name_pattern}).*')
    failed_pattern = re.compile(rf'\[  FAILED  \] ({test_name_pattern}).*')
    skipped_pattern = re.compile(rf'\[  SKIPPED \] ({test_name_pattern}).*')

    # IGT specific patterns
    igt_subtest_start_pattern = re.compile(
        r'^Starting (?:dynamic )?subtest: (.*)$'
    )
    igt_subtest_result_pattern = re.compile(
        r'^(?:Dynamic )?Subtest (.*):'
        r' (SUCCESS|SKIP|FAIL|CRASH|TIMEOUT|INCOMPLETE)(?: \((.*)s\))?.*'
    )

    running_gtest = False
    gtest_details = []

    current_igt_name = None
    igt_details = []

    test_results = {}

    for line in output.splitlines():
      stripped_line = line.strip()

      # Check for GTest START
      if run_pattern.match(line):
        gtest_details = []
        running_gtest = True
        continue

      if not running_gtest:
        continue

      # Check for IGT subtest START
      if match := igt_subtest_start_pattern.match(stripped_line):
        current_igt_name = match.group(1)
        igt_details = [line]
        gtest_details.append(line)
        continue

      # Check for IGT subtest END
      if match := igt_subtest_result_pattern.match(stripped_line):
        sub_name, sub_result = match.group(1), match.group(2)
        sub_duration_str = match.group(3)

        full_igt_name = sub_name + test_name_suffix
        tr_record = self._create_record(full_igt_name)

        if sub_duration_str:
          try:
            sub_duration_ms = int(float(sub_duration_str) * 1000)
            # Use relative time for duration representation
            tr_record.begin_time = 0
            tr_record.end_time = sub_duration_ms
          except ValueError:
            pass

        details_str = '\n'.join(igt_details + [line])
        if sub_result == 'SUCCESS':
          tr_record.test_pass(e=signals.TestPass(details=details_str))
        elif sub_result == 'SKIP':
          tr_record.test_skip(e=signals.TestSkip(details=details_str))
        else:
          tr_record.test_fail(e=signals.TestFail(details=details_str))

        test_results[full_igt_name] = tr_record
        current_igt_name = None
        gtest_details.append(line)
        continue

      # Collect details
      if current_igt_name:
        igt_details.append(line)
      gtest_details.append(line)

      # Check for GTest END
      gtest_end_name = None
      if match := ok_pattern.match(line):
        gtest_end_name = match.group(1)
        gtest_result_method = 'test_pass'
        gtest_signal_class = signals.TestPass
      elif match := failed_pattern.match(line):
        gtest_end_name = match.group(1)
        gtest_result_method = 'test_fail'
        gtest_signal_class = signals.TestFail
      elif match := skipped_pattern.match(line):
        gtest_end_name = match.group(1)
        gtest_result_method = 'test_skip'
        gtest_signal_class = signals.TestSkip

      if gtest_end_name:
        full_gtest_name = gtest_end_name + test_name_suffix
        tr_record = self._create_record(full_gtest_name)
        details_str = '\n'.join(gtest_details)
        getattr(tr_record, gtest_result_method)(
            e=gtest_signal_class(details=details_str)
        )

        test_results[full_gtest_name] = tr_record
        running_gtest = False

    return test_results
