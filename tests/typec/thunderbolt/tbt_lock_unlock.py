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

"""Thunderbolt lock/unlock tests."""

import logging

from lib.mobly.typec import thunderbolt_sysfs
from lib.mobly.typec import typec_sysfs
from lib.utils import retry
from mobly import asserts
from mobly import test_runner
from pasit.typec import login_logout_base


class ThunderboltLockUnlockTest(login_logout_base.LoginLogoutTestBase):
  """Tests for Thunderbolt lock/unlock behavior.

  This test is only applicable to devices that support both Thunderbolt and
  DisplayPort Alternate Mode over USB-C.
  """

  def setup_class(self):
    super().setup_class(dock_name_filter='tbt3')
    self.typec_sysfs = typec_sysfs.TypeCSysfs(self.dut)
    self.tb_sysfs = thunderbolt_sysfs.ThunderboltSysfs(self.dut)

  def test_tbt3_lock_unlock(self):
    """Verifies TBT3 is not entered on lock screen, works after unlock."""

    # 1. Login to system
    logging.info('Logging in...')
    self.dut.user_tools.login()

    # 2. Lock the screen
    logging.info('Locking screen...')
    self.dut.user_tools.lock()

    # 3. Connect TBT3 hub to DUT
    logging.info('Plugging in dock: %s', self.dock_id)
    before_ports = self.typec_sysfs.get_all_ports_with_partners()
    self.passport_host.activate_device_by_id(self.dock_id)

    # Wait for port partner to appear
    after_ports = retry.retry(
        self.typec_sysfs.get_all_ports_with_partners,
        policy=retry.RetryPolicy(
            max_tries=self.MAX_TRIES,
            delay_seconds=self.RETRY_DELAY,
        ),
        until=lambda x: len(list(set(x) - set(before_ports))) <= 0,
    )
    new_ports = list(set(after_ports) - set(before_ports))
    asserts.assert_true(
        len(new_ports) > 0, 'Failed to find new Type-C port with partner'
    )
    port = new_ports[0]
    logging.info('Found new partner on port: %s', port)

    # 4. Verify TBT mode is NOT entered and DP mode is entered
    asserts.assert_false(
        self.typec_sysfs.is_tbt_mode_active(port),
        'TBT mode should NOT be active on lock screen',
    )
    logging.info(
        'TBT mode is NOT active in typec sysfs on %s as expected', port
    )

    asserts.assert_true(
        self.typec_sysfs.is_dp_mode_active(port),
        'DP mode should be active on lock screen',
    )
    logging.info(
        'DP mode is active in typec sysfs on %s as expected', port
    )

    # 5. Unlock screen
    logging.info('Unlocking screen...')
    self.dut.user_tools.unlock()

    # 6. Verify TBT mode is entered
    asserts.assert_true(
        self.typec_sysfs.is_tbt_mode_active(port), 'TBT mode SHOULD be active'
    )
    logging.info('TBT mode is active in typec sysfs on %s', port)

    # 7. Lock the screen
    logging.info('Locking screen...')
    self.dut.user_tools.lock()

    # 8. Verify TBT mode for Hub is still entered
    asserts.assert_true(
        self.typec_sysfs.is_tbt_mode_active(port),
        'TBT mode should still be active after lock',
    )
    logging.info('TBT mode is still active in typec sysfs on %s', port)


if __name__ == '__main__':
  test_runner.main()
