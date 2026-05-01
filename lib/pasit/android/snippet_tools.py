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

"""Utilities for installing and uninstalling snippets on Android devices."""

import os
import sys

from mobly.controllers import android_device
from mobly.controllers.android_device_lib import apk_utils
from snippet_uiautomator import uiautomator


class SnippetTools:
  """Utilities for installing and uninstalling snippets on Android devices.

  Installs and uninstalls mobly bundled snippets and UI Automator as a single
  APK on Android devices.
  """

  SNIPPET_APK_PATH = os.path.join(
      os.path.dirname(os.path.abspath(sys.argv[0])),
      'PasitMergedSnippet.apk',
  )
  SNIPPET_PACKAGE_NAME = 'com.google.android.pasitmergedsnippet'

  def __init__(self, controller: android_device.AndroidDevice):
    self.controller = controller

  def install(self, user_id: int):
    """Installs all required snippets."""
    apk_utils.install(
        device=self.controller,
        apk_path=self.SNIPPET_APK_PATH,
        timeout=30,
        user_id=user_id,
    )

  def uninstall_all(self):
    """Uninstalls all snippets installed with SnippetTools."""
    # TODO: b/498700329 - Clean this up.
    # Keep this to make sure new snippets are installed without any conflicts
    # with old snippets.
    apk_utils.uninstall(self.controller, android_device.MBS_PACKAGE)
    apk_utils.uninstall(self.controller, uiautomator.UIAUTOMATOR_PACKAGE_NAME)
    apk_utils.uninstall(self.controller, self.SNIPPET_PACKAGE_NAME)

  def register(self):
    """Registers the MBS and UI Automator services."""
    snippet = uiautomator.Snippet(
        package_name=self.SNIPPET_PACKAGE_NAME,
        # Access UiAutomator methods via self.dut.ui
        ui_public_service_name='ui',
        # Access MBS/Custom methods via self.dut.mbs
        custom_service_name='mbs',
    )
    snippet.file_path = str(self.SNIPPET_APK_PATH)
    self.controller.services.register(
        uiautomator.ANDROID_SERVICE_NAME,
        uiautomator.UiAutomatorService,
        configs=uiautomator.UiAutomatorConfigs(snippet=snippet),
    )
