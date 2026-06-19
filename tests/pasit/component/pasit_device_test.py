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

"""A test that exercises PASIT Device component tests."""

import logging

from lib.pasit import pasit_device
from lib.utils import functools
from mobly import asserts
from mobly import base_test
from mobly import test_runner


@functools.generate_tests
class PasitDeviceTest(base_test.BaseTestClass):

  dut: pasit_device.PasitDevice

  def setup_class(self):
    self.dut = pasit_device.create(self)

  def teardown_class(self):
    try:
      if hasattr(self, 'dut'):
        self.dut.cleanup()
    finally:
      super().teardown_class()

  def teardown_test(self):
    if self.dut.power_on_if_offline():
      logging.error('DUT was offline after test.')
    if not self.dut.is_powered():
      logging.error('DUT is not powered after test, powering via servo.')
      self.dut.enable_servo_power()
    self.dut.user_tools.login()

  def test_shell(self):
    self.dut.shell(['echo', 'Hello', 'World!'])

  def test_reboot(self):
    logging.info('Rebooting device...')
    self.dut.reboot()

  def test_cold_reset(self):
    logging.info('Cold resetting device...')
    self.dut.cold_reset()

  @functools.with_variants(
      with_login=(True,),
      without_login=(False,),
  )
  def test_power_on_off_via_servo(self, login: bool):
    asserts.skip_if(
        not self.dut.is_servo_configured(), 'Servo is not configured.'
    )
    logging.info('Powering off device...')
    self.dut.power_off()
    logging.info('Powering on device...')
    self.dut.power_on(login=login)
    if login:
      asserts.assert_equal(
          self.dut.user_tools.session_status(),
          pasit_device.SessionStatus.LOGGED_IN,
      )
    else:
      asserts.assert_equal(
          self.dut.user_tools.session_status(),
          pasit_device.SessionStatus.LOGGED_OUT,
      )
      self.dut.user_tools.login()

  def test_suspend(self):
    asserts.skip_if(
        not self.dut.is_servo_configured(), 'Servo is not configured.'
    )
    logging.info('Suspending device...')
    self.dut.suspend()
    logging.info('Resuming device...')
    self.dut.wakeup()

  def test_wakeup_routine_only(self):
    """Tests that the device wake up can be called while the device is awake."""
    asserts.skip_if(
        not self.dut.is_servo_configured(), 'Servo is not configured.'
    )
    logging.info('Waking up device...')
    self.dut.wakeup(wakeup_routine_only=True)

  def test_disable_enable_servo_power(self):
    asserts.skip_if(
        not self.dut.is_servo_configured(), 'Servo is not configured.'
    )

    asserts.assert_true(self.dut.is_powered(), 'Device is not powered.')
    logging.info('Disabling Servo power...')
    self.dut.disable_servo_power()

    logging.info('Checking if device is powered...')
    asserts.assert_false(self.dut.is_powered(), 'Device is still powered.')
    logging.info('Enabling Servo power...')
    self.dut.enable_servo_power()

    logging.info('Checking if device is powered...')
    asserts.assert_true(self.dut.is_powered(), 'Device is not powered.')

  def test_power_on_if_offline(self):
    asserts.skip_if(
        not self.dut.is_servo_configured(), 'Servo is not configured.'
    )
    logging.info('Powering off device...')
    self.dut.power_off()
    logging.info('Checking if device is offline...')
    asserts.assert_true(self.dut.is_device_offline(), 'Device is not offline.')
    logging.info('Powering on if offline...')
    asserts.assert_true(
        self.dut.power_on_if_offline(), 'Device was not offline.'
    )
    logging.info('Checking if device is online...')
    asserts.assert_true(self.dut.is_device_online(), 'Device is not online.')

  def test_set_lid_closed_open(self):
    asserts.skip_if(
        not self.dut.is_servo_configured(), 'Servo is not configured.'
    )
    logging.info('Setting lid closed...')
    self.dut.set_lid_closed()
    # expect device to be offline after setting lid closed
    # note, that this may change in the future
    self.dut.wait_for_device_offline()

    logging.info('Setting lid open...')
    self.dut.set_lid_open()
    # make sure device is online after setting lid open
    self.dut.wait_for_device_online()

  def test_lock_unlock(self):
    asserts.assert_equal(
        self.dut.user_tools.session_status(),
        pasit_device.SessionStatus.LOGGED_IN,
    )
    self.dut.user_tools.lock()
    asserts.assert_equal(
        self.dut.user_tools.session_status(),
        pasit_device.SessionStatus.LOCKED,
    )
    self.dut.user_tools.unlock()
    asserts.assert_equal(
        self.dut.user_tools.session_status(),
        pasit_device.SessionStatus.LOGGED_IN,
    )

  def test_guest_mode(self):
    asserts.assert_equal(
        self.dut.user_tools.session_status(),
        pasit_device.SessionStatus.LOGGED_IN,
    )
    self.dut.user_tools.guest_mode()
    asserts.assert_equal(
        self.dut.user_tools.session_status(),
        pasit_device.SessionStatus.GUEST,
    )
    self.dut.user_tools.logout()
    asserts.assert_equal(
        self.dut.user_tools.session_status(),
        pasit_device.SessionStatus.LOGGED_OUT,
    )

  @functools.with_variants(
      settings=(pasit_device.UIApplication.SETTINGS,),
      files=(pasit_device.UIApplication.FILES,),
  )
  def test_launch_app(self, app: pasit_device.UIApplication):
    logging.info('Launching app...')
    self.dut.ui_tools.launch_app(app)
    asserts.assert_true(
        self.dut.ui_tools.wait_app_open(app), 'App did not open.'
    )
    logging.info('Capturing screenshots after launching app...')
    self.dut.capture_screenshots(
        self.current_test_info.output_path, f'test_launch_app_{str(app)}'
    )
    logging.info('Stopping app...')
    self.dut.ui_tools.stop_app(app)
    asserts.assert_true(
        self.dut.ui_tools.wait_app_close(app), 'App did not close.'
    )

  def test_enable_disable_tablet_mode(self):
    """Verifies hardware-to-software sync when toggling tablet mode."""
    asserts.skip_if(
        self.dut.get_form_factor() == pasit_device.FormFactor.CLAMSHELL,
        'DUT is not a convertible.',
    )
    asserts.skip_if(
        not self.dut.is_servo_configured(), 'Servo is not configured.'
    )

    logging.info('Enabling Tablet Mode via Servo..')
    self.dut.set_tablet_mode(enabled=True)

    asserts.assert_equal(
        pasit_device.DeviceState.TABLET,
        self.dut.get_device_state(),
        'OS state did not transition to TABLET.',
    )

    logging.info('Disabling Tablet Mode via Servo...')
    self.dut.set_tablet_mode(enabled=False)

    asserts.assert_not_equal(
        pasit_device.DeviceState.TABLET,
        self.dut.get_device_state(),
        'OS state did not transition out of TABLET mode.',
    )


if __name__ == '__main__':
  test_runner.main()
