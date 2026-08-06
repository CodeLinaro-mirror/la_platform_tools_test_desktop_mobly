# Wrapped Tests

This directory contains wrapper tests that execute standalone native tests (such
as IGT, VTS, and others) on Android devices within a Mobly testing environment.

--------------------------------------------------------------------------------

## Purpose

The primary goal of these wrappers is to **pre-configure the UCD (Unigraf) test
bed before executing a standalone test.**

Many standalone native tests (like standard IGT binaries) do not natively
understand or control external test equipment like the UCD. To test these
binaries under specific display conditions:

1.  Mobly is used to communicate with the UCD and configure the hardware state
    (e.g., simulating 1 to N connected external displays).
2.  Once the hardware environment is set up and static, the standalone test
    binary is executed on the DUT.
3.  The standalone test runs its standard execution path with connected displays
    nd reports its results.

## Execution Environment

These tests inherit from `WrappedDisplayBaseTest` (and the PASIT framework).
This framework handles:

-   Establishing the connection to the video tester (UCD).
-   Installing necessary snippet APKs to allow for UI interaction and automation
    if needed.
-   Providing a structured way to execute the underlying standalone test binary
    via the DUT's shell and parsing its exit codes.
