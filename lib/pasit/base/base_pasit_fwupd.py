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

"""Interface for interacting with fwupd on a device."""

import abc
import dataclasses
import typing


@dataclasses.dataclass(frozen=True)
class FwupdDevice:
  """Represents a device detected by fwupd."""

  name: str
  device_id: str
  guid: list[str] = dataclasses.field(default_factory=list)
  plugin: str = ''
  flags: list[str] = dataclasses.field(default_factory=list)
  vendor: str = ''
  version: str = ''
  parent_device_id: typing.Optional[str] = None
  composite_id: typing.Optional[str] = None
  instance_ids: list[str] = dataclasses.field(default_factory=list)
  protocols: list[str] = dataclasses.field(default_factory=list)
  vendor_ids: list[str] = dataclasses.field(default_factory=list)
  version_format: str = ''
  serial_number: str = ''


class BasePasitFwupd(metaclass=abc.ABCMeta):
  """Interface for interacting with fwupd on a device."""

  def __init__(self, controller: typing.Any):
    self.controller = controller

  @abc.abstractmethod
  def get_devices(self) -> list[FwupdDevice]:
    """Gets the list of devices detected by fwupd.

    Returns:
      A list of FwupdDevice objects.
    """
    raise NotImplementedError
