---
name: pasit-runner
description: >
  Run PASIT Mobly tests using atest and lease DUTs for PASIT tests.
  Use when the user needs to execute peripheral tests (camera, display, storage)
  on a Desktop Android DUT.
---

# PASIT Test Runner

This skill guides you through setting up a PASIT DUT and running Mobly tests
using the automated `run_pasit_test.sh` script.

## Workflow

### 1. Information Gathering

Ask the user for:

-   The **DUT name** (e.g., `satlab-XYZ`).
-   The **Test Target** (e.g., `DesktopPASITStorageTests[:class name[#method
    name]]` ).
-   Gather any specific test methods or iterations if needed.

### 2. Execution

Use the `run_pasit_test.sh` script to automate setup, and test execution:

```bash
# Path relative to the skill directory or absolute if known
# The agent will resolve this automatically.
./scripts/run_pasit_test.sh -d <DUT_NAME> -t <TEST_TARGET> [options]
```

-   **Flags**:
    -   `-d <DUT_NAME>`: Hostname of the DUT.
    -   `-t <TEST_TARGET>`: atest module (with optional class and method)
        `<TestModule>[:class name[#test method]]` eg
        `DesktopPASITDisplayTests:PlugInExternalDisplayTest#test_plug_in_display_when_dut_on_dock`
    -   `-i <N>`: Run the test N times.
    -   `-o <OFFSET>`: Port offset for tunnels (use for multiple DUTs).
    -   `-f`: Force setup (take over port if offset is in use).
    -   `-r|--recover`: Force recovery (disconnect passport switches & EC reset) even if DUT is online (recovery is already automatic when DUT is offline).
    -   `-q`: Query active sessions and exit.

## Reference

See [references/setup_guide.md](references/setup_guide.md) for detailed commands
and troubleshooting.
