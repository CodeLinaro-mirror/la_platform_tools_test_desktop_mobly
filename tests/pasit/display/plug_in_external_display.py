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

"""Test that plugs in external displays when DUT is in different states."""

import logging

from android.platform.test.annotations import DesktopTest
from lib.pasit import dut_state_manager
from lib.pasit import pasit_display
from lib.pasit import pasit_tags
from lib.pasit import peripheral_connector
from lib.utils import functools
from lib.utils import image
from lib.utils import skip_helpers
from mobly import asserts
from mobly import signals
from mobly import test_runner
from pasit.display import display_base_test


@DesktopTest(
    cujs=[
        'b/471032860',  # Dock and peripherals work after reboot/suspend
        'b/498336979',  # Connect two external displays via daisy chain
        'b/498337108',  # Displays work after startup, resume and reboot
        'b/498337187',  # Connect up to 2 external displays at a time
        'b/498337446',  # Internal display works with external displays
        'b/498337466',  # Connect to an external display
        'b/498338005',  # Connect external displays via dock
        'b/498336015',  # Settings persist after reconnect or state change
    ],
    manual=[
        'al_connect_disconnect_scenarios.boot_al_device_with_new_display_connected',
        'al_dock_and_display.connect_dp_display_with_usb_c_adapter',
        'al_dock_and_display.single_external_display_extended_mode',
        'al_dock_and_display.usb_typec_docking_station_testing',
    ],
)
@skip_helpers.two_displays()
@functools.generate_tests
class PlugInExternalDisplayTest(display_base_test.DisplayBaseTest):
  """Test that plugs in external displays when DUT is in different states."""

  def teardown_test(self):
    """Cleans up the display state after each test case execution."""
    try:
      self.display.set_mirror_mode(enabled=False)
    finally:
      super().teardown_test()  # pylint: disable=attribute-error

  @pasit_tags.unstable(
      bug='b/506997762', test_regex='off.*two_displays'
  )
  @functools.with_dimensions(
      on=(dut_state_manager.PowerState.ON,),
      off=(dut_state_manager.PowerState.OFF,),
      suspended=(dut_state_manager.PowerState.SUSPEND,),
  )
  @functools.with_dimensions(
      one_display_dock=(1, peripheral_connector.ConnectionType.DOCK),
      one_display_dockless=(1, peripheral_connector.ConnectionType.DOCKLESS),
      two_displays_dock=(2, peripheral_connector.ConnectionType.DOCK),
      two_displays_daisychain=(
          2,
          peripheral_connector.ConnectionType.DAISY_CHAIN,
      ),
  )
  def test_plug_in_display_when_dut(
      self,
      state_when_plug_display: dut_state_manager.PowerState,
      external_display_count: int,
      connection_type: peripheral_connector.ConnectionType,
  ):
    """Test that plugs in external display(s) when DUT is in different states."""
    self.skip_if_servo_needed_and_not_configured(state_when_plug_display)

    with dut_state_manager.EnterStateAndReturnToPowerOn(
        self.dut, state_when_plug_display
    ):
      self.plug_in_external_displays(external_display_count, connection_type)

    self.verify_display_count(
        external_display_count + 1,
        self.PasitEvents.AFTER_PLUG_IN,
    )

    display_id_to_camera_id = self.map_displays_to_cameras_with_retries()
    display_ids = [
        self.helper.get_internal_display_id()
    ] + self.helper.get_external_display_ids(external_display_count)
    self.verify_display_colors(
        display_id_to_camera_id, display_ids, self.PasitEvents.AFTER_PLUG_IN
    )

  @pasit_tags.unstable(
      bug='b/494328067', test_regex='shutdown.*one_display'
  )
  @pasit_tags.unstable(
      bug='b/506997762', test_regex='shutdown.*two_displays'
  )
  @functools.with_dimensions(
      reboot=dut_state_manager.PowerAction.REBOOT,
      suspend=dut_state_manager.PowerAction.SUSPEND,
      shutdown=dut_state_manager.PowerAction.SHUTDOWN,
  )
  @functools.with_dimensions(
      one_display_dock=(1, peripheral_connector.ConnectionType.DOCK),
      one_display_dockless=(1, peripheral_connector.ConnectionType.DOCKLESS),
      two_displays_dock=(2, peripheral_connector.ConnectionType.DOCK),
      two_displays_daisychain=(
          2,
          peripheral_connector.ConnectionType.DAISY_CHAIN,
      ),
  )
  @functools.with_dimensions(
      mirror_on=True,
      mirror_off=False,
  )
  def test_plug_in_display_then(
      self,
      target_action: dut_state_manager.PowerAction,
      external_display_count: int,
      connection_type: peripheral_connector.ConnectionType,
      mirror_mode_enabled: bool,
  ):
    """Tests display persistence across different power actions."""
    self.skip_if_servo_needed_and_not_configured(target_action)

    self.plug_in_external_displays(external_display_count, connection_type)
    self.verify_display_count(
        external_display_count + 1,
        self.PasitEvents.AFTER_PLUG_IN,
    )
    display_map = self.map_displays_to_cameras_with_retries()
    original_display_ids = self.display.get_display_ids()
    self.display.set_mirror_mode(enabled=mirror_mode_enabled)
    self.verify_mirror_mode(
        mirror_mode_enabled,
        f'before {target_action.name}',
    )
    dut_state_manager.execute_power_action(self.dut, target_action)

    self.verify_display_count(
        external_display_count + 1,
        target_action.after_event,
    )
    updated_display_map = self._verify_and_update_display_mappings(
        original_display_ids,
        display_map,
        target_action.after_event,
    )
    external_display_ids = self.helper.get_external_display_ids(
        external_display_count
    )
    self.verify_mirror_mode(
        mirror_mode_enabled,
        target_action.after_event,
    )
    if mirror_mode_enabled:
      self._verify_external_display_colors_in_mirror_mode(
          updated_display_map,
          external_display_ids,
          target_action.after_event,
      )
    else:
      display_ids = [
          self.helper.get_internal_display_id()
      ] + external_display_ids

      self.verify_display_colors(
          updated_display_map, display_ids, target_action.after_event
      )

  def _verify_external_display_colors_in_mirror_mode(
      self,
      display_map: dict[pasit_display.PasitDisplay.DisplayId, str],
      external_display_ids: list[pasit_display.PasitDisplay.DisplayId],
      context: str,
  ) -> None:

    internal_display_id = self.helper.get_internal_display_id()
    color = image.NamedColor.RED
    self.painter.show_color_on_display(color.value, internal_display_id)

    if not self.is_color_captured(
        display_map[internal_display_id],
        color,
        f'mirror_mode_{internal_display_id}',
    ):
      logging.warning(
          'Internal display did not show expected color %s',
          context,
      )

    any_displays_failed = False
    for display_id in external_display_ids:
      color_matched = self.is_color_captured(
          display_map[display_id], color, f'mirror_mode_{display_id}'
      )
      if not color_matched:
        any_displays_failed = True
        logging.error(
            'Failed to detect %s on the external display %r',
            color.name,
            display_id,
        )

    asserts.assert_false(
        any_displays_failed,
        f'External display is not mirroring the internal display: {context}',
    )

  def _verify_and_update_display_mappings(
      self,
      original_display_ids: list[pasit_display.PasitDisplay.DisplayId],
      old_display_map: dict[pasit_display.PasitDisplay.DisplayId, str],
      action_context: str,
  ) -> dict[pasit_display.PasitDisplay.DisplayId, str]:
    """Fetches new display IDs and updates the display map and external IDs.

    Args:
      original_display_ids: All DisplayIds captured before the action.
      old_display_map: The original mapping of DisplayId to Camera ID.
      action_context: Context string for assertion logging.

    Returns:
      A dictionary mapping PasitDisplay.DisplayId to camera.
    """
    # Fetch the new display IDs after the reboot/power action
    current_display_ids = self.display.get_display_ids()
    original_to_current_map = {}

    for current_id in current_display_ids:
      original_id = next(
          (
              orig_id
              for orig_id in original_display_ids
              if current_id.is_same_physical_display(orig_id)
          ),
          None,
      )
      if original_id is None:
        raise signals.TestError(
            f'Failed to match the display IDs: {action_context}'
        )
      original_to_current_map[original_id] = current_id

    # Update the display map with the new Display IDs
    updated_display_map = {
        original_to_current_map[orig_id]: camera_id
        for orig_id, camera_id in old_display_map.items()
    }

    return updated_display_map


if __name__ == '__main__':
  test_runner.main()
