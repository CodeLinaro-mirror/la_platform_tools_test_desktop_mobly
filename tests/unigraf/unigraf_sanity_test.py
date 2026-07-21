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

"""A small sanity check test that validates both UTC274 devices are reachable and controllable self-contained."""

import logging
from mobly import asserts
from mobly import test_runner

# pylint: disable=g-import-not-at-top
try:
  from pasit.unigraf import unigraf_base_test
except ImportError:
  import unigraf_base_test


class UnigrafSanityTest(unigraf_base_test.UnigrafBaseTest):
  """Sanity check tests to verify both UTC274 devices are reachable and controllable."""

  def test_utcs_are_reachable(self):
    """Tests that both UTC274 devices can be opened and reachable reusing the client."""
    for i, utc in enumerate(self.utcs):
      utc_id = self.utc_ids[i]
      logging.info(
          'Checking reachability of UTC %s by getting active port', utc_id
      )
      asserts.assert_true(utc.is_open(), f'UTC {utc_id} is not open.')

      active_port = utc.active_port
      logging.info('UTC %s active port: %s', utc_id, active_port)

  def test_utcs_are_controllable(self):
    """Tests that both UTC274 devices can be controlled on their respective electrical test cable ports."""
    for (
        primary_utc,
        counterpart_utc,
        port,
        label,
    ) in self.get_electrical_test_channels():
      logging.info(
          'Checking controllability on %s (port index %d)', label, port
      )
      asserts.assert_true(
          primary_utc.is_open(), f'{label} primary tester is not open'
      )
      asserts.assert_true(
          counterpart_utc.is_open(), f'{label} counterpart tester is not open'
      )

      logging.info(
          'Turning on matching port %d on primary and counterpart (%s)',
          port,
          label,
      )
      counterpart_utc.active_port = port
      primary_utc.active_port = port
      asserts.assert_equal(
          primary_utc.active_port,
          port,
          f'Failed to enable port {port} on primary tester ({label})',
      )
      asserts.assert_equal(
          counterpart_utc.active_port,
          port,
          f'Failed to enable port {port} on counterpart tester ({label})',
      )

      logging.info('Turning off port on primary tester (%s)', label)
      primary_utc.active_port = None
      asserts.assert_is_none(
          primary_utc.active_port,
          f'Failed to turn off port on primary tester ({label})',
      )


if __name__ == '__main__':
  test_runner.main()
