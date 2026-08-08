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

"""Helper class for mapping displays to cameras."""

import difflib
import logging

from chromiumos.test.lab.api import pasit_host_pb2
from lib.pasit import color_capturer
from lib.pasit import display_painter
from lib.pasit import pasit_display
from lib.pasit.passport import passport_host
from lib.utils import image

# Persistent caching mechanism implemented at the Python module level.
# Since Python modules are loaded once per interpreter session, this dictionary
# acts as a shared, suite-wide cache across multiple test classes and instances
# of DisplayCameraMapper running sequentially in the same test execution.
_display_to_camera_cache: dict[str, str] = {}


def _get_stable_key(
    display_id: pasit_display.PasitDisplay.DisplayId,
    all_display_ids: list[pasit_display.PasitDisplay.DisplayId],
) -> str:
  """Returns a stable string key for a DisplayId.

  Prioritizes the human_readable_id (e.g., 'DELL P2725DE') as it survives
  hotplug events reliably. If multiple active displays share the identical
  human_readable_id, we disambiguate by appending the hardware unique_id.

  Args:
    display_id: The DisplayId to get the stable key for.
    all_display_ids: List of all currently active DisplayIds context.
  """
  hr_id = getattr(display_id, 'human_readable_id', '')
  if hr_id:
    # Check if human_readable_id is unique among the active displays
    duplicates = [
        d
        for d in all_display_ids
        if getattr(d, 'human_readable_id', '') == hr_id
    ]
    if len(duplicates) > 1:
      # Ambiguous duplicate displays: fallback to appending unique_id
      uid = getattr(display_id, 'unique_id', display_id.id)
      return f'{hr_id}_{uid}'
    return hr_id

  if hasattr(display_id, 'unique_id'):
    return display_id.unique_id
  return display_id.id


def _get_cached_camera(
    display_id: pasit_display.PasitDisplay.DisplayId,
    all_display_ids: list[pasit_display.PasitDisplay.DisplayId],
) -> str | None:
  """Checks the cache for the given display mapping."""
  key = _get_stable_key(display_id, all_display_ids)
  return _display_to_camera_cache.get(key)


def _cache_camera(
    display_id: pasit_display.PasitDisplay.DisplayId,
    camera_id: str,
    all_display_ids: list[pasit_display.PasitDisplay.DisplayId],
):
  """Caches the display to camera mapping."""
  key = _get_stable_key(display_id, all_display_ids)
  _display_to_camera_cache[key] = camera_id


class UnexpectedDisplayCountError(Exception):
  """Error when the number of displays detected is unexpected."""


class MapDisplaysToCamerasError(Exception):
  """Error when mapping displays to cameras fails."""


