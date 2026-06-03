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
