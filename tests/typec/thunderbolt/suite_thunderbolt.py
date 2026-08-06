#!/usr/bin/env python3
#
# Copyright (C) 2026 The Android Open Source Project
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
#

"""Thunderbolt test suite."""

from lib.pasit.passport import passport_host
from mobly import base_suite
from mobly import config_parser
from mobly import suite_runner

from . import tbt_enumeration
from . import tbt_lock_unlock
from . import tbt_login_logout


class ThunderboltTestSuite(base_suite.BaseSuite):
  """Thunderbolt test suite."""

  def setup_suite(self, config: config_parser.TestRunConfig):
    passport_host.update_passport_host_config(config)

    self.add_test_class(tbt_enumeration.ThunderboltEnumerationTest, config)
    self.add_test_class(tbt_lock_unlock.ThunderboltLockUnlockTest, config)
    self.add_test_class(tbt_login_logout.ThunderboltLoginLogoutTest, config)


def main() -> None:
  suite_runner.run_suite_class()


if __name__ == '__main__':
  main()
