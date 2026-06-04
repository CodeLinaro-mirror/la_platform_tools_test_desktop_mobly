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

"""IGT Connectivity Test Suite."""

from mobly import test_runner
from pasit.display.videotester.wrapped_tests import igt_base


class TestIgtConnectivityUcd(igt_base.IgtTestBase):
  igt_modules_map = {
      'IgtKmsDisplayModesTestCases': 'kms_display_modes',
      'IgtKmsSetmodeTestCases': 'kms_setmode',
      'IgtKmsVBlankTestCases': 'kms_vblank',
      'IgtKmsTiledDisplayTestCases': 'kms_tiled_display',
      'IgtKmsBwTestCases': 'kms_bw',
      'IgtKmsVrrTestCases': 'kms_vrr',
      'IgtKmsContentProtectionTestCases': 'kms_content_protection',
  }


if __name__ == '__main__':
  test_runner.main()
