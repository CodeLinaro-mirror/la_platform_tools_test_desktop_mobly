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

"""Additional functionality for Android device used in typec tests."""

import logging
import threading

from lib.utils import retry
from mobly.controllers import android_device
from mobly.controllers.android_device_lib import adb


class TypecAndroidDeviceError(Exception):
  """Error when performing an action on a typec android device."""


class TypecAndroidDevice:
  """Wrapper for Android device for typec tests."""

  BOOT_COMPLETION_TIMEOUT_SECONDS = 3 * 60
  OFFLINE_TIMEOUT_SECONDS = 5

  DEFAULT_RETRY_INTERVAL_SECONDS = 2
  DEFAULT_MAX_RETRIES_OFFLINE = 10
  # add 10 seconds to the total sleep time to account for the time it takes
  # for the device to go to sleep and some overhead
  MIN_SLEEP_TIMER_SECONDS = (
      DEFAULT_RETRY_INTERVAL_SECONDS * DEFAULT_MAX_RETRIES_OFFLINE + 10
  )

  def __init__(self, an_dev: android_device.AndroidDevice) -> None:
    self.controller = an_dev

  def _adb_shell_as_user(self, user_id: int | str, cmd: list[str]) -> bytes:
    """Runs adb as the specified user.

    Args:
      user_id: User ID or name.
      cmd: List of command arguments.

    Returns:
      Output of the adb shell command as bytes.
    """
    return self.controller.adb.shell(
        ['su', f'{user_id}'] + cmd,
    )

  def _set_wakeup_timeout(self, wakeup_timeout_seconds: int) -> None:
    """Sets the wakeup timeout for the device.

    Args:
      wakeup_timeout_seconds: Timeout duration in seconds.
    """
    self._adb_shell_as_user(
        # this command must be run as non-root user or it will fail so run
        # as user "shell", shell is the default user when running adb commands
        # when not using adb root
        'shell',
        [
            'cmd',
            'power',
            'wakeup',
            str(wakeup_timeout_seconds * 1000),  # wakeup expects milliseconds
            '--restore-wakelocks',
        ],
    )

  def reboot(self) -> None:
    """Reboots the device and disables sleep capability."""
    self.controller.reboot()
    self.disable_sleep_capability()

  def suspend_with_wakeup_timer(self, wakeup_timeout_seconds: int) -> None:
    """Suspends the device with a wakeup timer. This is a blocking call.

    Args:
      wakeup_timeout_seconds: The wakeup timeout in seconds. Must be greater
        than the minimum sleep timer of MIN_SLEEP_TIMER_SECONDS.
    """
    wakeup_timer = self.begin_suspend_with_wakeup_timer(wakeup_timeout_seconds)
    wakeup_timer.join()
    self.end_suspend()

  def begin_suspend_with_wakeup_timer(
      self, wakeup_timeout_seconds: int
  ) -> threading.Timer:
    """Begins suspending the device with a wakeup timer. Non-blocking.

    This function initiates the suspend process and returns immediately
    after the device is offline. The caller is responsible for waiting for
    the device to resume and calling end_suspend after wakeup.

    Args:
      wakeup_timeout_seconds: The wakeup timeout in seconds. Must be greater
        than the minimum sleep timer of MIN_SLEEP_TIMER_SECONDS.

    Returns:
      A threading.Timer object that will fire when the wakeup timeout expires.
    """
    if wakeup_timeout_seconds < self.MIN_SLEEP_TIMER_SECONDS:
      raise ValueError(
          f'Wakeup timeout {wakeup_timeout_seconds} is less than the minimum'
          f' sleep timer {self.MIN_SLEEP_TIMER_SECONDS}.'
      )
    self._stop_services()
    self._set_wakeup_timeout(wakeup_timeout_seconds)
    wakeup_timer = threading.Timer(wakeup_timeout_seconds, lambda: None)
    wakeup_timer.start()
    self._suspend()
    return wakeup_timer

  def end_suspend(self) -> None:
    """Waits for the device to complete boot and restarts services."""
    self.controller.wait_for_boot_completion(
        timeout=self.BOOT_COMPLETION_TIMEOUT_SECONDS
    )
    logging.debug('Starting services...')
    self.controller.services.start_all()
    self._adb_shell_as_user(
        'shell', ['cmd', 'power', 'wakeup', '--restore-wakelocks']
    )
    self.disable_sleep_capability()

  def suspend(self) -> None:
    """Stops services and suspends the device."""
    self._stop_services()
    self._suspend()

  def wait_for_device_online(
      self,
      interval: int = DEFAULT_RETRY_INTERVAL_SECONDS,
      max_retries: int = 30,
  ) -> bool:
    """Waits for the device to be online.

    Args:
      interval: The interval between retries.
      max_retries: The maximum number of retries.

    Returns:
      True if the device is online, False if the device is offline.
    """
    return retry.retry(
        lambda: self.is_device_online(self.OFFLINE_TIMEOUT_SECONDS),
        until=lambda is_online: is_online,
        policy=retry.RetryPolicy(max_tries=max_retries, delay_seconds=interval),
    )

  def is_device_online(self, timeout: int) -> bool:
    """Checks if the device is online via adb.

    Args:
      timeout: Timeout in seconds for the adb shell command.

    Returns:
      True if the device is online, False otherwise.
    """
    try:
      self.controller.adb.shell(['echo', 'hello'], timeout=timeout)
    except adb.AdbTimeoutError:
      logging.debug('Device is not adb detectable, device is offline.')
      return False
    except adb.AdbError as e:
      if 'closed' in str(e.stderr) or 'device offline' in str(e.stderr):
        logging.debug('Device detected as offline.')
        return False
      raise TypecAndroidDeviceError(
          'Unexpected error while checking if device is offline.'
      ) from e
    return True

  def disable_sleep_capability(
      self, wakelock_name: str = 'PARTIAL_WAKE_LOCK'
  ) -> None:
    """Takes a wakelock to prevent the device from sleeping.

    Checks if the lock is already held to avoid incrementing the framework
    wakelock reference count multiple times.

    Args:
      wakelock_name: Name of the wakelock to acquire.
    """
    if not self.is_sleep_capability_disabled(wakelock_name):
      logging.info('Taking wakelock: %s', wakelock_name)
      self.controller.adb.shell(
          ['cmd', 'power', 'set-wakelock', 'acquire', wakelock_name]
      )
    else:
      logging.debug(
          'Wakelock %s is already acquired; skipping acquire.', wakelock_name
      )

  def enable_sleep_capability(
      self, wakelock_name: str = 'PARTIAL_WAKE_LOCK'
  ) -> None:
    """Releases a previously taken wakelock.

    Checks if the lock is currently held to prevent under-locking, which
    would throw a RuntimeException ('WakeLock under-locked') in PowerManager.

    Args:
      wakelock_name: Name of the wakelock to release.
    """
    if self.is_sleep_capability_disabled(wakelock_name):
      logging.info('Releasing wakelock: %s', wakelock_name)
      self.controller.adb.shell(
          ['cmd', 'power', 'set-wakelock', 'release', wakelock_name]
      )
    else:
      logging.debug(
          'Wakelock %s is not currently held; skipping release to prevent'
          ' under-locking.',
          wakelock_name,
      )

  def is_sleep_capability_disabled(
      self, wakelock_name: str = 'PARTIAL_WAKE_LOCK'
  ) -> bool:
    """Checks if a specific wakelock is held.

    Args:
      wakelock_name: Name of the wakelock to check.

    Returns:
      True if the wakelock is held, False otherwise.
    """
    output = self.controller.adb.shell(['cmd', 'power', 'set-wakelock', 'list'])
    if isinstance(output, bytes):
      output = output.decode('utf-8')
    is_held = wakelock_name in output
    logging.debug('Wakelock %s held: %s', wakelock_name, is_held)
    return is_held

  def _stop_services(self) -> None:
    """Stops services on the device."""
    logging.debug('Stopping services...')
    self.controller.services.stop_all()

  def _suspend(self) -> None:
    """Suspends the device."""
    # --disable-wakelocks forces PowerManagerService to ignore
    # framework wake locks during sleep, so active wake locks
    # do not need to be manually released.
    self.controller.adb.shell(['cmd', 'power', 'sleep', '--disable-wakelocks'])
    logging.debug('Waiting for device to suspend...')
    if not self._wait_for_device_offline():
      raise TypecAndroidDeviceError('DUT failed to suspend.')

  def _wait_for_device_offline(
      self,
      interval: int = DEFAULT_RETRY_INTERVAL_SECONDS,
      max_retries: int = DEFAULT_MAX_RETRIES_OFFLINE,
  ) -> bool:
    """Waits for the device to be offline.

    Args:
      interval: The interval between retries.
      max_retries: The maximum number of retries.

    Returns:
      True if the device is offline, False if the device is online.
    """
    return retry.retry(
        lambda: not self.is_device_online(self.OFFLINE_TIMEOUT_SECONDS),
        until=lambda is_offline: is_offline,
        policy=retry.RetryPolicy(max_tries=max_retries, delay_seconds=interval),
    )

  @property
  def adb(self) -> adb.AdbProxy:
    """Returns the adb proxy of the controller."""
    return self.controller.adb
