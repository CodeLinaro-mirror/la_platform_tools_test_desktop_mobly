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

"""Tag decorators for PASIT tests."""

from typing import Any, Callable
from lib.utils import functools


def unstable(
    bug: str, test_regex: str | None = None
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
  """Shortcut decorator to tag a test variant or method as unstable, used for filtering tests at runtime.

  Usage:
      # Tag a single test case
      @pasit_tags.unstable(bug='b/12345')
      def test_method(self):
          pass

      # Tag specific variants matching a regex (e.g., all dock variants)
      @pasit_tags.unstable(bug='b/12345', test_regex=r'_dock$')
      @functools.with_dimensions(dock=1, dockless=2)
      def test_dimension_method(self, connection):
          pass

  Args:
      bug: The bug ID associated with the instability.
      test_regex: Optional regex to match against test variant names. Only
        supported on template methods used with @with_variants or
        @with_dimensions. Cannot be used on class-level tags or single test
        methods.

  Returns:
      A decorator function that attaches unstable tags to the method.
  """
  return functools.tag('unstable', bug=bug, test_regex=test_regex)


def disabled(
    bug: str, test_regex: str | None = None
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
  """Shortcut decorator to disable a test variant or method, used for filtering tests at runtime.

  Usage:
      # Tag a single test case
      @pasit_tags.disabled(bug='b/12345')
      def test_method(self):
          pass

      # Tag specific variants matching a regex (e.g., all dock variants)
      @pasit_tags.disabled(bug='b/12345', test_regex=r'_dock$')
      @functools.with_dimensions(dock=1, dockless=2)
      def test_dimension_method(self, connection):
          pass

  Args:
      bug: The bug ID associated with the instability.
      test_regex: Optional regex to match against test variant names. Only
        supported on template methods used with @with_variants or
        @with_dimensions. Cannot be used on class-level tags or single test
        methods.

  Returns:
      A decorator function that attaches disabled tags to the method.
  """
  return functools.tag('disabled', bug=bug, test_regex=test_regex)
