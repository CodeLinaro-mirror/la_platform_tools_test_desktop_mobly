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
"""Test the parsing of user supplied configuration.

Sample Config:

.. code-block:: yaml

    TestBeds:
    - Name: HmrTestbed
      Controllers:
        AndroidDevice:
        - serial: "192.168.X.Y:5555"
        HmrDevice:
        - address: "192.168.X.Z"
          generation: "gen_2"
          tool_type: "stylus"
      TestParams:
        UserFlags:
          dut_name: "redrix"
          input_surface_width: 150.00
          input_surface_height: 150.00
          output_dir: "output"
          StylusTestOptions:
            tests_to_run: ["in-situ"]
            insitu_pitch_mm: 0.4
          TouchTestOptions:
            taps_per_location: 20
"""

from lib.input_robot import hmr_base_test
from mobly import asserts
from mobly import test_runner


class TestConfig(hmr_base_test.HmrTestClass):
  """HMR API config test."""

  def test_user_params_ingestion(self):
    """Verify that user_params are correctly ingested and available."""
    # We assert these only if UserFlags is provided in the configuration.
    if self.user_flags:
      asserts.assert_true(hasattr(self, 'dut_name'), 'Missing dut_name')
      asserts.assert_true(hasattr(self, 'input_surface_width'), 'Missing input_surface_width')
      asserts.assert_true(hasattr(self, 'input_surface_height'), 'Missing input_surface_height')
      asserts.assert_true(hasattr(self, 'output_dir'), 'Missing output_dir')
      asserts.assert_true(hasattr(self, 'stylus_options'),
                          'Missing stylus_options')
      asserts.assert_true(hasattr(self, 'touch_options'),
                          'Missing touch_options')

      # Specifically test logic against example config.yaml
      if self.user_flags.get('dut_name'):
        asserts.assert_equal(self.dut_name, 'redrix')
        asserts.assert_equal(self.input_surface_width, 150.00)
        asserts.assert_equal(self.input_surface_height, 150.00)
        asserts.assert_equal(self.output_dir, 'output')
        asserts.assert_is_instance(self.stylus_options, dict)
        asserts.assert_is_instance(self.touch_options, dict)

        # Check StylusTestOptions if present
        if self.stylus_options:
          asserts.assert_true('tests_to_run' in self.stylus_options,
                              'Missing tests_to_run in StylusTestOptions')
          asserts.assert_equal(self.stylus_options.get('insitu_pitch_mm'), 0.4)

  def test_hmr_device_config_ingestion(self):
    """Verify HmrDevice configuration ingestion."""
    asserts.assert_true(hasattr(self, 'hmr'), 'HmrDevice not registered')
    # Verify values if executed with exampleconfig.yaml
    if self.hmr.address.startswith('192.168.'):
      asserts.assert_equal(self.hmr.generation, 'gen_2')
      asserts.assert_equal(self.hmr.tool_type, 'stylus')


if __name__ == '__main__':
  test_runner.main()
