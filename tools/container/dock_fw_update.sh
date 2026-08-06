#!/bin/bash
# Copyright 2026 The Android Open Source Project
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

# Script to update dock firmware on Android (Aluminium) DUTs in PASIT.
# This script runs locally on the Satlab host.
#
# NOTE: This script currently assumes either HP G4 or D501 dock types.
# If the detected dock type is different, the script will fail during the
# verification step and exit.

set -e
set -o pipefail

# Ensure /usr/local/bin is in PATH (needed for satlab and docker on some setups)
export PATH="/usr/local/bin:$PATH"

# Colors for output
RED='\e[31m'
GREEN='\e[32m'
YELLOW='\e[33m'
INFO='\e[34m'
NC='\e[0m'

log_info() { echo -e "${INFO}[INFO]${NC} $*" >&2; }
log_good() { echo -e "${GREEN}[GOOD]${NC} $*" >&2; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $*" >&2; }
log_error() { echo -e "${RED}[ERROR]${NC} $*" >&2; }

usage() {
  echo "Usage: $0 [-h|--help] [--no-dry-run] [--mock] [--pdu-url <URL>] [--fw-url <URL> --fw-sha <SHA>] [--servo-board <board>] [--topology-file <file>]"
  echo
  echo "Options:"
  echo "  -h, --help      Show this help message."
  echo "  --no-dry-run    Actually perform the installation (disables default dry-run mode)."
  echo "  --mock          Use mock data for local testing (does not connect to ADB/PDU/Passport)."
  echo "  --pdu-url <URL> Override default PDU URL."
  echo "  --fw-url <URL>  Override firmware download URL (must be used with --fw-sha)."
  echo "  --fw-sha <SHA>  Override expected firmware SHA256 hash."
  echo "  --servo-board <board>  Specify servo board for unenrolled DUTs (adds --unenrolled to pasit_test)."
  echo "  --topology-file <file> Specify local topology file for unenrolled DUTs."
  exit 1
}

# Default Configuration
CHECK_TEST_NAME="PasitPeripheralTest.test_dock_fw_device_dock_1"

DEFAULT_HP_G4_URL="https://fwupd.org/downloads/2a9a3a377b01a73cffaeb9b36e8dc99418e7e2bcf05f7b7c20b22f59e628c3fb-Thunderbolt_Dock_G4_V1.5.27.0.cab"
DEFAULT_HP_G4_SHA="2a9a3a377b01a73cffaeb9b36e8dc99418e7e2bcf05f7b7c20b22f59e628c3fb"

DEFAULT_D501_URL="https://fwupd.org/downloads/6b49bfcbd64ca8a5ec4c98b03c0f561b11d8c784efb3b6aca95941c38fb27a20-Baklava_11022021_sign.cab"
DEFAULT_D501_SHA="6b49bfcbd64ca8a5ec4c98b03c0f561b11d8c784efb3b6aca95941c38fb27a20"

DEFAULT_PDU_URL="http://192.168.231.110/set.cmd?user=admin+pass=12345678+cmd=setpower+p61=1"

# Variables
DRY_RUN=true
MOCK=false
PDU_URL="${DEFAULT_PDU_URL}"
FW_URL=""
FW_SHA=""
SERVO_BOARD=""
TOPOLOGY_FILE=""
PASIT_TEST_OPTS=()
if [[ -f "./pasit_test" ]]; then
  PASIT_TEST_CMD="./pasit_test"
else
  PASIT_TEST_CMD="pasit_test"
fi
TEMP_DIR=""

# Mock control variables (can be set via env for testing)
MOCK_UP_TO_DATE=${MOCK_UP_TO_DATE:-false}
MOCK_DOCK_TYPE=${MOCK_DOCK_TYPE:-hp_g4} # "hp_g4" or "d501"
MOCK_POLL_COUNT=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      usage
      ;;
    --no-dry-run)
      DRY_RUN=false
      shift
      ;;
    --mock)
      MOCK=true
      shift
      ;;
    --pdu-url)
      PDU_URL="$2"
      shift 2
      ;;
    --fw-url)
      FW_URL="$2"
      shift 2
      ;;
    --fw-sha)
      FW_SHA="$2"
      shift 2
      ;;
    --servo-board)
      SERVO_BOARD="$2"
      shift 2
      ;;
    --topology-file)
      TOPOLOGY_FILE="$2"
      shift 2
      ;;
    *)
      log_error "Unknown option: $1"
      usage
      ;;
  esac
