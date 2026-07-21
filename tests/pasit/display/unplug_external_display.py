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

"""Test that unplugs an external display when DUT is in different states."""

import logging

from android.platform.test.annotations import DesktopTest
from lib.pasit import dut_state_manager
from lib.pasit import pasit_display
from lib.pasit import pasit_tags
from lib.pasit import peripheral_connector
from lib.utils import functools
from lib.utils import image
from lib.utils import skip_helpers
from mobly import test_runner
from pasit.display import display_base_test

_INTERNAL_DISPLAY_COLOR = image.NamedColor.RED
_EXTERNAL_DISPLAY_COLOR = image.NamedColor.GREEN


@DesktopTest(
    cujs=[
        'b/471032860',  # Dock and peripherals work after reboot/suspend
        'b/498336015',  # Identify displays over reconnects and power states
        'b/498336497',  # Displays work after disconnect and reconnect
    ],
    manual=[
        'al_connect_disconnect_scenarios.disconnect_display_while_al_device_suspended',
        'al_connect_disconnect_scenarios.external_display_browser_window_bounce_back_to_al_device',
        'al_persistence_of_settings.reconnect_a_previously_used_display',
        'al_persistence_of_settings.resume_suspended_al_device_with_display_connected',
    ],
)
@skip_helpers.two_displays()
@functools.generate_tests
class UnplugExternalDisplayTest(display_base_test.DisplayBaseTest):
  """Test that unplugs an external display when DUT is in different states."""

  def teardown_test(self):
    """Cleans up the display state after each test case execution."""
    try:
      self.display.set_mirror_mode(enabled=False)
    finally:
      super().teardown_test()

  @pasit_tags.unstable(bug='b/514647957')
  @functools.with_dimensions(
      on=(dut_state_manager.PowerState.ON,),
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
  @functools.with_dimensions(
      mirror_on=True,
      mirror_off=False,
  )
  def test_unplug_display_when_dut(
      self,
      target_state: dut_state_manager.PowerState,
      external_display_count: int,
      connection_type: peripheral_connector.ConnectionType,
      mirror_mode_enabled: bool,
  ):
    """Tests window persistence when displays are unplugged mid-power cycle."""
    self.skip_if_servo_needed_and_not_configured(target_state)
    self.plug_in_external_displays(external_display_count, connection_type)
    self.verify_display_count(
        external_display_count + 1, 'after initial plug-in'
    )
    display_map = self.map_displays_to_cameras_with_retries()
    external_display_ids = self.helper.get_external_display_ids(
        external_display_count
    )
    internal_display_id = self.helper.get_internal_display_id()
    self.display.set_mirror_mode(enabled=mirror_mode_enabled)
    self.verify_mirror_mode(
        mirror_mode_enabled,
        f'before {target_state.name}',
    )
    self._paint_displays(
        mirror_mode_enabled, internal_display_id, external_display_ids
    )

    # Unplug External Display(s) during ON or SUSPEND state
    with dut_state_manager.EnterStateAndReturnToPowerOn(self.dut, target_state):
      self.unplug_external_displays(
          external_display_count, connection_type=connection_type
      )

    # Verify Unplugged (Intermittent) State
    self.verify_display_count(1, 'after external display unplug')
    logging.info(
        'Verifying intermediate state: windows moved to internal display.'
    )
    self._verify_colors_moved_to_internal_display(
        display_map, mirror_mode_enabled
    )
    self.plug_in_external_displays(external_display_count, connection_type)
    self.verify_display_count(
        external_display_count + 1, 'after external display replug'
    )
    self.verify_mirror_mode(
        mirror_mode_enabled,
        f'after {target_state.name}',
    )

    logging.info('Verifying windows restored to correct displays.')
    self._verify_colors_moved_to_external_displays(
        display_map,
        external_display_ids,
        mirror_mode_enabled,
    )

  def _verify_colors_moved_to_internal_display(
      self,
      display_map: dict[pasit_display.PasitDisplay.DisplayId, str],
      mirror_mode_enabled: bool,
  ) -> None:
    """Verifies the intermittent state using the internal display camera."""
    self.capture_screenshots('intermittent_unplugged')

    internal_display_id = self.helper.get_internal_display_id()
    internal_camera_id = display_map[internal_display_id]

    if mirror_mode_enabled:
      # Verify the color showed on the internal screen is still captured
      self.verify_captured_color(
          internal_camera_id,
          _INTERNAL_DISPLAY_COLOR,
          'internal_display_after_unplug_mirror_mode',
          'Internal display did not retain the mirrored color after unplug.',
      )
    else:
      # Verify that the color initially showed on external displays collapsed
      self.verify_captured_color(
          internal_camera_id,
          _EXTERNAL_DISPLAY_COLOR,
          'internal_display_after_unplug_extended_mode',
          'Internal display did not capture the collapsed external color.',
      )

  def _verify_colors_moved_to_external_displays(
      self,
      display_map: dict[pasit_display.PasitDisplay.DisplayId, str],
      external_display_ids: list[pasit_display.PasitDisplay.DisplayId],
      mirror_mode_enabled: bool,
  ) -> None:
    """Verifies layout restored correctly across all displays after replug."""
    self.capture_screenshots('restored_plugged_in')

    internal_display_id = self.helper.get_internal_display_id()
    internal_camera_id = display_map[internal_display_id]

    if mirror_mode_enabled:
      # Verify internal and all externals show the mirrored color
      self.verify_captured_color(
          internal_camera_id,
          _INTERNAL_DISPLAY_COLOR,
          'internal_display_after_replug_mirror_mode',
          'Internal display missing mirror color after replug.',
      )
      for ext_id in external_display_ids:
        self.verify_captured_color(
            display_map[ext_id],
            _INTERNAL_DISPLAY_COLOR,
            f'external_display_{ext_id}_after_replug_mirror_mode',
            f'External display {ext_id} missing mirror color after replug.',
        )
    else:
      # Verify internal shows its color, and externals got their color back
      self.verify_captured_color(
          internal_camera_id,
          _INTERNAL_DISPLAY_COLOR,
          'internal_display_after_replug_extended_mode',
          'Internal display missing its original color after replug.',
      )
      for ext_id in external_display_ids:
        self.verify_captured_color(
            display_map[ext_id],
            _EXTERNAL_DISPLAY_COLOR,
            f'external_display_{ext_id}_after_replug_extended_mode',
            f'External window not restored to external display {ext_id}.',
        )

  def _paint_displays(
      self,
      mirror_mode_enabled: bool,
      internal_display_id: pasit_display.PasitDisplay.DisplayId,
      external_display_ids: list[pasit_display.PasitDisplay.DisplayId],
  ) -> None:
    """Paints internal and external displays based on the display mode."""
    mode_str = 'Mirror' if mirror_mode_enabled else 'Extended'
    logging.info(
        '%s mode: Showing %s on internal display %s.',
        mode_str,
        _INTERNAL_DISPLAY_COLOR.name,
        internal_display_id,
    )
    self.painter.show_color_on_display(
        _INTERNAL_DISPLAY_COLOR.value, internal_display_id
    )
    if not mirror_mode_enabled:
      for ext_id in external_display_ids:
        logging.info(
            'Extended mode: Showing %s on external display %s.',
            _EXTERNAL_DISPLAY_COLOR.name,
            ext_id,
        )
        self.painter.show_color_on_display(
            _EXTERNAL_DISPLAY_COLOR.value, ext_id
        )


if __name__ == '__main__':
  test_runner.main()
