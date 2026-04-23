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

"""Base class for tests using docking stations."""

import logging

from lib.pasit import pasit_test
from mobly import asserts


class DockTestBase(pasit_test.PasitTestClass):
  """Base class for tests using docking stations."""

  requires_device_type = pasit_test.PasitTestClass.DEVICE_TYPE_DOCK

  def setup_class(self):
    super().setup_class()
    self.dock_id = None
    self.dock_model = None

  def set_dock_filter(self, dock_name_filter: str):
    """Sets the dock ID and model based on the filter."""
    docks = self.passport_host.get_device_ids_by_type(self.DEVICE_TYPE_DOCK)

    for dock in docks:
      if dock_name_filter in dock:
        self.dock_id = dock
        break
    else:
      asserts.abort_class(
          f'No docking station with "{dock_name_filter}" in the name found.'
      )

    self.dock_model = self.passport_host.get_device_by_id(self.dock_id).model
    logging.info('Using dock: %s (Model: %s)', self.dock_id, self.dock_model)

    # Ensure dock is disconnected initially
    self.passport_host.deactivate_device_by_id(self.dock_id)

  def teardown_test(self):
    # Ensure the dock is disconnected at the end of the test/iteration
    if self.dock_id:
      self.passport_host.deactivate_device_by_id(self.dock_id)
    super().teardown_test()
