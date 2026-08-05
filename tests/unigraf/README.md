# Unigraf Continuous Testing Testbeds (UTC274)

This test suite is designed to perform continuous testing and validation of the Unigraf UTC274 testing testbeds, relying purely on the UTC274 testers themselves to eliminate external DUT variables (b/527837839).

## Testbed Topology

Special testbeds consist of two UTC274 devices connected directly to each other via their ports:
* Port 1 of UTC 1 is plugged with an electrical test cable to Port 1 of UTC 2.
* Port 2 of UTC 1 is plugged with an electrical test cable to Port 2 of UTC 2.

## Tests

*  `UnigrafTestSuite`: Combined suite running sanity, data role swap, power role swap, and VBUS charging tests sequentially on connected UTC274 testbeds.
*  `DesktopUnigrafSanityTests`: Small sanity check to ensure that both UTCs are reachable and controllable self-contained.
*  `DesktopUnigrafDataSwapTests`: Stability and rejection tests for USB Type-C PD data role swaps between the connected UTCs (b/527839858).
*  `DesktopUnigrafPowerSwapTests`: Stability and rejection tests for USB Type-C PD power role swaps between the connected UTCs (b/527841167).
*  `DesktopUnigrafChargingTests`: VBUS voltage checking tests verifying standard PD charging voltage levels (5V, 9V, 15V, 20V) between the connected UTCs (b/527837931).

