#!/bin/bash
#
# run_pasit_test.sh - A script to automate setting up and running PASIT Mobly tests.
#
# This script is part of the pasit-runner skill.
#
# Usage:
#   run_pasit_test.sh -d <DUT_NAME> -t <TEST_TARGET> [options]
#

set -e

# Default values
LEASE_MINUTES=120
ITERATIONS=1
PROVISION=""
SKIP_SETUP=false
TESTBED_NAME="pasit-android-testbed"
PORT_OFFSET=0
FORCE=""
QUERY_ONLY=false
RECOVER_FLAG=""

function usage() {
  echo "Usage: $0 -d <DUT_NAME> -t <TEST_TARGET> [options]"
  echo "  -d <DUT_NAME>    The hostname of the DUT."
  echo "  -t <TEST_TARGET> The atest target or path to test file."
  echo "  -p               Provision the DUT."
  echo "  -m <MINUTES>     Lease duration (default: 120)."
  echo "  -i <ITERATIONS>  Number of iterations."
  echo "  -o <OFFSET>      Port offset for tunnels (for multiple DUTs)."
  echo "  -f               Force setup (ignore port conflicts)."
  echo "  -r|--recover     Force recovery (disconnect passport switches & EC reset) even if DUT is online."
  echo "  -q               Query active sessions and exit."
  echo "  --include-tags <TAGS> Tags to include (e.g., tag1,tag2)."
  echo "  --exclude-tags <TAGS> Tags to exclude (e.g., tag1,tag2)."
  exit 1
}

# Parse arguments
while [[ $# -gt 0 ]]; do
  case "$1" in
    -d) DUT_NAME="$2"; shift 2 ;;
    -t) TEST_TARGET="$2"; shift 2 ;;
    -p) PROVISION="-p"; shift ;;
    -m) LEASE_MINUTES="$2"; shift 2 ;;
    -i) ITERATIONS="$2"; shift 2 ;;
    -o|--port-offset) PORT_OFFSET="$2"; shift 2 ;;
    -f|--force) FORCE="-f"; shift ;;
    -r|--recover) RECOVER_FLAG="--recover"; shift ;;
    -q|--query) QUERY_ONLY=true; shift ;;
    --include-tags) INCLUDE_TAGS="$2"; shift 2 ;;
    --exclude-tags) EXCLUDE_TAGS="$2"; shift 2 ;;
    *) usage ;;
  esac
done

# Find project root (where tools/ exists)
if [[ -z "${ANDROID_BUILD_TOP}" ]]; then
  echo "ERROR: ANDROID_BUILD_TOP is not set. Please run 'source build/envsetup.sh' and 'lunch' before running gemini."
  exit 1
fi

PROJECT_ROOT="${ANDROID_BUILD_TOP}/tools/test/desktop/mobly"

if [[ ! -d "${PROJECT_ROOT}/tools/pasit" ]]; then
  echo "ERROR: Could not find tools/pasit directory from $ANDROID_BUILD_TOP"
  exit 1
fi

PASIT_SETUP_SCRIPT="${PROJECT_ROOT}/tools/pasit/pasit_setup_satlab.sh"

if [[ "${QUERY_ONLY}" == true ]]; then
  "${PASIT_SETUP_SCRIPT}" --query
  exit 0
fi

if [[ -z "${DUT_NAME}" || -z "${TEST_TARGET}" ]]; then
  usage
fi

ADB_PORT=$((5555 + PORT_OFFSET))
CONFIG_FILE="/tmp/mobly_config_${DUT_NAME}_${ADB_PORT}.yaml"



# Automatic SKIP_SETUP detection
if [[ "${SKIP_SETUP}" == false && -z "${FORCE}" && -z "${RECOVER_FLAG}" ]]; then
  echo "Checking for active session for ${DUT_NAME}..."
  QUERY_OUT="$("${PASIT_SETUP_SCRIPT}" --query 2>&1 || true)"
  # Look for the block containing our DUT and check if it's ALIVE
  if echo "${QUERY_OUT}" | awk -v dut="${DUT_NAME}" '
    $0 ~ "DUT Hostname:[ \t]+"dut { found=1; next }
    found && /SSH Status:[ \t]+ALIVE/ { exit 0 }
    found && /-------------------------------------------------------------------/ { exit 1 }
    END { if (!found) exit 1 }
  ' && [[ -f "${CONFIG_FILE}" ]]; then
    echo "Active session and config found for ${DUT_NAME}. Skipping setup."
    SKIP_SETUP=true
  fi
fi

