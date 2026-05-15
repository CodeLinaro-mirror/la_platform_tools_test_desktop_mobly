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

"""USB4 lock/unlock tests."""

import logging

from lib.mobly.typec import thunderbolt_sysfs
from lib.mobly.typec import typec_sysfs
from lib.utils import retry
from mobly import asserts
from mobly import test_runner
from mobly.controllers.android_device_lib import adb
from pasit.typec import login_logout_base


class Usb4LockUnlockTest(login_logout_base.LoginLogoutTestBase):
  """Tests for USB4 lock/unlock behavior."""

  def setup_class(self):
    super().setup_class(dock_name_filter='usb4')
    self.typec_sysfs = typec_sysfs.TypeCSysfs(self.dut)
    self.tb_sysfs = thunderbolt_sysfs.ThunderboltSysfs(self.dut)

  def _get_sd_devices(self):
    try:
      res = (
          self.dut.controller.adb.shell('ls /dev/block/sd* 2>/dev/null')
          .decode('utf-8')
          .split()
      )
      return [d for d in res if d]
    except adb.AdbError:
      return []

  def test_usb4_lock_unlock(self):
    """Verifies USB4 PCI tunnels don't work on lock screen, work after unlock."""

    # 1. Login to system
    logging.info('Logging in...')
    self.dut.user_tools.login()

    # 2. Lock the screen
    logging.info('Locking screen...')
    self.dut.user_tools.lock()

    # 3. Connect USB4 hub to DUT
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

    # 4. Verify USB4 mode is entered
    usb4_mode_active = retry.retry(
        lambda: self.typec_sysfs.is_usb4_mode_active(port),
        policy=retry.RetryPolicy(
            max_tries=self.MAX_TRIES,
            delay_seconds=self.RETRY_DELAY,
        ),
        until=lambda x: x,
    )

    asserts.assert_true(usb4_mode_active, 'USB4 mode should be active')
    logging.info('USB4 mode is active in typec sysfs on %s', port)

    # Get baseline NVMe and SD devices
    baseline_nvme = self.tb_sysfs.get_nvme_devices()
    baseline_sd = self._get_sd_devices()
    logging.info('Baseline NVMe devices: %s', baseline_nvme)
    logging.info('Baseline SD devices: %s', baseline_sd)

    # 5. Unlock screen
    logging.info('Unlocking screen...')
    self.dut.user_tools.unlock()

    # Wait for USB4 device to fully enumerate
    device_id = retry.retry(
        lambda: self.tb_sysfs.find_device_by_name_substring(self.dock_model),
        policy=retry.RetryPolicy(
            max_tries=self.MAX_TRIES,
            delay_seconds=self.RETRY_DELAY,
        ),
        until=lambda x: x,
    )
    asserts.assert_is_not_none(
        device_id,
        f'Failed to find USB4 device {self.dock_model} after unlock in'
        ' /sys/bus/thunderbolt/devices',
    )
    logging.info('Found USB4 device: %s', device_id)

    # 6. Verify TBT SSD connects only as an NVME device
    current_nvme = self.tb_sysfs.get_nvme_devices()
    current_sd = self._get_sd_devices()
    logging.info('Current NVMe devices: %s', current_nvme)
    logging.info('Current SD devices: %s', current_sd)

    new_nvme = list(set(current_nvme) - set(baseline_nvme))
    new_sd = list(set(current_sd) - set(baseline_sd))

    asserts.assert_true(
        len(new_nvme) > 0, 'No new NVMe device found after unlock'
    )
    asserts.assert_true(
        len(new_sd) == 0,
        f'Unexpected standard block devices (sdX) enumerated: {new_sd}',
    )
    logging.info('Verified SSD connected only as NVMe device: %s', new_nvme)

    # 7. Verify USB4 mode is still entered
    asserts.assert_true(
        self.typec_sysfs.is_usb4_mode_active(port),
        'USB4 mode should be active after unlock',
    )
    logging.info('USB4 mode is still active in typec sysfs on %s', port)

    # 8. Lock the screen
    logging.info('Locking screen...')
    self.dut.user_tools.lock()

    # 9. Verify USB4 mode is still entered
    asserts.assert_true(
        self.typec_sysfs.is_usb4_mode_active(port),
        'USB4 mode should be active after lock',
    )
    logging.info('USB4 mode is still active in typec sysfs on %s', port)


if __name__ == '__main__':
  test_runner.main()
