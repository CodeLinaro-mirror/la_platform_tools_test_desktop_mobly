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

"""UI watcher for PASIT."""

import logging
import threading
from mobly.controllers import android_device


class UIWatcherParams:
  """UI watcher parameters."""

  def __init__(
      self,
      text_pattern_to_match: str,
      text_to_click: str,
  ):
    # sanitize name to be a valid watcher name by removing non-alphanumeric
    # characters and replacing spaces with underscores.
    sanitized_name = "".join(
        c if c.isalnum() else "_" for c in text_pattern_to_match
    ).lower()
    self.watcher_name = f"watcher_{sanitized_name}"
    self.text_pattern_to_match = text_pattern_to_match
    self.text_to_click = text_to_click


class UIWatcher:
  """UI watcher for PASIT."""

  _POLL_INTERVAL_SECONDS = 5

  def __init__(self, controller: android_device.AndroidDevice):
    self.controller = controller
    self.watchers = []
    self._polling_thread = None
    self._stop_event = threading.Event()

  def _has_ui(self) -> bool:
    return hasattr(self.controller, "ui") and self.controller.ui is not None

  def _check_ui(self) -> None:
    if not self._has_ui():
      raise AttributeError(
          "AndroidDevice has no 'ui' attribute (snippet unloaded or device"
          " offline)."
      )

  def _poll_watchers(self) -> None:
    """Polls the UI watchers in a background thread."""
    logging.debug("Starting UI watcher polling thread.")
    while not self._stop_event.is_set():
      try:
        # Calling run() triggers all registered watchers.
        logging.debug("Polling UI watchers...")
        if self._has_ui():
          self.controller.ui.watchers.run()
        else:
          logging.warning(
              "Skipping UI watcher polling: AndroidDevice has no 'ui'"
              " attribute."
          )
      except Exception as e:  # pylint: disable=broad-except
        # Ignore errors during polling to prevent thread from dying.
        logging.debug("Error polling UI watchers: %s", e)
      self._stop_event.wait(self._POLL_INTERVAL_SECONDS)
    logging.debug("Stopped UI watcher polling thread.")

  def add(self, params: UIWatcherParams) -> bool:
    """Adds a watcher to close a window.

    Checks if the window exists and if so closes it. Also adds a watcher to
    close the window if it appears again during the test. This is to prevent the
    window from obscuring the view of UI elements.

    Args:
      params: The UI watcher parameters.

    Returns:
      True if the window was detected and closed, False otherwise.
    """
    self._check_ui()

    if self._polling_thread is None:
      self._stop_event.clear()
      self._polling_thread = threading.Thread(
          target=self._poll_watchers, daemon=True
      )
      self._polling_thread.start()

    window_detected = False
    if self.controller.ui(textMatches=params.text_pattern_to_match).exists:
      self.controller.ui(text=params.text_to_click).click()
      logging.warning(
          "'%s' window detected and closed.", params.text_pattern_to_match
      )
      window_detected = True

    self.controller.ui.watcher(params.watcher_name).when(
        textMatches=params.text_pattern_to_match
    ).click(text=params.text_to_click)
    self.watchers.append(params.watcher_name)
    return window_detected

  def remove_all(self) -> None:
    """Removes all watchers.

    Stops the polling thread and removes all watchers. If any errors occur
    during removal, they are logged and ignored.
    """
    self._stop_event.set()
    if self._polling_thread:
      self._polling_thread.join(timeout=1)
      self._polling_thread = None
    for watcher in self.watchers:
      try:
        self.remove(watcher)
      except Exception as e:  # pylint: disable=broad-except
        # Ignore errors during removal.
        logging.error("Failed to remove watcher %s: %s", watcher, e)
    self.watchers = []

  def remove(self, watcher_name: str) -> bool:
    """Removes the watcher.

    Args:
      watcher_name: The name of the watcher.

    Logs if the watcher was triggered and closed the window.

    Returns:
      True if the watcher was triggered, False otherwise.
    """
    self._check_ui()
    triggered = self.controller.ui.watcher(watcher_name).triggered
    if triggered:
      logging.warning(
          "Watcher %s triggered and closed the window.", watcher_name
      )
    self.controller.ui.watcher(watcher_name).remove()
    return triggered

  def is_triggered(self, watcher_name: str) -> bool:
    """Returns True if the watcher was triggered.

    Args:
      watcher_name: The name of the watcher.

    Returns:
      True if the watcher was triggered, False otherwise.
    """
    self._check_ui()
    return self.controller.ui.watcher(watcher_name).triggered

  def reset(self) -> None:
    """Resets all watchers.

    This will clear the triggered state of all watchers.
    """
    self._check_ui()
    self.controller.ui.watchers.reset()