if [[ "${SKIP_SETUP}" == false ]]; then
  # 1. Setup Satlab (Lease, Tunnels, Config)
  echo "Setting up Satlab and tunnels (ADB Port: ${ADB_PORT})..."
  "${PASIT_SETUP_SCRIPT}" \
    -d "${DUT_NAME}" \
    -c "${CONFIG_FILE}" \
    -m "${LEASE_MINUTES}" \
    --port-offset "${PORT_OFFSET}" \
    ${FORCE} \
    ${PROVISION} \
    ${RECOVER_FLAG}

  # Verify codename matches current lunch target if possible
  echo "Verifying DUT codename matches current lunch target..."
  CODENAME="$(get_build_var PLATFORM_VERSION_CODENAME 2>/dev/null || echo "")"
  DUT_CODENAME="$(adb -s localhost:${ADB_PORT} shell getprop ro.build.version.codename || echo "")"
  if [[ -n "${CODENAME}" && -n "${DUT_CODENAME}" && "${CODENAME}" != "${DUT_CODENAME}" && "${DUT_CODENAME}" != "REL" ]]; then
      echo "WARNING: DUT codename (${DUT_CODENAME}) does not match current target codename (${CODENAME})."
  fi
else
  echo "Using existing session/config: ${CONFIG_FILE}"
  if [[ ! -f "${CONFIG_FILE}" ]]; then
    echo "ERROR: Config file ${CONFIG_FILE} not found. Please re-run with -f to force setup."
    exit 1
  fi
fi

# Explicitly set the serial in the Mobly config to avoid cross-device issues
echo "Setting serial localhost:${ADB_PORT} in config ${CONFIG_FILE}..."
sed -i "s/AndroidDevice: '\*'/AndroidDevice:\n    - serial: localhost:${ADB_PORT}/g" "${CONFIG_FILE}"
# Some versions might use double quotes or no quotes
sed -i "s/AndroidDevice: \"\*\"/AndroidDevice:\n    - serial: localhost:${ADB_PORT}/g" "${CONFIG_FILE}"
sed -i "s/AndroidDevice: \*/AndroidDevice:\n    - serial: localhost:${ADB_PORT}/g" "${CONFIG_FILE}"

# Append filters to TestParams if specified
if [[ -n "${INCLUDE_TAGS}" || -n "${EXCLUDE_TAGS}" ]]; then
  # Remove existing tags to avoid duplication when modifying in place
  sed -i '/include_tags:/d' "${CONFIG_FILE}" 2>/dev/null || true
  sed -i '/exclude_tags:/d' "${CONFIG_FILE}" 2>/dev/null || true

  if grep -q "TestParams:" "${CONFIG_FILE}"; then
    echo "Appending filters to existing TestParams in ${CONFIG_FILE}..."
    if [[ -n "${INCLUDE_TAGS}" ]]; then
      sed -i "/TestParams:/a\\    include_tags: [${INCLUDE_TAGS}]" "${CONFIG_FILE}"
    fi
    if [[ -n "${EXCLUDE_TAGS}" ]]; then
      sed -i "/TestParams:/a\\    exclude_tags: [${EXCLUDE_TAGS}]" "${CONFIG_FILE}"
    fi
  else
    echo "Creating TestParams with filters in ${CONFIG_FILE}..."
    echo "TestParams:" >> "${CONFIG_FILE}"
    if [[ -n "${INCLUDE_TAGS}" ]]; then
      echo "    include_tags: [${INCLUDE_TAGS}]" >> "${CONFIG_FILE}"
    fi
    if [[ -n "${EXCLUDE_TAGS}" ]]; then
      echo "    exclude_tags: [${EXCLUDE_TAGS}]" >> "${CONFIG_FILE}"
    fi
  fi
fi

# 2. Verify ADB Connectivity
echo "Verifying ADB connectivity to localhost:${ADB_PORT}..."
if ! adb -s localhost:${ADB_PORT} shell getprop ro.build.fingerprint > /dev/null 2>&1; then
    echo "Attempting to reconnect ADB..."
    adb connect localhost:${ADB_PORT}
    sleep 2
fi

if ! adb -s localhost:${ADB_PORT} shell getprop ro.build.fingerprint; then
    echo "DUT appears offline. Triggering setup and automatic recovery..."
    "${PASIT_SETUP_SCRIPT}" \
      -d "${DUT_NAME}" \
      -c "${CONFIG_FILE}" \
      -m "${LEASE_MINUTES}" \
      --port-offset "${PORT_OFFSET}" \
      ${FORCE} \
      ${PROVISION}
fi

# 3. Run Test
echo "Running test: ${TEST_TARGET}"
ATEST_CMD=(atest -vtb "${TEST_TARGET}" -s localhost:${ADB_PORT})
if [[ "${ITERATIONS}" -gt 1 ]]; then
  ATEST_CMD+=(--iterations "${ITERATIONS}")
fi

# Add Mobly-specific args
ATEST_CMD+=(-- --testbed "${TESTBED_NAME}" --config "${CONFIG_FILE}" --serials localhost:${ADB_PORT})

echo "Executing: ${ATEST_CMD[*]}"
"${ATEST_CMD[@]}"
