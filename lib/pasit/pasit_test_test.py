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

"""Unit tests for pasit_test.py."""

import unittest
from unittest import mock

from lib.pasit import pasit_test
from lib.pasit import pasit_test_config


class PasitTestTest(unittest.TestCase):
  """Unit tests for the PasitTestClass reboot behavior."""

  def setUp(self):
    super().setUp()
    self.pasit_test_instance = pasit_test.PasitTestClass(mock.MagicMock())
    self.pasit_test_instance.dut = mock.MagicMock()
    self.pasit_test_instance._test_failed = False

  def test_reboot_policy_none_on_success(self):
    self.pasit_test_instance.reboot_policy = pasit_test_config.RebootPolicy.NONE
    self.pasit_test_instance._handle_reboot_policy()
    self.pasit_test_instance.dut.safe_reset.assert_not_called()

  def test_reboot_policy_none_on_fail(self):
    self.pasit_test_instance._test_failed = True
    self.pasit_test_instance.reboot_policy = pasit_test_config.RebootPolicy.NONE
    self.pasit_test_instance._handle_reboot_policy()
    self.pasit_test_instance.dut.safe_reset.assert_not_called()

  def test_reboot_policy_on_fail_on_success(self):
    self.pasit_test_instance.reboot_policy = (
        pasit_test_config.RebootPolicy.ON_FAIL
    )
    self.pasit_test_instance._handle_reboot_policy()
    self.pasit_test_instance.dut.safe_reset.assert_not_called()

  def test_reboot_policy_on_fail_on_fail(self):
    self.pasit_test_instance._test_failed = True
    self.pasit_test_instance.reboot_policy = (
        pasit_test_config.RebootPolicy.ON_FAIL
    )
    self.pasit_test_instance._handle_reboot_policy()
    self.pasit_test_instance.dut.safe_reset.assert_called_once()

  def test_reboot_policy_on_teardown_on_success(self):
    self.pasit_test_instance.reboot_policy = (
        pasit_test_config.RebootPolicy.ON_TEARDOWN_TEST
    )
    self.pasit_test_instance._handle_reboot_policy()
    self.pasit_test_instance.dut.safe_reset.assert_called_once()

  def test_reboot_policy_on_teardown_on_fail(self):
    self.pasit_test_instance._test_failed = True
    self.pasit_test_instance.reboot_policy = (
        pasit_test_config.RebootPolicy.ON_TEARDOWN_TEST
    )
    self.pasit_test_instance._handle_reboot_policy()
    self.pasit_test_instance.dut.safe_reset.assert_called_once()