done

if [[ -n "${FW_URL}" && -z "${FW_SHA}" ]] || [[ -z "${FW_URL}" && -n "${FW_SHA}" ]]; then
  log_error "--fw-url and --fw-sha must be used together."
  exit 1
fi

if [[ -n "${SERVO_BOARD}" ]]; then
  PASIT_TEST_OPTS+=("--unenrolled" "--servo-board" "${SERVO_BOARD}")
fi

if [[ -n "${TOPOLOGY_FILE}" ]]; then
  if [[ -z "${SERVO_BOARD}" ]]; then
    log_error "--servo-board is required when --topology-file is specified."
    exit 1
  fi
  PASIT_TEST_OPTS+=("--topology-file" "${TOPOLOGY_FILE}")
fi

# Setup Mocking if requested
if [[ "${MOCK}" == "true" ]]; then
  log_warn "Running in MOCK mode."
  rm -rf /tmp/pasit_mock
  TEMP_DIR="/tmp/pasit_mock"

  # Override commands with mock functions
  pasit_test_mock() {
    local args=("$@")
    log_info "[MOCK] Running pasit_test with args: ${args[*]}"

    if [[ "${args[0]}" == "-p" ]]; then
      log_info "[MOCK] Passport command executed successfully."
      return 0
    fi

    if [[ "${args[*]}" == *"--tests=${CHECK_TEST_NAME}"* ]]; then
      if [[ "${MOCK_UP_TO_DATE}" == "true" ]]; then
        log_good "[MOCK] Test PASSED (Firmware up to date)"
        mkdir -p "${TEMP_DIR}"
        echo "${CHECK_TEST_NAME}                                            PASS ✅" > "${TEMP_DIR}/pasit_run_output.txt"
        return 0
      else
        log_warn "[MOCK] Test FAILED (Version mismatch)"
        mkdir -p "${TEMP_DIR}"
        echo "firmware version mismatch" > "${TEMP_DIR}/pasit_run_output.txt"
        echo '{"devices": [{"id": "dock_1", "type": "DOCKING_STATION"}, {"id": "switch_1", "type": "SWITCH_FIXTURE"}], "connections": [{"parentId": "switch_1", "childId": "dock_1", "parentPort": "2"}]}' > "${TEMP_DIR}/pasit_config.json"
        return 1
      fi
    fi
    log_error "[MOCK] Unsupported mock args: ${args[*]}"
    return 1
  }
  PASIT_TEST_CMD="pasit_test_mock"

  adb() {
    local args=("$@")
    log_info "[MOCK] adb ${args[*]}"

    if [[ "${args[0]}" == "push" ]]; then
      local src="${args[1]}"
      local dest="${args[2]}"
      dest=${dest//\/data\/vendor\/fwupd//tmp/pasit_mock}
      mkdir -p "$(dirname "${dest}")"
      cp "${src}" "${dest}"
      return 0
    fi

    if [[ "${args[0]}" == "shell" ]]; then
      local cmd_args=("${args[@]:1}")
      local cmd="${cmd_args[*]}"
      cmd=${cmd//\/data\/vendor\/fwupd//tmp/pasit_mock}

      if [[ "${cmd}" == *"fwupdmgr get-devices"* ]]; then
        if [[ "${MOCK_DOCK_TYPE}" == "d501" ]]; then
          echo '{"Devices": [{"Name": "D501", "DeviceId": "mock_d501_id"}]}'
        else
          echo '{"Devices": [{"Name": "HP Thunderbolt Dock G4", "DeviceId": "mock_g4_id"}]}'
        fi
        return 0
      elif [[ "${cmd}" == *"nohup"* ]]; then
        log_good "[MOCK] Simulating background update process..."
        (
          mkdir -p "${TEMP_DIR}"
          echo "Decompressing... 0%" > "${TEMP_DIR}/update.log"
          sleep 2
          echo "Writing... 50%" >> "${TEMP_DIR}/update.log"
          sleep 2
          echo "Verifying... 90%" >> "${TEMP_DIR}/update.log"
          sleep 2
          echo "Successfully installed" >> "${TEMP_DIR}/update.log"
          echo "0" > "${TEMP_DIR}/update.status"
        ) &
        return 0
      elif [[ "${cmd}" == *"mkdir -p"* ]]; then
        mkdir -p "${TEMP_DIR}"
        return 0
      elif [[ "${cmd}" == *"rm -f"* ]]; then
        eval "${cmd}"
        return 0
      fi

      eval "${cmd}"
      return 0
    fi
  }

  curl() {
    local args=("$@")
    log_info "[MOCK] curl ${args[*]}"
    local url=""
    for arg in "${args[@]}"; do
      if [[ "${arg}" == *"fwupd.org"* ]]; then
        url="${arg}"
        break
      fi
    done
    if [[ -n "${url}" ]]; then
      local filename
      filename=$(basename "${url}")
      echo "mock_firmware_data" > "${filename}"
    fi
    return 0
  }



  sha256sum() {
    log_info "[MOCK] sha256sum $*"
    return 0
  }
fi

# Check requirements
if [[ "${MOCK}" == "false" ]]; then
  if ! which adb > /dev/null 2>&1; then
    log_error "adb command not found. Please install adb."
    exit 1
  fi
  if ! which curl > /dev/null 2>&1; then
    log_error "curl command not found. Please install curl."
    exit 1
  fi
fi

if ! which jq > /dev/null 2>&1; then
  log_error "jq command not found. Please install jq."
  exit 1
fi


setup_satlab_docker_env() {
  if [[ "${MOCK}" == "true" ]]; then
    return
  fi

  if [[ -z "${DOCKER_HOST}" ]]; then
    log_info "Setting up Docker environment for satlab tool..."

    # Try to extract from drone container
    if docker inspect drone >/dev/null 2>&1; then
      local extracted_host
      extracted_host=$(docker inspect drone | jq -r '.[0].Config.Env[] | select(startswith("DOCKER_HOST=")) | split("=")[1]' 2>/dev/null)

      local extracted_tls_verify
      extracted_tls_verify=$(docker inspect drone | jq -r '.[0].Config.Env[] | select(startswith("DOCKER_TLS_VERIFY=")) | split("=")[1]' 2>/dev/null)

      local extracted_cert_path
      extracted_cert_path=$(docker inspect drone | jq -r '.[0].Config.Env[] | select(startswith("DOCKER_CERT_PATH=")) | split("=")[1]' 2>/dev/null)

      if [[ -n "${extracted_host}" ]]; then
        export DOCKER_HOST="${extracted_host}"
        log_info "Using DOCKER_HOST: ${DOCKER_HOST}"
      fi

      if [[ -n "${extracted_tls_verify}" ]]; then
        if [[ "${extracted_tls_verify}" == "true" ]]; then
          export DOCKER_TLS_VERIFY=1
        else
          export DOCKER_TLS_VERIFY="${extracted_tls_verify}"
        fi
      fi

      if [[ -n "${extracted_cert_path}" && -d "${extracted_cert_path}" ]]; then
        export DOCKER_CERT_PATH="${extracted_cert_path}"
      elif [[ -d "/var/docker/certs" ]]; then
        export DOCKER_CERT_PATH="/var/docker/certs"
      fi

      if [[ -n "${DOCKER_CERT_PATH}" ]]; then
        log_info "Using DOCKER_CERT_PATH: ${DOCKER_CERT_PATH}"
      fi
    else
      log_warn "Could not inspect drone container to auto-detect Docker config."
    fi
  fi
}

setup_satlab_docker_env

# 1. Initial Firmware Version Check
log_info "Step 1: Checking initial firmware version..."
log_info "Running: ${PASIT_TEST_CMD} ${PASIT_TEST_OPTS[*]} -- --tests=${CHECK_TEST_NAME}"
rm -f /tmp/pasit_temp_dir.txt
set +e
log_info "Running check..."
CHECK_OUT=$("${PASIT_TEST_CMD}" "${PASIT_TEST_OPTS[@]}" -- --tests="${CHECK_TEST_NAME}" 2>&1 | tee /dev/stderr)
CHECK_STATUS=$?
set -e

# Resolve TEMP_DIR if not mock
if [[ "${MOCK}" == "false" ]]; then
  if [[ -f "/tmp/pasit_temp_dir.txt" ]]; then
    TEMP_DIR=$(cat /tmp/pasit_temp_dir.txt)
  else
    log_error "Temp directory not found. pasit_test might have failed before creating it. Output:"
    echo "${CHECK_OUT}"
    exit 1
  fi
fi

run_output_file="${TEMP_DIR}/pasit_run_output.txt"
if [[ ! -f "${run_output_file}" ]]; then
  log_error "Firmware check failed during setup (tests did not run). Output:"
  echo "${CHECK_OUT}"
  exit 1
fi

if grep -q "${CHECK_TEST_NAME}.*PASS" "${run_output_file}"; then
  log_good "Dock firmware is already up to date. No action needed."
  exit 0
else
  # Verify it is a version mismatch
  log_info "Check failed. Verifying failure reason..."
  if grep -q -E "firmware version mismatch|Expected:.*Actual:" "${run_output_file}"; then
    log_info "Confirmed: Firmware version mismatch detected. Proceeding with update."
  else
    log_error "Firmware check failed with an unexpected error. Check logs at ${run_output_file}"
    # Print last 20 lines of output for context
    tail -n 20 "${run_output_file}"
    exit 1
  fi
fi



# 2. Enable Power to Dock (PDU)
log_info "Step 2: Enabling power to dock via PDU..."
set +e
curl -s --fail --connect-timeout 5 "${PDU_URL}" > /dev/null
PDU_STATUS=$?
set -e

if [[ $PDU_STATUS -ne 0 ]]; then
  log_error "Failed to send power command to PDU (status: ${PDU_STATUS}). Aborting."
  exit 1
else
  log_good "Power command sent to PDU."
  sleep 2 # Give it a moment
fi

# 3. Connect Dock to DUT (Passport)
log_info "Step 3: Connecting dock to DUT via Passport switches..."
config_json="${TEMP_DIR}/pasit_config.json"
if [[ ! -f "${config_json}" ]]; then
  log_error "PASIT config JSON not found at ${config_json}"
  exit 1
fi

FIXTURE_ID=$(jq -r '[.devices[] | select(.type == "SWITCH_FIXTURE" or .type == 2) | .id] | .[0]' "${config_json}")
if [[ -z "${FIXTURE_ID}" ]]; then
  log_error "Could not find SWITCH_FIXTURE in topology."
  exit 1
fi

log_info "Enabling switch fixture: ${FIXTURE_ID}"
${PASIT_TEST_CMD} -p -- switches enable --switches="${FIXTURE_ID}"

# 4. Verify Dock Detection
log_info "Step 4: Waiting for dock to be detected by DUT..."
detected=false
for i in {1..30}; do
  log_info "Polling devices (try $i/30)..."
  set +e
  devices_out=$(adb shell fwupdmgr get-devices --json 2>/dev/null)
  poll_status=$?
  set -e

  if [[ $poll_status -eq 0 && -n "${devices_out}" ]]; then
    # Parse devices to see if HP G4 or D501 is present
    # Normalize to array and check names
    matched_names=$(echo "${devices_out}" | jq -r '
      (if type == "array" then . else .Devices end)
      | .[]
      | select((.Name | ascii_downcase) == "d501" or (.Name | ascii_downcase | contains("g4")))
      | .Name
    ')
    if [[ -n "${matched_names}" ]]; then
      log_good "Detected dock: ${matched_names}"
      detected=true
      break
    fi
  fi
  sleep 2
done

if [[ "${detected}" = false ]]; then
  log_error "Dock was not detected by DUT after 60 seconds."
  exit 1
fi

# Determine Dock Type and set firmware config
# We re-run get-devices to parse the name again for decision
detected_name=$(echo "${devices_out}" | jq -r '
  [
    (if type == "array" then . else .Devices end)
    | .[]
    | select((.Name | ascii_downcase) == "d501" or (.Name | ascii_downcase | contains("g4")))
    | .Name
    | ascii_downcase
  ] | .[0]
')

CURRENT_FW_URL=""
CURRENT_FW_SHA=""
DOCK_TYPE_LABEL=""

if [[ "${detected_name}" == *"g4"* ]]; then
  DOCK_TYPE_LABEL="HP G4"
  CURRENT_FW_URL="${DEFAULT_HP_G4_URL}"
  CURRENT_FW_SHA="${DEFAULT_HP_G4_SHA}"
elif [[ "${detected_name}" == "d501" ]]; then
  DOCK_TYPE_LABEL="D501"
  CURRENT_FW_URL="${DEFAULT_D501_URL}"
  CURRENT_FW_SHA="${DEFAULT_D501_SHA}"
else
  log_error "Could not determine dock type from name: ${detected_name}"
  exit 1
fi

# Override defaults if user provided them
if [[ -n "${FW_URL}" ]]; then
  log_info "Overriding default firmware config with user values."
  CURRENT_FW_URL="${FW_URL}"
  CURRENT_FW_SHA="${FW_SHA}"
fi

log_info "Target Dock: ${DOCK_TYPE_LABEL}"
log_info "Firmware URL: ${CURRENT_FW_URL}"

# 5. Download & Verify Firmware
log_info "Step 5: Downloading firmware..."
fw_file=$(basename "${CURRENT_FW_URL}")
# Clean up old file if exists
rm -f "${fw_file}"

curl -L -O "${CURRENT_FW_URL}"

log_info "Verifying SHA256 checksum..."
if [[ "${MOCK}" == "true" ]]; then
  sha256sum "${fw_file}"
else
  echo "${CURRENT_FW_SHA}  ${fw_file}" | sha256sum --check
fi
log_good "Firmware verification successful."

# 6. Stage Firmware on DUT
log_info "Step 6: Staging firmware on DUT..."
# Ensure target dir exists
adb shell mkdir -p /data/vendor/fwupd/
adb push "${fw_file}" "/data/vendor/fwupd/${fw_file}"
log_good "Firmware staged at /data/vendor/fwupd/${fw_file}"

# 7. Execute Update
log_info "Step 7: Executing update..."
if [[ "${DRY_RUN}" == "true" ]]; then
  log_good "[DRY-RUN] Skipping actual installation step."
  log_info "[DRY-RUN] Would run: fwupdmgr local-install /data/vendor/fwupd/${fw_file}"
  # Clean up local downloaded file
  rm -f "${fw_file}"
  exit 0
fi

# Clean up status file on DUT before starting
adb shell rm -f /data/vendor/fwupd/update.status

log_info "Triggering update in background on DUT..."
# We run it in background via nohup and write exit code to update.status
sleep 30 # give time for dock to fully enumerate before updating
adb shell "nohup sh -c 'fwupdmgr local-install /data/vendor/fwupd/${fw_file}; echo \$? > /data/vendor/fwupd/update.status' > /data/vendor/fwupd/update.log 2>&1 &"

# 8. Monitor Progress
log_info "Step 8: Monitoring progress (Timeout: 45 minutes)..."
start_time=$(date +%s)
timeout_seconds=2700 # 45 minutes
connected=true
last_log_line=1

while true; do
  current_time=$(date +%s)
  elapsed=$((current_time - start_time))
  if [[ $elapsed -gt $timeout_seconds ]]; then
    log_error "Timeout waiting for firmware update to complete (45 minutes elapsed)."
    exit 1
  fi

  # Check ADB connection
  set +e
  adb shell getprop ro.product.device > /dev/null 2>&1
  adb_status=$?
  set -e

  if [[ $adb_status -ne 0 ]]; then
    if [[ "${connected}" == "true" ]]; then
      log_warn "ADB disconnected. DUT might be rebooting. Waiting for reconnection..."
      connected=false
    fi
    sleep 10
    continue
  else
    if [[ "${connected}" == "false" ]]; then
      log_good "ADB reconnected."
      connected=true
    fi
  fi

  # Check if status file exists
  set +e
  status_check=$(adb shell "[ -f /data/vendor/fwupd/update.status ] && echo 'exists'" 2>/dev/null)
  set -e

  # Print new log lines if log file exists
  set +e
  log_exists=$(adb shell "[ -f /data/vendor/fwupd/update.log ] && echo 'exists'" 2>/dev/null)
  set -e
  if [[ "${log_exists}" == *"exists"* ]]; then
    # Get total lines
    total_lines=$(adb shell wc -l /data/vendor/fwupd/update.log | awk '{print $1}')
    if [[ -n "${total_lines}" && "${total_lines}" -ge "${last_log_line}" ]]; then
      # Print new lines
      adb shell tail -n +"${last_log_line}" /data/vendor/fwupd/update.log
      last_log_line=$((total_lines + 1))
    fi
  fi

  if [[ "${status_check}" == *"exists"* ]]; then
    # Read exit code
    exit_code=$(adb shell cat /data/vendor/fwupd/update.status | tr -d '\r\n ')
    if [[ -n "${exit_code}" ]]; then
      if [[ "${exit_code}" == "0" ]]; then
        log_good "Firmware update completed successfully!"
        break
      else
        log_error "Firmware update failed with exit code: ${exit_code}"
        exit 1
      fi
    fi
  fi

  sleep 10
done

# Clean up local downloaded file
rm -f "${fw_file}"
log_good "Update process finished."
