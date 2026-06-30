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

"""Testing hotplug functionalities."""

import logging

from display.utils import board_capabilities
from display.utils import interface_types
from display.utils import platform_info_helper
from display.utils import ucd_test_base
from lib.pasit.passport import passport_host
from mobly import asserts
from mobly import base_suite
from mobly import config_parser
from mobly import suite_runner


class HotplugsTest(ucd_test_base.UcdTestBase):
  """Test class for testing hotplug functionalities."""

  def pre_run(self):
    for display_count in range(
        1, self._UCD_ABSOLUTE_MAX_CONNECTED_DISPLAYS + 1
    ):
      self.generate_tests(
          test_logic=self.plug_n_at_once,
          name_func=self.generate_test_name_plug_n_at_once,
          arg_sets=[(display_count,)],
      )

      # TODO: b/391360720 - Because this test uses the highest number of
      # displays supported, it will fail because we don't support all support
      # displays. So generate tests now to start at different starting counts to
      # get some signals. Once we officially support all displays, this can be a
      # static test starting at self.max_tested_displays.
      self.generate_tests(
          test_logic=self.increment_displays,
          name_func=self.generate_test_name_increment_displays,
          arg_sets=[(display_count,)],
      )

      self.generate_tests(
          test_logic=self.decrement_displays,
          name_func=self.generate_test_name_decrement_displays,
          arg_sets=[(display_count,)],
      )

      self.generate_tests(
          test_logic=self.reboot_with_displays_plugged,
          name_func=self.generate_test_name_reboot_with_displays_plugged,
          arg_sets=[(display_count,)],
      )

  def generate_test_name_plug_n_at_once(self, display_count: int) -> str:
    """Generates the test name for plugging in and out displays at once."""
    return f"test_plug_{display_count}_displays_at_once"

  def generate_test_name_increment_displays(self, display_count: int) -> str:
    """Generates the test name for incrementing displays to a specific count."""
    return f"test_increment_displays_to_{display_count}_displays"

  def generate_test_name_decrement_displays(self, display_count: int) -> str:
    """Generates the test name for decrementing displays to a specific count."""
    return f"test_decrement_displays_from_{display_count}_displays"

  def generate_test_name_reboot_with_displays_plugged(self, display_count: int):
    """Generates test name for reboot with displays plugged test."""
    display_str = f"{display_count}_display{'s' if display_count > 1 else ''}"
    return f"test_reboot_with_{display_str}_plugged"

  def plug_n_at_once(self, display_count: int):
    """Tests the system's ability to plug in and out displays at once."""

    self.skip_if_display_count_not_supported(display_count)

    self._ucd_manager.replug_displays(
        display_count=display_count, wait_for_active=True
    )
    self.check_all_screenshots_for_displays(display_count)

  def increment_displays(self, display_count: int):
    """Tests the system's ability to handle an increasing number of displays.

    This test gradually increases the number of attached displays by one,
    verifying that the system can successfully activate and manage each
    additional display.

    Args:
        display_count: The maximum number of displays to test up to.
    """
    asserts.skip_if(
        self._ucd_manager.interface_type != interface_types.InterfaceType.DP,
        "This test is only applicable to DP displays.",
    )
    self.skip_if_display_count_not_supported(display_count)
    asserts.skip_if(
        display_count < 2,
        "This test requires at least 2 displays.",
    )

    for i in range(display_count):
      display_count_to_test = i + 1
      logging.info("Plugging in %d displays.", display_count_to_test)
      self._ucd_manager.add_hotplug_displays(
          additional_display_count=1,
          wait_for_active=True,
      )
      self.check_all_screenshots_for_displays(display_count_to_test)

  def decrement_displays(self, display_count: int):
    """Tests the system's ability to handle a decreasing number of displays.

    This test starts with the maximum number of supported displays, then
    gradually removes one display at a time, verifying that the system
    continues to function correctly with each reduction in the number of
    active displays.

    Args:
        display_count: The maximum number of displays to test up to.
    """
    asserts.skip_if(
        self._ucd_manager.interface_type != interface_types.InterfaceType.DP,
        "This test is only applicable to DP displays.",
    )
    self.skip_if_display_count_not_supported(display_count)
    asserts.skip_if(
        display_count < 2,
        "This test requires at least 2 displays.",
    )

    # Plug in all available displays to start unplugging them one by one.
    self._ucd_manager.replug_displays(
        display_count=display_count,
        wait_for_active=True,
    )

    for i in range(display_count, 0, -1):
      self.check_all_screenshots_for_displays(i)

      self._ucd_manager.unplug_last_display(
          wait_for_active=True, force_mst=True
      )

  def reboot_with_displays_plugged(self, display_count: int):
    """Tests rebooting the device with displays already connected."""

    self.skip_if_display_count_not_supported(display_count)

    self._ucd_manager.replug_displays(
        display_count=display_count,
        wait_for_active=True,
    )
    asserts.assert_true(
        self._ucd_manager.wait_for_display_count(display_count),
        f"Expected {display_count} displays to be active.",
    )

    logging.info("Rebooting DUT.")
    self.dut.reboot()

    logging.info("DUT rebooted. Verifying displays are active.")
    asserts.assert_true(
        self._ucd_manager.wait_for_display_count(display_count),
        f"Expected {display_count} displays to be active.",
    )

  def test_known_issues_tracking(self):
    """Fails if the model has any known issues to remind owners to resolve them."""
    model_name = platform_info_helper.get_current_model_name(self.dut)
    known_issues = board_capabilities.get_model_known_issues(model_name)
    if known_issues:
      issues_str = []
      if getattr(known_issues, "disable_dsc", False):
        issues_str.append("disable_dsc=True")
      if getattr(known_issues, "fails_rapid_unplug_replug", False):
        issues_str.append("fails_rapid_unplug_replug=True")

      asserts.fail(
          f"Model {model_name} has known issues that need to be resolved:"
          f" {', '.join(issues_str)}. Associated bugs:"
          f" {', '.join(known_issues.bug_ids)}. Once resolved, please remove"
          " these known issues from board_capabilities.py so this test can"
          " pass."
      )


class HotplugsTestSuite(base_suite.BaseSuite):
  """Test suite for testing hotplug functionalities."""

  def setup_suite(self, config: config_parser.TestRunConfig):
    passport_host.update_passport_host_config(config)

    self.add_test_class(HotplugsTest, config)


def main() -> None:
  suite_runner.run_suite_class()


if __name__ == "__main__":
  main()
