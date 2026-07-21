# Copyright (C) 2026 The Android Open Source Project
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

"""Tag helper decorators for filtering tests across complex hardware capabilities."""

from collections.abc import Callable
from typing import Any
from lib.utils import functools


def multi_peripheral_dock(
    test_regex: str | None = None,
) -> Callable[
    [Callable[..., Any] | type[Any]],
    Callable[..., Any] | type[Any],
]:
  """Tags test suites evaluating complex multi-peripheral dock configurations."""
  return functools.tag(
      'multi_peripheral_dock', bug='b/529465629', test_regex=test_regex
  )


def usb_check_after_power(
    test_regex: str | None = r'(_off|_reboot|_shutdown)(_|$)',
) -> Callable[
    [Callable[..., Any] | type[Any]],
    Callable[..., Any] | type[Any],
]:
  """Tags test methods verifying external USB peripheral presence right after power state transitions."""
  return functools.tag(
      'usb_check_after_power', bug='b/529465629', test_regex=test_regex
  )


def usb_dock_check_after_power(
    test_regex: str | None = r'(_off|_reboot|_shutdown)_dock$',
) -> Callable[
    [Callable[..., Any] | type[Any]],
    Callable[..., Any] | type[Any],
]:
  """Tags dock-attached test methods evaluating external USB devices across power state transitions."""
  return functools.tag(
      'usb_dock_check_after_power', bug='b/529465629', test_regex=test_regex
  )


def two_displays(
    test_regex: str | None = r'(two_displays|daisy_chain)',
) -> Callable[
    [Callable[..., Any] | type[Any]],
    Callable[..., Any] | type[Any],
]:
  """Tags test methods evaluating two external display configurations."""
  return functools.tag('two_displays', bug='b/529465629', test_regex=test_regex)
