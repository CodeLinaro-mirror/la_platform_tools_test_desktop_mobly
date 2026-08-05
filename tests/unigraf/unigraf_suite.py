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

"""Unigraf Test Suite."""

from lib.pasit.passport import passport_host
from mobly import base_suite
from mobly import config_parser
from mobly import suite_runner

# pylint: disable=g-import-not-at-top
try:
  from pasit.unigraf import unigraf_charging_test
  from pasit.unigraf import unigraf_data_swap_test
  from pasit.unigraf import unigraf_power_swap_test
  from pasit.unigraf import unigraf_sanity_test
except ImportError:
  import unigraf_charging_test
  import unigraf_data_swap_test
  import unigraf_power_swap_test
  import unigraf_sanity_test


class UnigrafTestSuite(base_suite.BaseSuite):
  """Unigraf continuous testing suite."""

  def setup_suite(self, config: config_parser.TestRunConfig):
    passport_host.update_passport_host_config(config)

    self.add_test_class(unigraf_sanity_test.UnigrafSanityTest, config)
    self.add_test_class(unigraf_data_swap_test.UnigrafDataSwapTest, config)
    self.add_test_class(unigraf_power_swap_test.UnigrafPowerSwapTest, config)
    self.add_test_class(unigraf_charging_test.UnigrafChargingTest, config)


def main() -> None:
  suite_runner.run_suite_class()


if __name__ == '__main__':
  main()
