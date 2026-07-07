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

"""Base test class for Unigraf UTC274 tests."""

import logging
from chromiumos.test.lab.api import pasit_host_pb2
from google.protobuf import json_format
from lib.pasit.passport import passport_host
from lib.pasit.passport import passport_usb_service_client as usb
from mobly import asserts
from mobly import base_test


class UnigrafBaseTest(base_test.BaseTestClass):
  """Base test class for Unigraf UTC274 continuous testing testbeds.

  Provides setup and teardown for testbeds with multiple UTC274 testers,
  extracting tester topology, creating individual tester services, and closing
  them in teardown_class.
  """

  passport: passport_host.PassportHost
  utc1: usb.PassportUsbServiceClient
  utc2: usb.PassportUsbServiceClient
  utcs: list[usb.PassportUsbServiceClient]
  utc_ids: list[str]
  all_ports: list[int]
  channels: list[
      tuple[
          usb.PassportUsbServiceClient, usb.PassportUsbServiceClient, int, str
      ]
  ]

  def setup_class(self):
    super().setup_class()
    self.passport = self.register_controller(passport_host)[0]

    # Issue get_usb_testers first so the service properly detects all testers.
    reply = self.passport.usb_tester_client.get_usb_testers()
    available_tester_ids = [t.id for t in reply.testers]
    logging.info('USB testers detected by service: %s', available_tester_ids)

    passport_config = self.controller_configs['PassportHost']
    topology_config = passport_config[0].get('host_topology', {})
    topology = json_format.ParseDict(
        topology_config, pasit_host_pb2.PasitHost()
    )

    self.utc_ids = [
        device.id
        for device in topology.devices
        if 'UTC274' in getattr(device, 'model', '') or getattr(device, 'id', '')
    ]
    if len(self.utc_ids) < 2:
      self.utc_ids = available_tester_ids

    asserts.assert_true(
        len(self.utc_ids) >= 2,
        'Expected at least 2 UTC274 testers in topology, found'
        f' {len(self.utc_ids)}: {self.utc_ids}',
    )

    # Create 2 separate tester service clients instead of switching.
    self.utc1 = usb.PassportUsbServiceClient(self.passport.address)
    self.utc2 = usb.PassportUsbServiceClient(self.passport.address)
    self.utcs = [self.utc1, self.utc2]
    # The available ports on UTC274 in 0-indexed terms are 0 and 1.
    self.all_ports = [0, 1]

    # Extract the special electrical testing cable port mapping from topology.
    # In YAML, 1-indexed PORT 1 ('1') maps to 0 and PORT 2 ('2') maps to 1.
    self.channels = []
    for i, utc_id in enumerate(self.utc_ids):
      primary_utc = self.utcs[i]
      counterpart_utc = self.utcs[1 - i]
      port = i  # default: 0 for UTC1, 1 for UTC2
      for conn in topology.connections:
        if conn.parent_id == utc_id and conn.parent_port:
          p = int(conn.parent_port)
          port = p - 1 if p >= 1 else p
          break
      label = f'UTC{i+1}_PORT{port+1}'
      self.channels.append((primary_utc, counterpart_utc, port, label))

    for i, utc in enumerate(self.utcs):
      utc_id = self.utc_ids[i]
      logging.info('Opening UTC %s in setup_class', utc_id)
      try:
        utc.open_usb_tester(utc_id)
      except Exception as e:
        logging.warning(
            'open_usb_tester failed for %s (may already be open): %s',
            utc_id,
            e,
        )
        utc._tester_serial = utc_id.upper()  # pylint: disable=protected-access

  def get_electrical_test_channels(
      self,
  ) -> list[
      tuple[
          usb.PassportUsbServiceClient, usb.PassportUsbServiceClient, int, str
      ]
  ]:
    """Returns (primary_utc, counterpart_utc, active_port, label) for each electrical test channel.

    On Port 1 (index 0), UTC1 is primary (using its electrical cable) and UTC2
    is counterpart.
    On Port 2 (index 1), UTC2 is primary (using its electrical cable) and UTC1
    is counterpart.
    """
    return self.channels

  def teardown_class(self):
    if getattr(self, 'utcs', None):
      for utc in self.utcs:
        try:
          if utc.is_open():
            utc.close_usb_tester()
        except Exception as e:
          logging.warning('Failed to close UTC in teardown_class: %s', e)
    if getattr(self, 'passport', None):
      self.passport.teardown()
    super().teardown_class()
