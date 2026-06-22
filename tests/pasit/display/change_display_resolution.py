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

"""Test changing external display resolutions with dock and dockless mode."""

import enum
import logging

from android.platform.test.annotations import DesktopTest
from lib.pasit import dut_state_manager
from lib.pasit import pasit_display
from lib.pasit import pasit_tags
from lib.pasit import peripheral_connector
from lib.pasit import test_policy
from lib.utils import functools
from lib.utils import retry
from mobly import asserts
from mobly import test_runner
from pasit.display import display_base_test


class ResolutionType(enum.Enum):
  LOWEST = 'lowest'
  MIDDLE = 'middle'
  HIGHEST_RESOLUTION = 'highest_resolution'
  HIGHEST_REFRESH_RATE = 'highest_refresh_rate'


class ResolutionVerificationContext(enum.StrEnum):
  """Context indicators for display resolution verification events."""

  INITIAL = 'after initially set'

  @staticmethod
  def after_power_action(
      power_action: dut_state_manager.PowerAction
  ) -> str:
    """Returns the event name."""
    return f'after {power_action.name}'

  @staticmethod
  def after_unplug_during(
      power_state: dut_state_manager.PowerState
  ) -> str:
    """Returns the event name."""
    return f'after unplug during {power_state.name}'


@DesktopTest(
    cujs=[
        'b/498337568',  # Display resolution/refresh rate applied correctly
        'b/498337593',  # Use max supported resolutions and refresh rates
        'b/498336015',  # Settings persist after reconnect or state change
    ],
)
@functools.generate_tests
class ChangeDisplayResolutionTest(display_base_test.DisplayBaseTest):
  """Test changing external display resolution and refresh rate with dock and dockless mode."""

  @pasit_tags.unstable(bug='b/506997762', test_regex='two_displays')
  @functools.with_variants(
      one_display_dock=(peripheral_connector.ConnectionType.DOCK, 1),
      one_display_dockless=(peripheral_connector.ConnectionType.DOCKLESS, 1),
      two_displays_dock=(peripheral_connector.ConnectionType.DOCK, 2),
      two_displays_daisychain=(
          peripheral_connector.ConnectionType.DAISY_CHAIN,
          2,
      ),
  )
  def test_external_display_resolution(
      self,
      connection_type: peripheral_connector.ConnectionType,
      external_display_count: int,
  ):
    self.plug_in_external_displays(external_display_count, connection_type)
    self.verify_display_count(
        external_display_count + 1,
        'after external displays plug in',
    )
    external_display_ids = self.helper.get_external_display_ids(
        external_display_count
    )
    initial_resolutions, display_support_maps = self._get_initial_display_info(
        external_display_ids
    )
    for resolution_type in ResolutionType:
      logging.info('Testing %s display modes', resolution_type.value)
      for display_id in external_display_ids:
        logging.debug(
            'Display %r supported resolutions: %s',
            display_id,
            display_support_maps[display_id],
        )
        mode_id, target_resolution = self._get_representative_resolution(
            display_support_maps[display_id], resolution_type
        )
        self._set_and_verify_resolution(
            display_id,
            mode_id,
            target_resolution,
            ResolutionVerificationContext.INITIAL,
        )
      self.capture_screenshots(
          f'Resolution_{resolution_type.value}_all_displays'
      )
    self._restore_initial_resolutions(initial_resolutions)

  @pasit_tags.unstable(bug='b/516674319')
  @functools.with_dimensions(
      shutdown=dut_state_manager.PowerAction.SHUTDOWN,
      reboot=dut_state_manager.PowerAction.REBOOT,
      suspend=dut_state_manager.PowerAction.SUSPEND,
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
  def test_resolution_persistence_after(
      self,
      target_action: dut_state_manager.PowerAction,
      external_display_count: int,
      connection_type: peripheral_connector.ConnectionType,
  ) -> None:
    """Tests if modified resolutions persist across DUT power cycle actions."""
    self.skip_if_servo_needed_and_not_configured(target_action)
    self.plug_in_external_displays(external_display_count, connection_type)
    self.verify_display_count(
        external_display_count + 1, 'after initial plug-in'
    )
    original_display_ids = self.helper.get_external_display_ids(
        external_display_count
    )
    initial_resolutions, display_support_map = self._get_initial_display_info(
        original_display_ids
    )

    expected_modes = {}
    for display_id in original_display_ids:
      mode_id, target_res = self._get_representative_resolution(
          display_support_map[display_id], ResolutionType.MIDDLE
      )
      self._set_and_verify_resolution(
          display_id, mode_id, target_res, ResolutionVerificationContext.INITIAL
      )
      expected_modes[display_id] = (mode_id, target_res)

    dut_state_manager.execute_power_action(self.dut, target_action)
    current_display_ids = self.helper.get_external_display_ids(
        external_display_count
    )

    original_to_current_id_map = self._verify_persisted_resolutions_and_map_ids(
        current_display_ids,
        original_display_ids,
        expected_modes,
        ResolutionVerificationContext.after_power_action(target_action),
    )

    self._restore_initial_resolutions(
        initial_resolutions, original_to_current_id_map
    )

  @pasit_tags.unstable(bug='b/516674319')
  @functools.with_dimensions(
      on=dut_state_manager.PowerState.ON,
      off=dut_state_manager.PowerState.OFF,
      suspended=dut_state_manager.PowerState.SUSPEND,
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
  def test_resolution_persistence_unplug_when_dut(
      self,
      unplug_during_state: dut_state_manager.PowerState,
      external_display_count: int,
      connection_type: peripheral_connector.ConnectionType,
  ) -> None:
    """Tests if display resolutions persist after unplug events."""
    self.plug_in_external_displays(external_display_count, connection_type)
    self.verify_display_count(
        external_display_count + 1, 'after initial plug-in'
    )
    original_display_ids = self.helper.get_external_display_ids(
        external_display_count
    )
    initial_resolutions, display_support_maps = self._get_initial_display_info(
        original_display_ids
    )

    expected_modes = {}
    for display_id in original_display_ids:
      mode_id, target_res = self._get_representative_resolution(
          display_support_maps[display_id], ResolutionType.MIDDLE
      )
      self._set_and_verify_resolution(
          display_id, mode_id, target_res, ResolutionVerificationContext.INITIAL
      )
      expected_modes[display_id] = (mode_id, target_res)

    with dut_state_manager.EnterStateAndReturnToPowerOn(
        self.dut, unplug_during_state
    ):
      logging.info(
          'Disconnecting display while DUT is in state: %s',
          unplug_during_state.name,
      )
      self.unplug_external_displays(external_display_count, connection_type)

    self.verify_display_count(1, 'while external displays are disconnected')
    logging.info('Re-connecting external display configurations.')
    self.plug_in_external_displays(external_display_count, connection_type)
    self.verify_display_count(
        external_display_count + 1, 'after restoration re-plug'
    )
    current_display_ids = self.helper.get_external_display_ids(
        external_display_count
    )
    original_to_current_id_map = self._verify_persisted_resolutions_and_map_ids(
        current_display_ids,
        original_display_ids,
        expected_modes,
        ResolutionVerificationContext.after_unplug_during(
            unplug_during_state
        ),
    )

    self._restore_initial_resolutions(
        initial_resolutions, original_to_current_id_map
    )

  def _get_initial_display_info(
      self, external_display_ids: list[pasit_display.PasitDisplay.DisplayId]
  ) -> tuple[
      dict[
          pasit_display.PasitDisplay.DisplayId,
          pasit_display.PasitDisplay.DisplayResolution,
      ],
      dict[
          pasit_display.PasitDisplay.DisplayId,
          dict[str, pasit_display.PasitDisplay.DisplayResolution],
      ],
  ]:
    """Gets the initial resolutions and supported modes for external displays.

    Args:
      external_display_ids: A list of external display IDs.

    Returns:
      A tuple containing:
        - initial_resolutions: A dictionary mapping each DisplayId to its
          initial DisplayResolution.
        - display_support_maps: A dictionary mapping each DisplayId to another
          dictionary. This inner dictionary maps mode strings to their
          corresponding DisplayResolution, representing all supported modes
          for that display.
    """
    initial_resolutions = {}
    display_support_maps = {}
    for display_id in external_display_ids:
      initial_resolutions[display_id] = self.display.get_display_resolution(
          display_id
      )
      display_support_maps[display_id] = (
          self.display.get_supported_display_resolutions(display_id)
      )
    return initial_resolutions, display_support_maps

  def _get_representative_resolution(
      self,
      support_map: dict[str, pasit_display.PasitDisplay.DisplayResolution],
      resolution_type: ResolutionType,
  ) -> tuple[str, pasit_display.PasitDisplay.DisplayResolution]:
    # Primary: Area, Secondary: Refresh Rate
    sorted_by_resolution = sorted(support_map.keys(), key=support_map.get)

    # Primary: Refresh Rate, Secondary: Area
    sorted_by_refresh = sorted(
        support_map.keys(),
        key=lambda m: (
            support_map[m].refresh_rate_as_float,
            support_map[m].area,
        ),
    )
    asserts.assert_greater_equal(
        len(sorted_by_resolution),
        3,
        'Display support check failed: expected at least 3 resolutions, but '
        f'found only {len(sorted_by_resolution)} modes in the support map.',
    )

    if resolution_type == ResolutionType.LOWEST:
      target_mode_id = sorted_by_resolution[0]
    elif resolution_type == ResolutionType.MIDDLE:
      target_mode_id = sorted_by_resolution[len(sorted_by_resolution) // 2]
    elif resolution_type == ResolutionType.HIGHEST_RESOLUTION:
      target_mode_id = sorted_by_resolution[-1]
    elif resolution_type == ResolutionType.HIGHEST_REFRESH_RATE:
      target_mode_id = sorted_by_refresh[-1]
    else:
      raise ValueError(f'Unknown resolution type: {resolution_type}')
    return target_mode_id, support_map[target_mode_id]

  def _verify_resolution(
      self,
      display_id: pasit_display.PasitDisplay.DisplayId,
      mode_id: str,
      target_resolution: pasit_display.PasitDisplay.DisplayResolution,
      context: str,
  ) -> None:
    current_mode_id, current_resolution_info = retry.retry(
        lambda: self.display.get_display_resolution(display_id),
        until=lambda info: info[0] == mode_id,
        policy=test_policy.DisplayTestPolicy.DISPLAY_RESOLUTION_CHANGED_RETRY_POLICY,
    )
    if current_mode_id != mode_id:
      logging.error(
          'Resolution mismatch for display %r. '
          'Expected mode ID %s and resolution: %s. '
          'Actual mode ID: %s and resolution: %s',
          display_id,
          mode_id,
          target_resolution,
          current_mode_id,
          current_resolution_info,
      )
      asserts.fail(
          'Display resolution does not match the expected resolution:'
          f' {context}.'
      )
    logging.info(
        'Display %r resolution is as expected %s.', display_id, context
    )

  def _restore_initial_resolutions(
      self,
      initial_resolutions: dict[
          pasit_display.PasitDisplay.DisplayId,
          tuple[str, pasit_display.PasitDisplay.DisplayResolution],
      ],
      id_map: dict[
          pasit_display.PasitDisplay.DisplayId,
          pasit_display.PasitDisplay.DisplayId,
      ] = None,
  ) -> None:
    for original_id, (mode_id, res) in initial_resolutions.items():
      active_id = (
          id_map.get(original_id, original_id) if id_map else original_id
      )
      logging.info(
          'Restoring display %r to mode %s (%s)',
          active_id,
          mode_id,
          res,
      )
      self.display.set_display_resolution(mode_id, active_id)

  def _verify_persisted_resolutions_and_map_ids(
      self,
      current_display_ids: list[pasit_display.PasitDisplay.DisplayId],
      original_display_ids: list[pasit_display.PasitDisplay.DisplayId],
      expected_modes: dict[
          pasit_display.PasitDisplay.DisplayId,
          tuple[str, pasit_display.PasitDisplay.DisplayResolution],
      ],
      action_context: str,
  ) -> dict[
      pasit_display.PasitDisplay.DisplayId,
      pasit_display.PasitDisplay.DisplayId,
  ]:
    """Maps original to current display IDs and verifies resolution persistence."""
    original_to_current_id_map = {}
    for current_id in current_display_ids:
      original_id = next(
          (
              orig
              for orig in original_display_ids
              if current_id.is_same_physical_display(orig)
          ),
          None,
      )
      asserts.assert_is_not_none(
          original_id,
          f'Failed to find match for physical display {current_id} '
          f'{action_context}',
      )
      original_to_current_id_map[original_id] = current_id

      mode_id, target_res = expected_modes[original_id]
      logging.info(
          'Verifying display %r holds target resolution %s',
          current_id,
          target_res,
      )
      self._verify_resolution(
          current_id,
          mode_id,
          target_res,
          action_context,
      )

    return original_to_current_id_map

  def _set_and_verify_resolution(
      self,
      display_id: pasit_display.PasitDisplay.DisplayId,
      mode_id: str,
      target_res: pasit_display.PasitDisplay.DisplayResolution,
      action_context: str,
  ) -> None:
    """Sets the display resolution and logs the transition."""
    logging.info('Setting display %r to target: %s', display_id, target_res)
    self.display.set_display_resolution(mode_id, display_id)
    logging.info('Display %r set to: %s', display_id, target_res)
    self._verify_resolution(
        display_id,
        mode_id,
        target_res,
        action_context,
    )


if __name__ == '__main__':
  test_runner.main()
