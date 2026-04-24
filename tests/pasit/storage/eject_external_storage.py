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

"""Test ejecting and re-inserting external storage."""

import logging

from android.platform.test.annotations import DesktopTest
from lib.pasit import peripheral_connector
from lib.utils import functools
from mobly import asserts
from mobly import test_runner
from pasit.storage import storage_base_test


@DesktopTest(
    cujs=[
        'b/471033936',  # Eject external storage
        'b/471032860',  # Dock and peripherals work after reboot/suspend
    ],
    manual=[
        'al_external_input.test_all_the_peripherals_connected_to_basic_usb_hub',
        'al_external_storage.eject_unplug_external_storage_media',
    ],
)
@functools.generate_tests
class EjectExternalStorageTest(storage_base_test.StorageBaseTest):
  """Test ejecting and re-inserting external storage after a reboot."""

  @functools.with_dimensions(
      after_reboot=(True,),
      no_reboot=(False,),
  )
  @functools.with_dimensions(
      dock=(peripheral_connector.ConnectionType.DOCK,),
      dockless=(peripheral_connector.ConnectionType.DOCKLESS,),
  )
  def test_eject(
      self,
      reboot_dut: bool,
      connection_type: peripheral_connector.ConnectionType,
  ):
    """Test ejecting and re-inserting external storage after a reboot.

    Plug in external storage, reboot the DUT if needed, eject the storage,
    and re-insert it.

    Args:
      reboot_dut: Whether to reboot the DUT before ejecting the storage.
      connection_type: The connection type of the external storage.
    """
    self.plug_in_external_storage(connection_type=connection_type)
    self.verify_external_storage_mounted_or_reformat(
        'External storage not mounted after plugging in.'
    )

    if reboot_dut:
      # Reboot the DUT to simulate inserting external storage while the DUT is
      # powered off.
      logging.info('Rebooting DUT')
      self.dut.reboot()
      logging.info('DUT rebooted')
      self.verify_external_storage_mounted(
          'External storage not mounted after reboot.',
      )

    asserts.assert_true(
        self.eject_external_storage(),
        'Failed to eject external storage after reboot.',
    )
    self.verify_external_storage_unmounted(
        'External storage not unmounted after ejecting.'
    )
    self.unplug_external_storage(connection_type=connection_type)
    self.plug_in_external_storage(connection_type=connection_type)
    self.verify_external_storage_mounted(
        'External storage not mounted after re-plugging.',
    )


if __name__ == '__main__':
  test_runner.main()
