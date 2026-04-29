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

"""PASIT Dock Suite."""

from lib.pasit.passport import passport_host
from mobly import base_suite
from mobly import config_parser
from mobly import suite_runner
from pasit.dock import dock_charging
from pasit.dock import plug_unplug_dock


class PasitDockSuite(base_suite.BaseSuite):
  """PASIT Dock Suite."""

  def setup_suite(self, config: config_parser.TestRunConfig):
    """Initializes the suite and adds individual dock test classes."""
    passport_host.update_passport_host_config(config)

    self.add_test_class(plug_unplug_dock.PlugUnplugDockTest, config)
    self.add_test_class(dock_charging.DockChargingTest, config)


def main() -> None:
  """Main entry point to run the PasitDockSuite."""
  suite_runner.run_suite_class()


if __name__ == '__main__':
  main()
