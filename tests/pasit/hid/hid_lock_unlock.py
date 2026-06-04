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

"""Verify external keyboard functionality after lock/unlock on DUT."""

from android.platform.test.annotations import DesktopTest
from mobly import test_runner
from pasit.hid import persistent_hid_base_test


@DesktopTest(
    cujs=[
        'b/471031829',  # Keyboard/mouse work after lock/unlock
        'b/355527363',  # F{n} keys
    ],
)
class HIDLockUnlockTest(persistent_hid_base_test.PersistentHIDBaseTest):
  """Test external keyboard functionality after lock/unlock."""

  def teardown_test(self):
    try:
      self.hid.stop_key_capture()
    finally:
      super().teardown_test()  # pylint: disable=attribute-error

  def test_hid_after_lock_unlock(self):
    self.dut.user_tools.lock()
    self.dut.user_tools.unlock()
    self.verify_input(self.hid)


if __name__ == '__main__':
  test_runner.main()
