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

"""Test that verifies HID functionality across DUT power states."""

from android.platform.test.annotations import DesktopTest
from lib.pasit import dut_state_manager
from lib.pasit import pasit_hid
from lib.pasit import pasit_tags
from lib.pasit.base import base_pasit_device
from lib.utils import functools
from mobly import asserts
from mobly import test_runner
from pasit.hid import hid_base_test

FORM_FACTORS_SUPPORTING_TABLET_MODE = [
    base_pasit_device.FormFactor.CONVERTIBLE,
    base_pasit_device.FormFactor.DETACHABLE,
]


@DesktopTest(
    cujs=[
        'b/352597009',  # External HID mouse recognized
        'b/379290543',  # USB HID Device (mouse, keyboard) to dock works
        'b/471032780',  # Keyboard/mouse functional after reboot
        'b/471033230',  # Keyboard/mouse work after suspend/resume
        'b/471032468',  # Keyboard/mouse work after unplug/plug back in,
        'b/384771339',  # Keyboard/mouse work in tablet mode
        'b/352597842',  # P0 keys from the universal keycode library
        'b/369447611',  # P1 keys from the universal keycode library
        'b/369446958',  # P2 keys from the universal keycode library
        'b/471033476',  # Keyboard/mouse functional when connected through dock
        'b/379290972',  # Mice buttons forward, back to be supported by device
        'b/355664957',  # Mouse: click, right click, double click, drag
    ],
)
@functools.generate_tests
@pasit_tags.unstable(bug='b/430629699')
class PlugInHIDTest(hid_base_test.HIDBaseTest):
  """Verifies top row and character keys persist through power cycles."""

  def setup_class(self):
    super().setup_class()  # pylint: disable=attribute-error
    self.hid = self.create(pasit_hid)

  def teardown_test(self):
    try:
      self.hid.stop_key_capture()
      self.dut.set_tablet_mode(enabled=False)
    finally:
      super().teardown_test()  # pylint: disable=attribute-error

  def teardown_class(self):
    if hasattr(self, 'hid'):
      self.hid.cleanup()
    super().teardown_class()  # pylint: disable=attribute-error

  @functools.with_variants(
      on=(dut_state_manager.PowerState.ON,),
      off=(dut_state_manager.PowerState.OFF,),
      suspended=(dut_state_manager.PowerState.SUSPEND,),
  )
  def test_plug_in_hid_when_dut(
      self, target_state: dut_state_manager.PowerState
  ):
    """Scenario: Verify HID functionality while in a static power state.

    Args:
      target_state: The PowerState to evaluate.
    """
    with dut_state_manager.EnterStateAndReturnToPowerOn(self.dut, target_state):
      self.plug_in_hid_emulator()

    self.initialize_and_verify_hid_emulator(self.hid)
    self.verify_input(self.hid)

  @functools.with_variants(
      shutdown=(dut_state_manager.PowerAction.SHUTDOWN,),
      suspend=(dut_state_manager.PowerAction.SUSPEND,),
      reboot=(dut_state_manager.PowerAction.REBOOT,),
  )
  def test_plug_in_hid_then(self, target_action: dut_state_manager.PowerAction):
    """Scenario: Verify HID functionality after a power action.

    Args:
      target_action: Power Action to be performed on DUT.
    """
    self.plug_in_hid_emulator()
    dut_state_manager.execute_power_action(self.dut, target_action)

    self.initialize_and_verify_hid_emulator(self.hid)
    self.verify_input(self.hid)

  def test_plug_in_hid_then_switch_to_tablet_mode(self) -> None:
    """Verifies HID when switching to tablet mode after HID plug in."""

    asserts.skip_if(
        self.dut.get_form_factor() not in FORM_FACTORS_SUPPORTING_TABLET_MODE,
        f'Device form factor ({self.dut.get_form_factor()}) does not support '
        'tablet mode. Skipping test.',
    )
    self.plug_in_hid_emulator_and_verify(self.hid)
    self.dut.set_tablet_mode(enabled=True)
    self.verify_input(self.hid)

  def test_plug_in_hid_when_in_tablet_mode(self) -> None:
    """Verifies HID plug-in and functionality while already in tablet mode."""

    asserts.skip_if(
        self.dut.get_form_factor() not in FORM_FACTORS_SUPPORTING_TABLET_MODE,
        f'Device form factor ({self.dut.get_form_factor()}) does not support '
        'tablet mode. Skipping test.',
    )
    self.dut.set_tablet_mode(enabled=True)
    self.plug_in_hid_emulator_and_verify(self.hid)
    self.verify_input(self.hid)


if __name__ == '__main__':
  test_runner.main()