class DisplayCameraMapper:
  """Helper class for mapping displays to cameras.

  Attributes:
    passport: The passport host to use for the display tools.
    display: The display to use for the display tools.
    painter: The painter to use for the display tools.
    log_path: The log path to use for the display tools.
  """

  DISPLAY_TOPOLOGY_TAGS = [
      'DISPLAY_TOPOLOGY',
      'DISPLAY_TOPOLOGY_WITH_EDID',
  ]

  _COLORS = [
      image.NamedColor.RED,
      image.NamedColor.GREEN,
      image.NamedColor.BLUE,
  ]

  passport: passport_host.PassportHost
  display: pasit_display.PasitDisplay
  painter: display_painter.DisplayPainter
  log_path: str

  def __init__(
      self,
      passport: passport_host.PassportHost,
      display: pasit_display.PasitDisplay,
      painter: display_painter.DisplayPainter,
      log_path: str,
  ):
    """Initializes the display tools.

    Args:
      passport: The passport host to use for the display tools.
      display: The display to use for the display tools.
      painter: The painter to use for the display tools.
      log_path: The log path to use for the display tools.
    """
    self.passport = passport
    self.display = display
    self.painter = painter
    self.log_path = log_path

  def _get_fixed_mapping(
      self, display_ids: list[pasit_display.PasitDisplay.DisplayId]
  ) -> dict[pasit_display.PasitDisplay.DisplayId, str]:
    """Retrieves fixed display-to-camera mappings from the static topology.

    DUT devices map to the internal screen.
    MONITOR devices map to external screens via fuzzy matching on model
    strings using difflib.get_close_matches.

    Args:
      display_ids: List of DisplayIds to check for fixed mapping.

    Returns:
      A dictionary mapping DisplayId to camera ID strings.
    """
    fixed_mapping = {}
    observing_cameras = self.passport.get_observing_cameras()
    if not observing_cameras:
      return fixed_mapping

    monitor_models = {}
    duplicate_models = set()

    for device_id, camera_id in observing_cameras.items():
      self._process_observing_camera(
          device_id, camera_id, monitor_models, duplicate_models
      )

    for display_id in display_ids:
      hr_id = getattr(display_id, 'human_readable_id', '')
      if hr_id and monitor_models:
        norm_hr_id = hr_id.lower()
        matches = difflib.get_close_matches(
            norm_hr_id, monitor_models.keys(), n=1, cutoff=0.8
        )
        if matches:
          matched_model = matches[0]
          camera_id = monitor_models[matched_model]
          fixed_mapping[display_id] = camera_id
          logging.info(
              'Fixed mapping: display %r matched topology model %s ->'
              ' camera %s',
              display_id,
              matched_model,
              camera_id,
          )
    return fixed_mapping

  def _process_observing_camera(
      self,
      device_id: str,
      camera_id: str,
      monitor_models: dict[str, str],
      duplicate_models: set[str],
  ):
    """Processes a single observing camera and updates monitor models.

    Args:
      device_id: The ID of the device being observed.
      camera_id: The camera ID observing the device.
      monitor_models: Dictionary to store the mapping of model to camera_id.
      duplicate_models: Set of duplicate model strings observed so far.
    """
    device = self.passport.get_device_by_id(device_id)
    logging.debug(
        'Topology device inspect: id=%s, type=%s (type_str=%r), model=%s,'
        ' camera=%s',
        device.id,
        device.type,
        str(device.type),
        device.model,
        camera_id,
    )

    if device.type == pasit_host_pb2.PasitHost.Device.Type.DUT:
      models = ['Built-in Screen', 'Internal Display']
    elif device.type == pasit_host_pb2.PasitHost.Device.Type.MONITOR:
      if not device.model:
        raise ValueError(
            f'Monitor device {device.id} has observing camera {camera_id} '
            'but has no model name'
        )
      models = [device.model]
    else:
      raise ValueError(
          f'Device {device.id} has observing camera {camera_id} but is '
          f'neither DUT nor MONITOR (type: {device.type})'
      )

    for model in models:
      norm_model = model.lower()
      if norm_model in duplicate_models:
        continue
      if norm_model in monitor_models:
        duplicate_models.add(norm_model)
        del monitor_models[norm_model]
        logging.info(
            'Duplicate display model detected in topology: %s (%s). '
            'Excluding from fixed mapping.',
            norm_model,
            model,
        )
      else:
        monitor_models[norm_model] = camera_id

  def map_displays_to_cameras(
      self,
      display_ids: list[pasit_display.PasitDisplay.DisplayId] | None = None,
  ) -> dict[pasit_display.PasitDisplay.DisplayId, str]:
    """Maps the displays to cameras.

    This will first check the fixed mapping declared in the testbed topology,
    then check the persistent module-level cache. If any display remains
    unmapped, it falls back to the runtime color-matching algorithm to resolve
    all displays, and updates the cache.

    Args:
      display_ids: Optional list of display ids to be mapped to camera.

    Returns:
      A dictionary of display ID to camera ID.

    Raises:
      MapDisplaysToCamerasError: If mapping fails.
    """
    logging.info('Mapping displays to cameras')
    display_ids = (
        self.display.get_display_ids() if display_ids is None else display_ids
    )

    resolved_mapping = {}
    unmapped_display_ids = []

    # 1. Query fixed mapping from topology
    fixed_mapping = self._get_fixed_mapping(display_ids)
    for display_id, camera_id in fixed_mapping.items():
      resolved_mapping[display_id] = camera_id
      # Update cache with fixed mapping to speed up future lookups
      _cache_camera(display_id, camera_id, display_ids)

    # 2. Query module cache for remaining unmapped displays
    for display_id in display_ids:
      if display_id in resolved_mapping:
        continue
      cached_camera = _get_cached_camera(display_id, display_ids)
      if cached_camera:
        resolved_mapping[display_id] = cached_camera
        logging.info(
            'Cached mapping: display %r -> camera %s',
            display_id,
            cached_camera,
        )
      else:
        unmapped_display_ids.append(display_id)

    if not unmapped_display_ids:
      logging.info(
          'All displays resolved from topology/cache: %s', resolved_mapping
      )
      return resolved_mapping

    logging.info(
        'Missing mappings for displays: %s. Running fallback runtime mapping.',
        unmapped_display_ids,
    )

    # Fallback: run full runtime matching
    runtime_mapping = self._run_runtime_color_mapping(display_ids)

    # Update module-level cache with results
    for display_id, camera_id in runtime_mapping.items():
      _cache_camera(display_id, camera_id, display_ids)

    return runtime_mapping

  def _run_runtime_color_mapping(
      self, display_ids: list[pasit_display.PasitDisplay.DisplayId]
  ) -> dict[pasit_display.PasitDisplay.DisplayId, str]:
    """Original color-matching runtime mapping algorithm."""
    display_id_to_color = self._open_rgb_images_on_displays(display_ids)
    mapping_result = {}
    unmapped_cameras_to_color = {}

    for camera_id in self.passport.get_cameras():
      display_id, last_color = self._try_match_display_to_camera(
          camera_id, display_id_to_color
      )

      if not display_id:
        logging.warning(
            'Camera %s did not match any display. Skipping.', camera_id
        )
        unmapped_cameras_to_color[camera_id] = last_color
        continue

      if display_id in mapping_result:
        logging.warning(
            'Camera %s matched display %r, but it is already mapped to'
            ' camera id %s',
            camera_id,
            display_id,
            mapping_result[display_id],
        )
        continue

      logging.info(
          'Camera %s matched display %r with color %s',
          camera_id,
          display_id,
          display_id_to_color[display_id].name,
      )
      mapping_result[display_id] = camera_id

    self.painter.clean_color_on_display()

    if len(mapping_result) != len(display_id_to_color):
      error_message = self._create_map_displays_error_message(
          display_id_to_color, mapping_result, unmapped_cameras_to_color
      )
      raise MapDisplaysToCamerasError(error_message)

    logging.debug('Runtime mapping result: %s', mapping_result)
    return mapping_result

  def _create_map_displays_error_message(
      self,
      display_id_to_color: dict[
          pasit_display.PasitDisplay.DisplayId, image.NamedColor
      ],
      mapping_result: dict[pasit_display.PasitDisplay.DisplayId, str],
      unmapped_cameras_to_color: dict[str, image.NamedColor | None],
  ) -> str:
    """Creates an error message for when mapping displays to cameras fails."""
    unmapped_displays = [
        display
        for display in display_id_to_color
        if display not in mapping_result
    ]
    logging.warning('Displays %r did not match any camera.', unmapped_displays)

    unmapped_displays_str = ', '.join(
        [f'"{display!r}"' for display in unmapped_displays]
    )

    unmapped_cameras_str_parts = []
    for camera, color in unmapped_cameras_to_color.items():
      color_name = color.name.title() if color else 'no color'
      unmapped_cameras_str_parts.append(f'{camera} matched {color_name}')
    unmapped_cameras_str = ', '.join(unmapped_cameras_str_parts)

    error_message = f'No camera mapped to display {unmapped_displays_str}'
    if unmapped_cameras_str:
      error_message += f', camera(s) matched no display: {unmapped_cameras_str}'
    return error_message

  def get_display_testing_camera_id(
      self, display_id: pasit_display.PasitDisplay.DisplayId
  ) -> str:
    """Returns an ID for the camera that is pointed at the given display.

    Perform the mapping of displays to cameras. Any color displayed before
    calling this function will be overwritten.

    Args:
      display_id: The display ID to get the camera ID for.

    Raises:
      ValueError: If the display ID is not valid.

    Returns:
      The camera ID for the given display ID.
    """
    display_id_to_camera_id = self.map_displays_to_cameras()
    if display_id not in display_id_to_camera_id:
      raise ValueError(f'Display ID {display_id} is not valid.')
    return display_id_to_camera_id[display_id]

  def try_match_color(
      self,
      camera_id: str,
      color: image.NamedColor,
      camera_capture_prefix: str = '',
  ) -> bool:
    """Returns the color captured from the camera.

    Args:
      camera_id: The camera ID to get the color from.
      color: The color to match.
      camera_capture_prefix: The prefix to use for the camera capture. The
        capture will be saved as
        {log_path}/{timestamp}_{camera_capture_prefix}{camera_id}_{exposure_time_us}.

    Returns:
      True if the color is matched, False otherwise.
    """

    # return the first matched color that is not None, or None if no color is
    # matched.
    last_matched_color = None
    for matched_color in self._get_color_iterator(
        camera_id, camera_capture_prefix
    ):
      if matched_color and matched_color == color:
        return True
      last_matched_color = matched_color
    logging.info(
        'Camera %s did not match color %s. Last matched color: %s',
        camera_id,
        color.name,
        last_matched_color,
    )
    return False

  def _open_rgb_images_on_displays(
      self, display_ids: list[pasit_display.PasitDisplay.DisplayId]
  ) -> dict[pasit_display.PasitDisplay.DisplayId, image.NamedColor]:
    """Opens RGB images on the displays.

    Args:
      display_ids: List of display IDs where RGB images will be opened.

    Returns:
      A dictionary of display ID to color.

    Raises:
      UnexpectedDisplayCountError: If there are too many displays detected.
    """
    if len(display_ids) > len(self._COLORS):
      raise UnexpectedDisplayCountError(
          'Too many displays detected. Expected at most'
          f' {len(self._COLORS)} displays, but got {len(display_ids)}.'
      )

    display_id_to_color = dict(zip(display_ids, self._COLORS))
    for display_id, color in display_id_to_color.items():
      self.painter.show_color_on_display(color.value, display_id)
    return display_id_to_color

  def _try_match_display_to_camera(
      self,
      camera_id: str,
      display_id_to_color: dict[
          pasit_display.PasitDisplay.DisplayId, image.NamedColor
      ],
  ) -> tuple[
      pasit_display.PasitDisplay.DisplayId | None, image.NamedColor | None
  ]:
    """Tries to map a display to a camera.

    Matches the color displayed on the display to the color captured from the
    camera using HSV analysis:
    - iterates through the exposure times using binary search,
    - for each exposure time, captures an image from the camera,
    - and uses the data from the passport HSV analysis to find a matched color,
    - then finds a display that rendered the matched color.

    Args:
      camera_id: The camera ID to use for the mapping.
      display_id_to_color: A dictionary of display ID to color rendered on this
        display.

    Returns:
      A tuple of the display ID that matched the camera and the matched color.
      If mapping fails returns (None, last_matched_color).
    """

    # return the first matched display, or None if no display is matched.
    last_matched_color = None
    for matched_color in self._get_color_iterator(
        camera_id, 'match_display_to_camera'
    ):
      last_matched_color = matched_color
      matched_display_id = self._get_matched_display_id(
          matched_color, display_id_to_color
      )
      if matched_display_id:
        return matched_display_id, matched_color
    return None, last_matched_color

  def _get_color_iterator(
      self,
      camera_id: str,
      camera_capture_prefix: str = '',
  ) -> color_capturer.MatchedColorIterator:
    """Returns an iterator for the color captured from the camera.

    Iterates through the exposure times using binary search, for each exposure
    time, captures an image from the camera, and uses the data from the passport
    HSV analysis to find a matched color. Yields image.NamedColor.

    Args:
      camera_id: The unique ID of the camera to get the color from.
      camera_capture_prefix: The prefix to use for the camera capture filename.
    """
    return color_capturer.MatchedColorIterator(
        self.passport,
        camera_id,
        self.log_path,
        min_exposure=0,
        max_exposure=50000,
        camera_capture_prefix=camera_capture_prefix,
    )

  def _get_matched_display_id(
      self,
      matched_color: image.NamedColor | None,
      display_id_to_color: dict[
          pasit_display.PasitDisplay.DisplayId, image.NamedColor
      ],
  ) -> pasit_display.PasitDisplay.DisplayId | None:
    """Returns the display ID that matches the color captured from the camera.

    Args:
      matched_color: The color captured from the camera.
      display_id_to_color: A dictionary of display ID to the color that is
        displayed on the display.

    Returns:
      The display ID that matches the color captured from the camera, or None if
      no display matches the color.
    """
    if matched_color is None:
      return None

    matched_display_ids = [
        display_id
        for display_id, color in display_id_to_color.items()
        if color == matched_color
    ]

    if len(matched_display_ids) > 1:
      logging.debug(
          'Camera matched color %s but multiple displays matched it: %s.',
          matched_color.name,
          matched_display_ids,
      )
      return None

    if not matched_display_ids:
      logging.debug(
          'Camera matched color %s but no display matched it.',
          matched_color.name,
      )
      return None

    matched_display_id = matched_display_ids[0]
    logging.debug(
        'Camera captured color %s that matched display %s.',
        matched_color.name,
        matched_display_id,
    )
    return matched_display_id