class PasitTestFilteringTest(unittest.TestCase):
  """Unit tests for PasitTestClass test filtering."""

  def setUp(self):
    super().setUp()
    mock_config = mock.MagicMock()
    self.test_instance = pasit_test.PasitTestClass(mock_config)
    self.test_instance.user_params = {}

    # Mock get_existing_test_names
    self.test_instance.get_existing_test_names = mock.MagicMock(
        return_value=['test_a', 'test_b']
    )

    # Create dummy methods on the instance
    def test_a():
      pass

    def test_b():
      pass

    # Assign bound methods or just functions?
    # In Python, assigning a function to an instance attribute doesn't make it
    # a bound method. But getattr(self, test_name) will just return the
    # function, which is fine for checking tags.
    self.test_instance.test_a = test_a
    self.test_instance.test_b = test_b

  @mock.patch('mobly.base_test.BaseTestClass.run')
  def test_no_filters_runs_all(self, mock_super_run):
    self.test_instance.run()
    mock_super_run.assert_called_once_with(test_names=['test_a', 'test_b'])

  @mock.patch('mobly.base_test.BaseTestClass.run')
  def test_exclude_filter(self, mock_super_run):
    self.test_instance.test_a.tags = [
        {'tag_name': 'unstable', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.user_params['exclude_tags'] = ['unstable']
    self.test_instance.run()
    mock_super_run.assert_called_once_with(test_names=['test_b'])

  @mock.patch('mobly.base_test.BaseTestClass.run')
  def test_include_filter(self, mock_super_run):
    self.test_instance.test_a.tags = [
        {'tag_name': 'tag1', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.test_b.tags = [
        {'tag_name': 'tag2', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.user_params['include_tags'] = ['tag1']
    self.test_instance.run()
    mock_super_run.assert_called_once_with(test_names=['test_a'])

  @mock.patch('mobly.base_test.BaseTestClass.run')
  def test_filtering_with_semicolon_string(self, mock_super_run):
    self.test_instance.test_a.tags = [
        {'tag_name': 'unstable', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.test_b.tags = [
        {'tag_name': 'disabled', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.user_params['exclude_tags'] = 'unstable; disabled'
    self.test_instance.run()
    # all tests filtered run should not get called
    mock_super_run.assert_not_called()

  @mock.patch('mobly.base_test.BaseTestClass.run')
  def test_precedence_exclude_takes_priority(self, mock_super_run):
    self.test_instance.test_a.tags = [
        {'tag_name': 'tag1', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.user_params['include_tags'] = ['tag1']
    self.test_instance.user_params['exclude_tags'] = ['tag1']
    self.test_instance.run()
    # all tests filtered run should not get called
    mock_super_run.assert_not_called()

  @mock.patch('mobly.base_test.BaseTestClass.run')
  def test_multiple_tags_per_method(self, mock_super_run):
    self.test_instance.test_a.tags = [
        {'tag_name': 'tag1', 'bug': None, 'test_regex': None},
        {'tag_name': 'tag2', 'bug': None, 'test_regex': None},
    ]
    self.test_instance.user_params['include_tags'] = ['tag2']
    self.test_instance.run()
    mock_super_run.assert_called_once_with(test_names=['test_a'])

  @mock.patch('mobly.base_test.BaseTestClass.run')
  def test_filtering_unstable_and_disabled(self, mock_super_run):
    self.test_instance.test_a.tags = [
        {'tag_name': 'unstable', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.test_b.tags = [
        {'tag_name': 'disabled', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.user_params['exclude_tags'] = ['unstable', 'disabled']
    self.test_instance.run()
    # all tests filtered run should not get called
    mock_super_run.assert_not_called()

  @mock.patch('mobly.base_test.BaseTestClass.run')
  def test_filtering_only_unstable(self, mock_super_run):
    self.test_instance.test_a.tags = [
        {'tag_name': 'unstable', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.test_b.tags = [
        {'tag_name': 'disabled', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.user_params['exclude_tags'] = ['unstable']
    self.test_instance.run()
    mock_super_run.assert_called_once_with(test_names=['test_b'])

  @mock.patch('mobly.base_test.BaseTestClass.run')
  def test_class_level_tagging(self, mock_super_run):
    class TaggedTestClass(pasit_test.PasitTestClass):
      tags = [{'tag_name': 'unstable', 'bug': None, 'test_regex': None}]

    inst = TaggedTestClass(mock.MagicMock())
    inst.user_params = {'exclude_tags': ['unstable']}

    def test_c():
      pass

    inst.test_c = test_c
    inst.get_existing_test_names = mock.MagicMock(return_value=['test_c'])

    inst.run()
    # all tests filtered run should not get called
    mock_super_run.assert_not_called()

  @mock.patch('mobly.base_test.BaseTestClass.run')
  def test_single_method_with_regex_raises_error_at_runtime(
      self, mock_super_run
  ):
    self.test_instance.test_a.tags = [
        {'tag_name': 'generic_tag', 'bug': None, 'test_regex': 'dock'}
    ]
    with self.assertRaises(ValueError) as cm:
      self.test_instance.run()
    self.assertEqual(
        str(cm.exception),
        "test_regex is not supported on single test method 'test_a'.",
    )
    mock_super_run.assert_not_called()

  @mock.patch('mobly.base_test.BaseTestClass.run')
  def test_user_scenario_untagged_test_filtered(self, mock_super_run):
    self.test_instance.user_params['exclude_tags'] = ['disabled']
    self.test_instance.user_params['include_tags'] = ['unstable']
    self.test_instance.run()
    # all tests filtered run should not get called
    mock_super_run.assert_not_called()


if __name__ == '__main__':
  unittest.main()
