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

import unittest
from unittest import mock

from chromiumos.test.lab.api import pasit_host_pb2
from chromiumos.test.lab.api.passport import switch_service_pb2
from lib.pasit.passport import ip_power
from lib.pasit.passport import passport_host

_TEST_TOPOLOGY = {
    'hostname': 'localhost:1234',
    'devices': [
        {'id': 'dut', 'type': 'DUT'},
        {
            'id': 'dock',
            'type': 'DOCKING_STATION',
            'rpm': {
                'present': True,
                'type': 'RPM_TYPE_IP9850',
                'power_unit_hostname': {'address': 'rpm-host', 'port': 80},
                'power_unit_outlet': '1',
            },
        },
        {'id': 'monitor', 'type': 'MONITOR'},
        {'id': 'switch', 'type': 'SWITCH_FIXTURE'},
    ],
    'connections': [
        {
            'parent_id': 'dut',
            'child_id': 'switch',
        },
        {
            'parent_id': 'switch',
            'child_id': 'dock',
        },
        {
            'parent_id': 'dock',
            'child_id': 'monitor',
        },
    ],
}


class PassportHostIPPowerTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    self.mock_switch_client = mock.Mock()
    self.mock_ip_power_client = mock.Mock()

    get_switches_response = switch_service_pb2.GetSwitchesResponse(
        switches=[
            switch_service_pb2.SwitchFixture(id='switch'),
        ]
    )
    self.mock_switch_client.get_switches.return_value = get_switches_response
    self.mock_ip_power_client.is_online.return_value = True

    patchers = [
        mock.patch(
            'lib.pasit.passport.passport_switch_service_client.PassportSwitchServiceClient',
            return_value=self.mock_switch_client,
        ),
        mock.patch(
            'lib.pasit.passport.ip_9850.IP9850',
            return_value=self.mock_ip_power_client,
        ),
    ]
    for patcher in patchers:
      patcher.start()
      self.addCleanup(patcher.stop)

    config = {'host_topology': _TEST_TOPOLOGY}
    self.host = passport_host.PassportHost(config)

  def test_transition_unknown_to_on(self):
    self.host.activate_device_by_type(
        pasit_host_pb2.PasitHost.Device.Type.MONITOR
    )
    self.mock_ip_power_client.set_ip_power_state.assert_called_once_with(
        ip_power.PowerState.ON
    )

  def test_transition_on_to_on_is_cached(self):
    # Setup: Force state to ON
    self.host.activate_device_by_type(
        pasit_host_pb2.PasitHost.Device.Type.MONITOR
    )
    self.mock_ip_power_client.reset_mock()

    # Action: Set to ON again
    self.host.activate_device_by_type(
        pasit_host_pb2.PasitHost.Device.Type.MONITOR
    )
    self.mock_ip_power_client.set_ip_power_state.assert_not_called()

  def test_transition_on_to_off(self):
    # Setup: Force state to ON
    self.host.activate_device_by_type(
        pasit_host_pb2.PasitHost.Device.Type.MONITOR
    )
    self.mock_ip_power_client.reset_mock()

    # Action: Set to OFF
    self.host.deactivate_device_by_type(
        pasit_host_pb2.PasitHost.Device.Type.MONITOR
    )
    self.mock_ip_power_client.set_ip_power_state.assert_called_once_with(
        ip_power.PowerState.OFF
    )

  def test_transition_off_to_off_is_cached(self):
    # Setup: Force state to OFF (via ON -> OFF)
    self.host.activate_device_by_type(
        pasit_host_pb2.PasitHost.Device.Type.MONITOR
    )
    self.host.deactivate_device_by_type(
        pasit_host_pb2.PasitHost.Device.Type.MONITOR
    )
    self.mock_ip_power_client.reset_mock()

    # Action: Set to OFF again
    self.host.deactivate_device_by_type(
        pasit_host_pb2.PasitHost.Device.Type.MONITOR
    )
    self.mock_ip_power_client.set_ip_power_state.assert_not_called()

  def test_transition_off_to_on(self):
    # Setup: Force state to OFF (via ON -> OFF)
    self.host.activate_device_by_type(
        pasit_host_pb2.PasitHost.Device.Type.MONITOR
    )
    self.host.deactivate_device_by_type(
        pasit_host_pb2.PasitHost.Device.Type.MONITOR
    )
    self.mock_ip_power_client.reset_mock()

    # Action: Set to ON
    self.host.activate_device_by_type(
        pasit_host_pb2.PasitHost.Device.Type.MONITOR
    )
    self.mock_ip_power_client.set_ip_power_state.assert_called_once_with(
        ip_power.PowerState.ON
    )


if __name__ == '__main__':
  unittest.main()
