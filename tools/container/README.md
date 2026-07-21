# PASIT Testbed Container

This folder contains the Dockerfile and scripts for building and running the PASIT testbed container.

For detailed instructions on `pasit_test`, see [go/pasit-smoke](http://go/pasit-smoke).

## Building and Pushing Containers

Containers must be built and pushed for two different lunch targets (Dev and Release configurations):

1.  **Dev Config**: `brya-arsp_trunk_staging-userdebug`
2.  **Release Config**: `brya-arsp_desktop_next-userdebug`

### Step-by-step Instructions (on Dev Workstation)

1.  Initialize the Android build environment:
    ```bash
    source build/envsetup.sh
    ```
2.  Select the desired lunch target:
    ```bash
    lunch <lunch_target>
    ```
    Replace `<lunch_target>` with either `brya-arsp_trunk_staging-userdebug` or `brya-arsp_desktop_next-userdebug`.
3.  Build and push the container to staging:
    ```bash
    ./tools/test/desktop/mobly/tools/container/build_docker.sh push staging
    ```

> [!NOTE]
> In the future, we will need to push ARM builds as well.

## Deployment & Verification (Staging vs Prod)

It is highly recommended to deploy at least one target (Dev or Release) to staging and verify it before deploying to the `latest` (production) tag to prevent breaking the environment.

### Verification Flow

1.  **Push to staging**: Build and push at least one target to staging from the **Dev Workstation** (see "Building and Pushing Containers" above).
    *   *Note: Pick the target (Dev or Release) depending on the version deployed to the DUT you are verifying with (check using `adb shell getprop ro.build.fingerprint`).*
2.  **Clean up Satlab**: On the **Satlab Host**, remove old images to ensure the cached version isn't used:
    ```bash
    docker rmi -f \
      us-docker.pkg.dev/cros-passport/testbed/android:latest-DEV \
      us-docker.pkg.dev/cros-passport/testbed/android:latest-REL \
      us-docker.pkg.dev/cros-passport/testbed/android:staging-DEV \
      us-docker.pkg.dev/cros-passport/testbed/android:staging-REL
    ```
3.  **Verify**: On the **Satlab Host**, verify the staging container using `pasit_test` with `PASIT_TAG` set to `staging`:
    ```bash
    env PASIT_TAG=staging ./pasit_test
    ```
    *(Note: This verifies the target you pushed in step 1).*
4.  **Deploy to Prod**: If verification succeeds, you must push **both** targets (Dev and Release) to production (`latest` tag) from the **Dev Workstation**:
    *   **Dev Config**:
        ```bash
        lunch brya-arsp_trunk_staging-userdebug
        ./tools/test/desktop/mobly/tools/container/build_docker.sh push
        ```
    *   **Release Config**:
        ```bash
        lunch brya-arsp_desktop_next-userdebug
        ./tools/test/desktop/mobly/tools/container/build_docker.sh push
        ```

## Dock Firmware Update Automation

The `dock_fw_update.sh` script automates the update of HP G4 and D501 docks connected to Android DUTs in PASIT testbeds. It runs locally on the Satlab host and coordinates with the PDU (power control) and Passport switches to flash the dock using `fwupdmgr` on the DUT.

### Deployment & Usage

To run the script on a Satlab host, copy it over and run it from there:

1.  **Copy the script to the Satlab host:**
    ```bash
    scp tools/container/dock_fw_update.sh <satlab-host>:/tmp/
    ```

2.  **SSH to the Satlab host, navigate to `/tmp`, and run the script:**
    ```bash
    ssh <satlab-host>
    cd /tmp
    ./dock_fw_update.sh [options]
    ```

### Options

*   `--no-dry-run`: Disables default dry-run mode and performs the actual installation of the firmware on the DUT.
*   `--servo-board <board>`: Specify the servo board name (e.g. `brya`) for unenrolled/swapped DUTs. This adds `--unenrolled` to `pasit_test` calls.
*   `--topology-file <file>`: Specify the path to a local topology JSON file for unenrolled DUTs (requires `--servo-board`).
