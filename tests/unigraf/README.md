# Unigraf Continuous Testing Testbeds (UTC274)

This test suite is designed to perform continuous testing and validation of the Unigraf UTC274 testing testbeds, relying purely on the UTC274 testers themselves to eliminate external DUT variables (b/527837839).

## Testbed Topology

Special testbeds consist of two UTC274 devices connected directly to each other:
* Port 1 of UTC 1 is connected to Port 2 of UTC 2.
* Port 2 of UTC 1 is connected to Port 1 of UTC 2.

## Tests

*  `DesktopUnigrafSanityTests`: Small sanity check to ensure that both UTCs are reachable and controllable.
