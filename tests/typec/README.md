# Test topology of typec testbed


## Testbed config file

In order to run the test, the topology configuration needs to be passed to test executable.
File `testbed_topology.py` contains schema of expected testbed topology for running the test.

The docks in the topology are represented with following block:

```
        - id: tbt3_dock_wd19tb
          model: WD19TB
          type: DOCKING_STATION
        - id: usb4_dock_wd22tb4
          model: WD22TB4
          type: DOCKING_STATION
```

The *model* is the 'name' of the device as seen in /sys/bus/thunderbolt sysfs for given
device.
The *id* string expects to follow  '(tbt3|usb4).*' regex pattern.

## Running the test

### Leasing the device from the lab
In order to lease the device setup in the lab, a lease is needed. Using `pasit_setup_satlab.sh` script will lease the device as well as initialize all necessary tunnels and daemons.

```./pasit_setup_satlab.sh -d satlab-0wgatfqi22388020-cc-rack1-usb4-redrix -s 100.107.54.162 -c ~/tbt_config.yaml -m 420```

### Running the test from executable

After conpiling the target, it can be run with:
```./TestUsb4LockUnlock -c ~/tbt_config.yaml --tests test_usb4_lock_unlock```