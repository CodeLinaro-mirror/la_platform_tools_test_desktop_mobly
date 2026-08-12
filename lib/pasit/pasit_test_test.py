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

  def test_no_filters_runs_all(self):
    methods = self.test_instance._get_test_methods(['test_a', 'test_b'])
    self.assertEqual([m[0] for m in methods], ['test_a', 'test_b'])

  def test_exclude_filter(self):
    self.test_instance.test_a.tags = [
        {'tag_name': 'unstable', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.user_params['exclude_tags'] = ['unstable']
    methods = self.test_instance._get_test_methods(['test_a', 'test_b'])
    self.assertEqual([m[0] for m in methods], ['test_b'])

  def test_include_filter(self):
    self.test_instance.test_a.tags = [
        {'tag_name': 'tag1', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.test_b.tags = [
        {'tag_name': 'tag2', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.user_params['include_tags'] = ['tag1']
    methods = self.test_instance._get_test_methods(['test_a', 'test_b'])
    self.assertEqual([m[0] for m in methods], ['test_a'])

  def test_filtering_with_semicolon_string(self):
    self.test_instance.test_a.tags = [
        {'tag_name': 'unstable', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.test_b.tags = [
        {'tag_name': 'disabled', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.user_params['exclude_tags'] = 'unstable; disabled'
    methods = self.test_instance._get_test_methods(['test_a', 'test_b'])
    self.assertEqual(methods, [])

  def test_precedence_exclude_takes_priority(self):
    self.test_instance.test_a.tags = [
        {'tag_name': 'tag1', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.user_params['include_tags'] = ['tag1']
    self.test_instance.user_params['exclude_tags'] = ['tag1']
    methods = self.test_instance._get_test_methods(['test_a', 'test_b'])
    self.assertEqual(methods, [])

  def test_multiple_tags_per_method(self):
    self.test_instance.test_a.tags = [
        {'tag_name': 'tag1', 'bug': None, 'test_regex': None},
        {'tag_name': 'tag2', 'bug': None, 'test_regex': None},
    ]
    self.test_instance.user_params['include_tags'] = ['tag2']
    methods = self.test_instance._get_test_methods(['test_a', 'test_b'])
    self.assertEqual([m[0] for m in methods], ['test_a'])

  def test_filtering_unstable_and_disabled(self):
    self.test_instance.test_a.tags = [
        {'tag_name': 'unstable', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.test_b.tags = [
        {'tag_name': 'disabled', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.user_params['exclude_tags'] = ['unstable', 'disabled']
    methods = self.test_instance._get_test_methods(['test_a', 'test_b'])
    self.assertEqual(methods, [])

  def test_filtering_only_unstable(self):
    self.test_instance.test_a.tags = [
        {'tag_name': 'unstable', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.test_b.tags = [
        {'tag_name': 'disabled', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.user_params['exclude_tags'] = ['unstable']
    methods = self.test_instance._get_test_methods(['test_a', 'test_b'])
    self.assertEqual([m[0] for m in methods], ['test_b'])

  def test_class_level_tagging(self):
    class TaggedTestClass(pasit_test.PasitTestClass):
      tags = [{'tag_name': 'unstable', 'bug': None, 'test_regex': None}]

    inst = TaggedTestClass(mock.MagicMock())
    inst.user_params = {'exclude_tags': ['unstable']}

    def test_c():
      pass

    inst.test_c = test_c
    inst.get_existing_test_names = mock.MagicMock(return_value=['test_c'])
    methods = inst._get_test_methods(['test_c'])
    self.assertEqual(methods, [])

  def test_class_level_tagging_with_regex(self):
    class TaggedRegexClass(pasit_test.PasitTestClass):
      tags = [{
          'tag_name': 'usb_check_after_power',
          'bug': None,
          'test_regex': r'(_off|_reboot|_shutdown)_dock$',
      }]

    inst = TaggedRegexClass(mock.MagicMock())
    inst.user_params = {'exclude_tags': ['usb_check_after_power']}

    def test_off_dock():
      pass

    def test_on_dock():
      pass

    def test_off_dockless():
      pass

    inst.test_off_dock = test_off_dock
    inst.test_on_dock = test_on_dock
    inst.test_off_dockless = test_off_dockless
    inst.get_existing_test_names = mock.MagicMock(
        return_value=['test_off_dock', 'test_on_dock', 'test_off_dockless']
    )
    methods = inst._get_test_methods(
        ['test_off_dock', 'test_on_dock', 'test_off_dockless']
    )
    self.assertEqual(
        [m[0] for m in methods], ['test_on_dock', 'test_off_dockless']
    )

  def test_single_method_with_regex_raises_error_at_runtime(self):
    self.test_instance.test_a.tags = [
        {'tag_name': 'generic_tag', 'bug': None, 'test_regex': 'dock'}
    ]
    with self.assertRaises(ValueError) as cm:
      self.test_instance._get_test_methods(['test_a'])
    self.assertEqual(
        str(cm.exception),
        "test_regex is not supported on single test method 'test_a'.",
    )

  def test_user_scenario_untagged_test_filtered(self):
    self.test_instance.user_params['exclude_tags'] = ['disabled']
    self.test_instance.user_params['include_tags'] = ['unstable']
    methods = self.test_instance._get_test_methods(['test_a', 'test_b'])
    self.assertEqual(methods, [])

  def test_generate_tests_copies_tags(self):
    def my_logic():
      pass

    my_logic.tags = [{'tag_name': 'tag1'}]

    def mock_generate_tests(test_logic, name_func, arg_sets):
      _ = test_logic
      for args in arg_sets:
        name = name_func(*args)
        mock_method = lambda: None
        self.test_instance._generated_test_table[name] = mock_method
        setattr(self.test_instance, name, mock_method)

    with mock.patch.object(
        pasit_test.base_test.BaseTestClass,
        'generate_tests',
        side_effect=mock_generate_tests,
    ):
      self.test_instance.generate_tests(
          test_logic=my_logic,
          name_func=lambda x: f'test_gen_{x}',
          arg_sets=[('param1',), ('param2',)],
      )

    self.assertTrue(hasattr(self.test_instance.test_gen_param1, 'tags'))
    self.assertEqual(
        self.test_instance.test_gen_param1.tags,
        [{'tag_name': 'tag1', 'bug': None, 'test_regex': None}],
    )
    self.assertTrue(hasattr(self.test_instance.test_gen_param2, 'tags'))
    self.assertEqual(
        self.test_instance.test_gen_param2.tags,
        [{'tag_name': 'tag1', 'bug': None, 'test_regex': None}],
    )

  def test_generate_tests_no_tags(self):
    def my_logic():
      pass

    def mock_generate_tests(test_logic, name_func, arg_sets):
      _ = test_logic
      for args in arg_sets:
        name = name_func(*args)
        setattr(self.test_instance, name, lambda: None)

    with mock.patch.object(
        pasit_test.base_test.BaseTestClass,
        'generate_tests',
        side_effect=mock_generate_tests,
    ):
      self.test_instance.generate_tests(
          test_logic=my_logic,
          name_func=lambda x: f'test_gen_{x}',
          arg_sets=[('param1',)],
      )

    self.assertFalse(hasattr(self.test_instance.test_gen_param1, 'tags'))

  def test_generate_tests_no_tags_exclude_filter_runs(self):
    def my_logic():
      pass

    def mock_generate_tests(test_logic, name_func, arg_sets):
      _ = test_logic
      for args in arg_sets:
        name = name_func(*args)
        setattr(self.test_instance, name, lambda: None)

    with mock.patch.object(
        pasit_test.base_test.BaseTestClass,
        'generate_tests',
        side_effect=mock_generate_tests,
    ):
      self.test_instance.generate_tests(
          test_logic=my_logic,
          name_func=lambda x: f'test_gen_{x}',
          arg_sets=[('param1',)],
      )

    self.test_instance.user_params['exclude_tags'] = ['disabled']
    self.test_instance.get_existing_test_names.return_value = [
        'test_gen_param1'
    ]

    methods = self.test_instance._get_test_methods(['test_gen_param1'])
    self.assertEqual([m[0] for m in methods], ['test_gen_param1'])

  def test_get_test_methods_updates_results_requested(self):
    self.test_instance.test_a.tags = [
        {'tag_name': 'unstable', 'bug': None, 'test_regex': None}
    ]
    self.test_instance.user_params['exclude_tags'] = ['unstable']
    self.test_instance.results.requested = ['test_a', 'test_b']

    methods = self.test_instance._get_test_methods(['test_a', 'test_b'])

    self.assertEqual([m[0] for m in methods], ['test_b'])
    self.assertEqual(self.test_instance.results.requested, ['test_b'])

  def test_generate_tests_with_regex_tags(self):
    class DummyTestClass(pasit_test.PasitTestClass):
      pass

    mock_config = mock.MagicMock()
    inst = DummyTestClass(mock_config)

    def my_logic():
      pass

    my_logic.tags = [
        {'tag_name': 'unstable', 'bug': 'b/123', 'test_regex': 'matching'}
    ]

    def pre_run():
      inst.generate_tests(
          test_logic=my_logic,
          name_func=lambda x: f'test_{x}',
          arg_sets=[('matching_variant',), ('other_variant',)],
      )

    pre_run()

    method_matching = inst._generated_test_table.get('test_matching_variant')
    self.assertIsNotNone(method_matching)
    self.assertTrue(hasattr(method_matching, 'tags'))
    self.assertEqual(
        method_matching.tags,
        [{'tag_name': 'unstable', 'bug': 'b/123', 'test_regex': None}],
    )

    method_other = inst._generated_test_table.get('test_other_variant')
    self.assertIsNotNone(method_other)
    self.assertFalse(hasattr(method_other, 'tags'))


class PasitTestExecutionTest(unittest.TestCase):
  """Unit tests for PasitTestClass execution flow control."""

  def setUp(self):
    super().setUp()
    self.pasit_test_instance = pasit_test.PasitTestClass(mock.MagicMock())
    self.pasit_test_instance.dut = mock.MagicMock()
    self.pasit_test_instance._test_failed = False
    self.pasit_test_instance.user_params = {}

  def test_get_test_methods_caches_results(self):
    with mock.patch.object(
        pasit_test.base_test.BaseTestClass, '_get_test_methods'
    ) as mock_get_methods:
      mock_get_methods.return_value = [('test_foo', None)]

      methods = self.pasit_test_instance._get_test_methods(['test_foo'])

      self.assertEqual(methods, [('test_foo', None)])
      self.assertEqual(
          self.pasit_test_instance._cached_test_methods, [('test_foo', None)]
      )

  def test_get_test_methods_caches_empty_results(self):
    with mock.patch.object(
        pasit_test.base_test.BaseTestClass, '_get_test_methods'
    ) as mock_get_methods:
      mock_get_methods.return_value = []

      methods = self.pasit_test_instance._get_test_methods(['test_foo'])

      self.assertEqual(methods, [])
      self.assertEqual(self.pasit_test_instance._cached_test_methods, [])

  def test_setup_class_skips_if_no_tests(self):
    self.pasit_test_instance._cached_test_methods = []

    with mock.patch.object(
        pasit_test.base_test.BaseTestClass, '_setup_class'
    ) as mock_super_setup:
      self.pasit_test_instance._setup_class()

      mock_super_setup.assert_not_called()

  def test_teardown_class_skips_if_no_tests(self):
    self.pasit_test_instance._cached_test_methods = []

    with mock.patch.object(
        pasit_test.base_test.BaseTestClass, '_teardown_class'
    ) as mock_super_teardown:
      self.pasit_test_instance._teardown_class()

      mock_super_teardown.assert_not_called()

  def test_no_results_reported_when_no_tests(self):
    self.pasit_test_instance._cached_test_methods = []
    self.pasit_test_instance.results = mock.MagicMock()

    self.pasit_test_instance._setup_class()
    self.pasit_test_instance._teardown_class()

    self.pasit_test_instance.results.add_record.assert_not_called()


if __name__ == '__main__':
  unittest.main()
