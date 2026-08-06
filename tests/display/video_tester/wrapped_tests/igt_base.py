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

"""Base class for wrapped IGT tests."""

import logging
import time
from typing import Mapping, Sequence

from display.utils import wrapped_display_base_test
from mobly import asserts


class IgtTestBase(wrapped_display_base_test.WrappedDisplayBaseTest):
  """Base Mobly test class for IGT wrappers."""

  stop_services = (
      '',
      'vendor.hwcomposer-3',
  )

  # Subclasses must override this with their specific mapping of
  # {GTestModuleName: DataBinaryName}
  igt_modules_map: Mapping[str, str] = {}

  @property
  def native_modules(self) -> Sequence[str]:
    # Dynamically build native_modules based on igt_modules_map and 64-bit
    # counterparts
    modules = []
    for gtest, data in self.igt_modules_map.items():
      modules.append(gtest)
      modules.append(f'{data}64')
    return modules

  num_default_displays: int = 0

  # UCD-500 supports up to 4 displays. Tests will be dynamically skipped
  # if the DUT doesn't support the requested number.
  _ABSOLUTE_MAX_CONNECTED_DISPLAYS = 4

  def pre_run(self):
    if not self.igt_modules_map:
      asserts.abort_class('Subclass must define igt_modules_map.')

    for display_count in range(
        1, self._ABSOLUTE_MAX_CONNECTED_DISPLAYS + 1
    ):
      for module in self.igt_modules_map:
        self.generate_tests(
            test_logic=self.run_igt_module,
            name_func=self.generate_test_name,
            arg_sets=[(module, display_count)],
        )
        test_name = self.generate_test_name(module, display_count)
        self.test_display_counts[test_name] = display_count

  def generate_test_name(self, module: str, display_count: int) -> str:
    """Generates the test name."""
    return f'test_{module}_{display_count}_displays'

  def run_igt_module(self, module: str, display_count: int):
    """Runs a specific IGT module with a given number of displays."""
    self.skip_if_display_count_not_supported(display_count)

    logging.info('Connecting %d display(s).', display_count)
    self.display_manager.ConnectDisplays(display_count)
    logging.info('Waiting 10s for displays to be recognized.')
    time.sleep(10)

    if not self.run_all_gtest_test(
        self.get_install_path(module),
        test_name_suffix=f'_{display_count}_displays',
    ):
      asserts.fail(f'Some IGT subtests failed in module {module}')

  def get_install_path(self, module_name: str) -> str:
    """Gets the installation path for a module.

    Args:
      module_name: The name of the module.

    Returns:
      The path where the module should be installed.
    """
    # IGT binaries should go in /data/igt_tests/
    # Check if this is one of our 64-bit data modules
    for data in self.igt_modules_map.values():
      if module_name == f'{data}64':
        return f'/data/igt_tests/{module_name}'
    return super().get_install_path(module_name)
