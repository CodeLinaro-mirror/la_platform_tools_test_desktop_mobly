#!/bin/bash
#
# This script is used to run pasit tests from a workstation remotely on Satlab
# DUTs, more info: go/pasit-satlab-tast
#
# For usage info run:
#   pasit_setup_satlab.sh -h
#
# The script will setup the following tunnels:
#   - 5555:DUT_HOSTNAME:5555 (DUT ADB)
#   - 8300:172.17.0.4:8300 (Passport)
#   - 8080:192.168.231.110:80 (IP Power Switch)
#   - 9999:SERVO_IP:9999 (Servod)
#
#
# roughly this script does the following:
# 1. Determine the DUT/Servo parameters
# 2. start servod container on the Satlab
# 3. start passport container on the Satlab
# 4. setup a tunnel to the DUT, Servod/Passport containers, and the pasit
#    IP power switch
#
# once that is done the user can run mobly tests locally from their workstation
#
# Dependencies:
#   - shivas command installed on PATH go/shivas
#   - crosfleet command installed on PATH go/crosfleet-cli
#   - jq command installed (`sudo apt install jq`)


# default tunnel ports
DUT_ADB_TUNNEL_PORT=5555
PASSPORT_TUNNEL_PORT=8300
DUT_SSH_TUNNEL_PORT=2200
IP_POWER_SWITCH_TUNNEL_PORT=8080
SERVOD_TUNNEL_PORT=9999

# constants
DUT_LEASE_MINUTES=120
SERVOD_PORT=9999
IP_POWER_SWITCH_IP="192.168.231.110"
PASSPORT_DOCKER_REGISTRY="us-docker.pkg.dev/cros-passport"
PASSPORT_DOCKER_IMAGE="${PASSPORT_DOCKER_REGISTRY}/passport/passport:latest"
PASSPORT_CONTAINER="passport-dev"
# use multiplexing to keep the tunnels alive for 90 seconds, this allows for
# faster reconnection after disconnection, this cuts down on runtime from > 60s
# to < 20s.
SOCKET_BASE="/tmp/pasit_setup_satlab"
SESSION_INFO_BASE="/tmp/pasit_session_info"
LEASE_CACHE_FILE="/tmp/pasit_leases_cache_$$.txt"
DOCKER_CMD=""

trap "rm -f ${LEASE_CACHE_FILE}" EXIT

function get_ssh_opts() {
  local satlab_ip="$1"
  SSH_OPTS=(-o ControlMaster=auto -o "ControlPath=${SOCKET_BASE}_${satlab_ip}.sock" -o ControlPersist=90)
}


SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

function usage() {
  echo "Usage: pasit_setup_satlab.sh [options]"
  echo "  -d|--dut_hostname: The hostname of the DUT to use for testing."
  echo "  -s|--satlab_ip: The IP of the Satlab to use for testing."
  echo "  -p|--provision: Provision the DUT before leasing (will only run if"
  echo "                  the DUT is not already leased)."
  echo "  -m|--minutes: The number of minutes to lease the DUT for."
  echo "  -c|--config-generate: Generate the config yaml file for the DUT using"
  echo "                  data from shivas pasit topology."
  echo "  --skip-lease: Skip leasing the DUT."
  echo "  --skip-servo-setup: Skip setting up servod container."
  echo "  --port-offset: An integer to offset all the tunnel ports by."
  echo "  --cros: Run the script to test CrOS devices (default is Android)."
  echo "  --sfp: Use this if the DUT is Satlab for Partners enrolled."
  echo "  -f|--force: Force start a session even if there is a port conflict."
  echo "  -r|--recover: Force recovery (disconnect passport switches & EC reset) even if DUT is online.
              (Note: Recovery is already triggered automatically whenever a DUT is offline)."
  echo ""
  echo "Session Management:"
  echo "  --query: List active sessions and their lease status."
  echo "  --release <DUT|all>: Abandon lease and close tunnel for a DUT or all."
  echo ""
  echo "Example:"
  echo "  pasit_setup_satlab.sh -d <DUT_HOSTNAME> -s <SATLAB_IP> [-c /path/to/config.yaml]"
  echo "  pasit_setup_satlab.sh --query"
  echo "  pasit_setup_satlab.sh --release <DUT_HOSTNAME>"
  echo ""
  echo "For more instructions see go/write-pasit-test."
  exit 1
}

function set_satlab_ip() {
  local dut="${1}"
  echo "Discovering Satlab IP for ${dut}..."
  SATLAB_IP="$(echo "{ \"bot_id\": \"crossk-${dut}\" }" | prpc call chromeos-swarming.appspot.com swarming.v2.Bots.GetBot | jq -r '.dimensions[] | select(.key == "drone_server") | .value[0]' || true)"

  if [[ -z "${SATLAB_IP}" || "${SATLAB_IP}" == "null" ]]; then
    # Fallback to externalIp if drone_server is not found or is empty
    SATLAB_IP="$(echo "{ \"bot_id\": \"crossk-${dut}\" }" | prpc call chromeos-swarming.appspot.com swarming.v2.Bots.GetBot | jq -r '.dimensions[] | select(.key == "externalIp") | .value[0]' || true)"
  fi

  if [[ -z "${SATLAB_IP}" || "${SATLAB_IP}" == "null" ]]; then
    echo "ERROR: Could not discover Satlab IP for ${dut}."
    exit 1
  fi
  echo "Found Satlab IP: ${SATLAB_IP}"
}

# Function to get lease info from crosfleet
function get_lease_info() {
    local dut=$1
    if ! which crosfleet > /dev/null 2>&1; then
        echo "0" "0"
        return
    fi

    if [[ ! -f "${LEASE_CACHE_FILE}" ]]; then
        crosfleet dut leases 2>/dev/null > "${LEASE_CACHE_FILE}"
    fi

    # Search for the DUT in the leases list
    awk -v dut="$dut" -F'=' '
        BEGIN { lease_id = "0"; mins = "0"; current_dut = "" }
        $1 == "DUT_HOSTNAME" { current_dut = $2 }
        $1 == "MINS_REMAINING" && current_dut == dut { mins = $2 }
        $1 == "LEASE_ID" && current_dut == dut { lease_id = $2 }
        END { print lease_id, mins }
    ' "${LEASE_CACHE_FILE}"
}

## Function to check if SSH mux is alive
function is_ssh_alive() {
    local dut=$1
    local info_file="${SESSION_INFO_BASE}_${dut}.info"
    if [[ ! -f "$info_file" ]]; then
        return 1
    fi
    # Source metadata to get SESSION_SATLAB_IP
    local SESSION_SATLAB_IP
    SESSION_SATLAB_IP="$(grep "SESSION_SATLAB_IP=" "$info_file" | cut -d'=' -f2)"
    local sock="${SOCKET_BASE}_${SESSION_SATLAB_IP}.sock"
    if [[ ! -S "$sock" ]]; then
        return 1
    fi
    ssh -O check -S "$sock" "${SESSION_SATLAB_IP}" 2>/dev/null
    return $?
}

# Function to close a session
function close_session() {
    local dut=$1
    local info_file="${SESSION_INFO_BASE}_${dut}.info"

    if [[ ! -f "$info_file" ]]; then
        echo "No session info found for $dut"
        return 1
    fi

    local SESSION_SATLAB_IP
    SESSION_SATLAB_IP="$(grep "SESSION_SATLAB_IP=" "$info_file" | cut -d'=' -f2)"
    local sock="${SOCKET_BASE}_${SESSION_SATLAB_IP}.sock"

    echo "Closing session for $dut..."
    if [[ -n "$sock" && -S "$sock" ]]; then
        ssh -O exit -S "$sock" "${SESSION_SATLAB_IP}" 2>/dev/null
        echo "Cleanly closed mux session via $sock"
    fi

    rm -f "$sock"
    rm -f "$info_file"
}

function close_session_and_abandon_lease() {
    local dut=$1
    local info_file="${SESSION_INFO_BASE}_${dut}.info"

    # 1. Abandon lease if it exists
    if which crosfleet > /dev/null 2>&1; then
        local lease_info
        read -r -a lease_info <<< "$(get_lease_info "$dut")"
        local lease_id="${lease_info[0]}"
        if [[ "${lease_id}" != "0" ]]; then
            echo "Abandoning lease $lease_id..."
            crosfleet dut abandon -lease-ids="$lease_id" > /dev/null 2>&1
        fi
    fi
    close_session "$dut"
}

function query_sessions() {
    echo "Scanning for active PASIT SSH sessions..."
    echo "==================================================================="
    local files=("${SESSION_INFO_BASE}"_*.info)
    if [[ ! -e "${files[0]}" ]]; then
        echo "No active PASIT sessions found."
        return 0
    fi

    for f in "${files[@]}"; do
        unset SESSION_DUT_HOSTNAME SESSION_SATLAB_IP SESSION_SOCKET SESSION_PID SESSION_CONFIG_FILE
        source "$f"

        echo "DUT Hostname:    $SESSION_DUT_HOSTNAME"
        echo "Satlab IP:       $SESSION_SATLAB_IP"
        echo "Socket:          $SESSION_SOCKET"
        echo "Config:          $SESSION_CONFIG_FILE"

        if is_ssh_alive "$SESSION_DUT_HOSTNAME"; then
            echo "SSH Status:      ALIVE"
        else
            echo "SSH Status:      DEAD (Stale metadata?)"
        fi

        local lease_info
        read -r -a lease_info <<< "$(get_lease_info "$SESSION_DUT_HOSTNAME")"
        local lease_id="${lease_info[0]}"
        local mins="${lease_info[1]}"
        if [[ "${lease_id}" != "0" ]]; then
            echo "Lease ID:        $lease_id"
            echo "Lease Remaining: $mins minutes"
        else
            echo "Lease Remaining: None found"
        fi
        echo "-------------------------------------------------------------------"
    done
}

function check_ssh_access() {
  # shellcheck disable=SC2086
  echo -e "\n\nChecking SSH access to ${SATLAB_IP}..."
  get_ssh_opts "${SATLAB_IP}"
  if ! ssh "${SSH_OPTS[@]}" -o BatchMode=yes "${SATLAB_IP}" "echo 'SSH access successful.'" > /dev/null 2>&1; then
    echo -e "\n\nERROR: Failed to establish SSH connection to ${SATLAB_IP}."
    echo "Please ensure you have passwordless SSH access configured for this Satlab and that the host key is accepted."
    echo "See go/write-pasit-test#enter-satlab-dut for more details."
    exit 1
  fi
  echo "SSH access to ${SATLAB_IP} successful."
}

function check_dependencies() {
  echo -e "\n\nChecking script dependencies..."

  # Check for always required tools
  if ! which adb > /dev/null 2>&1; then
    echo "ERROR: adb command not found. Please ensure adb is installed or you are running from Android build dir that has adb."
    exit 1
  fi

  # Check for tools needed for crosfleet/shivas/provisioning steps
  if [[ "${SKIP_LEASE}" != true || "${SKIP_SETUP_SERVO}" != true || "${PROVISION}" == true ]]; then
    if ! which jq > /dev/null 2>&1; then
      echo "ERROR: jq command not found. Please install jq (e.g., sudo apt install jq)."
      exit 1
    fi

    if ! which shivas > /dev/null 2>&1; then
      echo "ERROR: shivas command not found. Please ensure shivas is installed and on your PATH."
      echo "See go/shivas for installation instructions."
      exit 1
    fi

    if ! which crosfleet > /dev/null 2>&1; then
      echo "ERROR: crosfleet command not found. Please ensure crosfleet is installed and on your PATH."
      echo "See go/crosfleet-cli for installation instructions."
      exit 1
    fi
  fi
  echo "All required dependencies found."
}

function run_command_on_satlab_ignore_error() {
  # runs command on satlab in a bash shell so that we get env vars
  # and path as if we were running command from interactive shell
  # this assumes that no variable expanision is needed on the remote
  # ssh shell
  get_ssh_opts "${SATLAB_IP}"
  ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" -t "bash -l -c '$*'"
}

function run_command_on_satlab() {
  # runs command on satlab in a bash shell so that we get env vars
  # and path as if we were running command from interactive shell
  # this assumes that no variable expanision is needed on the remote
  # ssh shell
  run_command_on_satlab_ignore_error $@
  if [[ $? -ne 0 ]]; then
    echo -e "\n\nERROR: Failed to run command on Satlab ${SATLAB_IP}: $*"
    exit 1
  fi
}

function check_session_conflicts() {
    local NEW_DUT=$1
    local NEW_OFFSET=$2
    local FORCE=$3

    # 1. Check for existing session with the SAME DUT
    local SAME_DUT_FILE="${SESSION_INFO_BASE}_${NEW_DUT}.info"
    if [[ -e "${SAME_DUT_FILE}" ]]; then
        echo "Auto-cleaning existing session for ${NEW_DUT}..."
        close_session "${NEW_DUT}"
    fi

    # 2. Check for port conflicts (same port, different DUT)
    for f in "${SESSION_INFO_BASE}"_*.info; do
        if [[ -e "$f" ]]; then
            unset SESSION_DUT_HOSTNAME SESSION_PORT_OFFSET SESSION_SOCKET
            source "$f"
            if [[ "${SESSION_PORT_OFFSET}" == "${NEW_OFFSET}" && "${SESSION_DUT_HOSTNAME}" != "${NEW_DUT}" ]]; then
                if is_ssh_alive "${SESSION_DUT_HOSTNAME}"; then
                    echo "ERROR: Port offset ${NEW_OFFSET} is already in use by ${SESSION_DUT_HOSTNAME}."
                    if [[ "${FORCE}" != true ]]; then
                        echo "Use --force to override or release the other session first."
                        exit 1
                    else
                        echo "Forcing takeover of port offset ${NEW_OFFSET}..."
                        close_session "${SESSION_DUT_HOSTNAME}"
                    fi
                else
                    echo "Cleaning up stale session for ${SESSION_DUT_HOSTNAME} with same port offset..."
                    close_session "${SESSION_DUT_HOSTNAME}"
                fi
            fi
        fi
    done
}

function setup_tunnel() {
  # close any existing sessions for the DUT
  close_session "${DUT_HOSTNAME}"

  # background tunnel to the DUT
  if [[ ! -z "${SERVO_IP}" ]]; then
    SERVO_TUNNEL="-L ${SERVOD_TUNNEL_PORT}:${SERVO_IP}:${SERVOD_PORT}"
  fi

  local DUT_TUNNEL
  if [[ "${CROS_TESTING}" == true ]]; then
    DUT_TUNNEL=("-L" "${DUT_SSH_TUNNEL_PORT}:${DUT_HOSTNAME}:22")
  else
    DUT_TUNNEL=("-L" "${DUT_ADB_TUNNEL_PORT}:${DUT_HOSTNAME}:5555")
  fi

  local SERVO_TUNNEL_ARGS=()
  if [[ -n "${SERVO_IP}" ]]; then
    SERVO_TUNNEL_ARGS=("-L" "${SERVOD_TUNNEL_PORT}:${SERVO_IP}:${SERVOD_PORT}")
  fi

  get_ssh_opts "${SATLAB_IP}"
  SSH_CMD=(ssh -fNT \
    "${DUT_TUNNEL[@]}" \
    -L "${PASSPORT_TUNNEL_PORT}:${PASSPORT_IP}:8300" \
    -L "${IP_POWER_SWITCH_TUNNEL_PORT}:${IP_POWER_SWITCH_IP}:80" \
    "${SSH_OPTS[@]}" \
    "${SERVO_TUNNEL_ARGS[@]}" \
    "${SATLAB_IP}")

  echo "Starting SSH tunnel to ${SATLAB_IP}: "
  echo "Running: ${SSH_CMD[*]}"
  "${SSH_CMD[@]}"

  if [[ $? -ne 0 ]]; then
    echo -e "\n\nERROR: Failed to start SSH tunnel to ${SATLAB_IP}"
    exit 1
  fi
  echo "SSH tunnel to ${DUT_HOSTNAME} started"
  # Write session info for ssh_manager.sh
  SESSION_INFO_FILE="${SESSION_INFO_BASE}_${DUT_HOSTNAME}.info"
  cat <<EOF > "${SESSION_INFO_FILE}"
SESSION_DUT_HOSTNAME=${DUT_HOSTNAME}
SESSION_SATLAB_IP=${SATLAB_IP}
SESSION_SOCKET=${SOCKET_BASE}_${SATLAB_IP}.sock
SESSION_PORT_OFFSET=${PORT_OFFSET}
SESSION_PID=$!
SESSION_CONFIG_FILE=${CONFIG_OUTPUT_FILE}
EOF
}

function start_passport() {
  echo -e "\n\nStarting passport container..."
  # don't use the run_command_on_satlab function in this function because
  # there is too much quoting going on and it will mess up the command parsing
  get_ssh_opts "${SATLAB_IP}"
  DOCKER_CMD="$(ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" which docker)"
  if [[ -z "${DOCKER_CMD}" ]]; then
    DOCKER_CMD="/usr/local/bin/docker"
    echo -e "defaulting to satlab docker path ${DOCKER_CMD}"
  fi
  # stop any existing passport container
  ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" "${DOCKER_CMD}" rm -f "${PASSPORT_CONTAINER}" > /dev/null 2>&1
  # login to docker registry
  if ! ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" "${DOCKER_CMD} exec -i compose sh -c \
      'cat /home/satlab/keys/pubsub-key-do-not-delete.json \
      | /usr/local/bin/docker login -u _json_key --password-stdin\
       ${PASSPORT_DOCKER_REGISTRY}'"; then
    echo "ERROR: failed to login to docker registry, are you running this script on a satlab?"
    exit 1
  fi
  if ! ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" "${DOCKER_CMD} exec -i compose sh -c \
      \"/usr/local/bin/docker pull ${PASSPORT_DOCKER_IMAGE}\""; then
    echo "ERROR: failed to pull latest passport docker image"
    exit 1
  fi
  # start container
  echo -e "\n\nStarting passport container ${PASSPORT_DOCKER_IMAGE}..."
  if ! ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" "${DOCKER_CMD}" run \
    -d \
    --rm \
    --name "${PASSPORT_CONTAINER}" \
    --privileged \
    -p 8300:8300 \
    "${PASSPORT_DOCKER_IMAGE}" ; then
    echo "ERROR: failed to start passport container"
    exit 1
  fi

  PASSPORT_IP="$(ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" "${DOCKER_CMD}" inspect -f \
    '{{range.NetworkSettings.Networks}}{{.IPAddress}}{{end}}' \
    "${PASSPORT_CONTAINER}")"
  if [[ $? -ne 0 || -z "${PASSPORT_IP}" ]]; then
    echo -e "\n\nERROR: Failed to get Passport container IP."
    exit 1
  fi
}

function setup_servo() {
  local SERVO_CONTAINER_NAME
  local DUT_INFO_FILE

  echo -e "\n\nStarting servod container..."
  SERVO_CONTAINER_NAME="${DUT_HOSTNAME}-docker_servod"

  echo "Setting up servod for ${DUT_HOSTNAME}..."
  echo "SERVO_CONTAINER_NAME: ${SERVO_CONTAINER_NAME}"

  run_command_on_satlab_ignore_error satlab servod stop \
    -service-account-json /home/satlab/keys/pubsub-key-do-not-delete.json \
    -host "${DUT_HOSTNAME}" > /dev/null 2>&1
  if ! run_command_on_satlab satlab servod start \
    -service-account-json /home/satlab/keys/pubsub-key-do-not-delete.json \
    -host "${DUT_HOSTNAME}"; then
    echo -e "\n\nFailed to start servod for ${DUT_HOSTNAME}"
    exit 1
  fi

  get_ssh_opts "${SATLAB_IP}"
  SERVO_IP="$(ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" /usr/local/bin/docker inspect -f '{{range.NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "${SERVO_CONTAINER_NAME}")"
  if [[ $? -ne 0 || -z "${SERVO_IP}" ]]; then
    echo -e "\n\nERROR: Failed to get Servod container IP."
    exit 1
  fi
  echo "SERVO_IP: ${SERVO_IP}"
}

function crosfleet_dut_info() {
  echo -e "\n\nGetting DUT info from crosfleet for ${DUT_HOSTNAME}..."
  local DUT_INFO_FILE
  DUT_INFO_FILE="$(mktemp)"
  if ! crosfleet dut info -json "${DUT_HOSTNAME}" > "${DUT_INFO_FILE}"; then
    echo -e "\n\nFailed to get DUT info from crosfleet for ${DUT_HOSTNAME}"
    exit 1
  fi
  BOARD="$(jq -r '.DUTs[].Machine.chromeosMachine.buildTarget' "${DUT_INFO_FILE}")"
  MODEL="$(jq -r '.DUTs[].Machine.chromeosMachine.model' "${DUT_INFO_FILE}")"
  POOL="$(jq -r '.. | .pools?[0] | select(. != null)' "${DUT_INFO_FILE}")"
  rm "${DUT_INFO_FILE}"
  if [[ -z "${BOARD}" ]]; then
    echo -e "\n\nFailed to get board for ${DUT_HOSTNAME}"
    exit 1
  fi
  if [[ -z "${MODEL}" ]]; then
    echo -e "\n\nFailed to get model for ${DUT_HOSTNAME}"
    exit 1
  fi
  if [[ -z "${POOL}" ]]; then
    echo -e "\n\nFailed to get pool for ${DUT_HOSTNAME}"
    exit 1
  fi
}

function recover_dut() {
  echo -e "\n\n--- Starting DUT Recovery ---"
  get_ssh_opts "${SATLAB_IP}"

  if [[ -z "${DOCKER_CMD}" ]]; then
    DOCKER_CMD="$(ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" which docker 2>/dev/null || echo /usr/local/bin/docker)"
  fi
  local DOCKER_BIN="${DOCKER_CMD}"

  if [[ "${SKIP_SETUP_SERVO}" == true ]]; then
    echo "Servod setup was skipped; running servod setup for recovery..."
    setup_servo
  fi

  echo "1. Disconnecting all Passport switches..."
  if ! ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" "${DOCKER_BIN} exec ${PASSPORT_CONTAINER} /usr/bin/cros-passport switches disable"; then
    echo "WARNING: Disconnecting passport switches failed or passport container uninitialized."
  fi

  echo "2. Resetting DUT via Servo EC..."
  local SERVO_CONTAINER_NAME="${DUT_HOSTNAME}-docker_servod"
  if ! ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" "${DOCKER_BIN} exec ${SERVO_CONTAINER_NAME} dut-control -- cold_reset:on" 2>/dev/null && \
     ! ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" "${DOCKER_BIN} exec ${SERVO_CONTAINER_NAME} dut-control cold_reset:on" 2>/dev/null; then
    echo "WARNING: Failed to send cold_reset:on via servo."
  fi

  sleep 1

  local reset_off_success=false
  for attempt in {1..3}; do
    if ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" "${DOCKER_BIN} exec ${SERVO_CONTAINER_NAME} dut-control -- cold_reset:off" 2>/dev/null || \
       ssh "${SSH_OPTS[@]}" "${SATLAB_IP}" "${DOCKER_BIN} exec ${SERVO_CONTAINER_NAME} dut-control cold_reset:off" 2>/dev/null; then
      reset_off_success=true
      break
    fi
    sleep 1
  done

  if [[ "${reset_off_success}" != true ]]; then
    echo "WARNING: Failed to release cold_reset:off via servo after 3 attempts!"
  fi

  if [[ "${CROS_TESTING}" == true ]]; then
    echo "3. Waiting for DUT to reboot and reconnect via SSH..."
    for i in {1..30}; do
      sleep 2
      echo -e "Attempting SSH connection ($i/30)..."
      if ssh -p "${DUT_SSH_TUNNEL_PORT}" -o BatchMode=yes -o StrictHostKeyChecking=no root@localhost "echo ALIVE" > /dev/null 2>&1; then
        echo "CrOS DUT ${DUT_HOSTNAME} recovered successfully!"
        return 0
      fi
    done
  else
    echo "3. Waiting for DUT to reboot and reconnect via ADB..."
    for i in {1..30}; do
      sleep 2
      echo -e "Attempting ADB connection ($i/30)..."
      adb disconnect "localhost:${DUT_ADB_TUNNEL_PORT}" > /dev/null 2>&1 || true
      adb connect "localhost:${DUT_ADB_TUNNEL_PORT}" > /dev/null 2>&1 || true
      if timeout 5 adb -s "localhost:${DUT_ADB_TUNNEL_PORT}" shell getprop ro.build.fingerprint > /dev/null 2>&1; then
        echo "DUT ${DUT_HOSTNAME} recovered successfully!"
        echo -e "\n\nReady to run Android tests on DUT with adb serial localhost:${DUT_ADB_TUNNEL_PORT}..."
        echo "see go/write-pasit-test for more details."
        return 0
      fi
    done
  fi

  echo "ERROR: Failed to recover DUT ${DUT_HOSTNAME} after EC reset."
  exit 1
}

function adb_connect_and_dut_info() {
  echo -e "\n\nConnecting to DUT ${DUT_HOSTNAME} via ADB..."
  if ! adb connect "localhost:${DUT_ADB_TUNNEL_PORT}"; then
    echo -e "\n\nFailed to connect to DUT ${DUT_HOSTNAME} via ADB, attempting recovery..."
    recover_dut
    return $?
  fi
  for i in {1..5}; do
    sleep 2
    echo -e "Getting fingerprint for ${DUT_HOSTNAME}..."
    if adb -s "localhost:${DUT_ADB_TUNNEL_PORT}" shell getprop ro.build.fingerprint; then
      return 0
    fi
  done
  echo "Failed to get fingerprint for ${DUT_HOSTNAME} after 5 attempts."
  echo "DUT appears offline, attempting recovery..."
  recover_dut
  return $?
}

function generate_config() {
  if [[ -z "${CONFIG_OUTPUT_FILE}" ]]; then
    return
  fi
  if [[ -f "${CONFIG_OUTPUT_FILE}" ]] && grep -q "# MANUAL_EDIT" "${CONFIG_OUTPUT_FILE}"; then
    echo "Config file ${CONFIG_OUTPUT_FILE} has manual edits. Skipping generation."
    return
  fi
  TOPOLOGY_CONVERTER_CMD="topology_converter"
  if [[ -x ${SCRIPT_DIR}/topology_converter ]]; then
    # allow using prebuilt binary from shared prebuilt dir
    TOPOLOGY_CONVERTER_CMD="${SCRIPT_DIR}/topology_converter"
  elif  ! which topology_converter; then
    if [[ -z "${ANDROID_BUILD_TOP}" ]]; then
      echo -e "\n\n-c flag was provided and topology_converter is not installed"
      echo -e "\tEnsure this script is run from the android checkout directory,"
      echo -e "\tand ensure that the lunch command has been run to setup the environment"
      exit 1
    fi
    echo "Building topology_converter..."
    m topology_converter
    if [[ $? -ne 0 ]]; then
      echo -e "\n\nERROR: Failed to build topology_converter."
      exit 1
    fi
  fi
  echo -e "\n\nGenerating config yaml file for ${DUT_HOSTNAME}..."
  SHIVAS_JSON_FILE="$(mktemp --suffix .json)"
  if ! shivas get peripheral-pasit-host -dut "${DUT_HOSTNAME}" -json > "${SHIVAS_JSON_FILE}"; then
    echo -e "\n\nFailed to get pasit topology info from shivas for ${DUT_HOSTNAME}"
    exit 1
  fi
  if [[ "$(wc -l "${SHIVAS_JSON_FILE}" | awk '{print $1}')" -lt 6 ]]; then
    echo -e "\n\Not enough data in shivas pasit topology for ${DUT_HOSTNAME}"
    cat "${SHIVAS_JSON_FILE}"
    exit 1
  fi

  if ! "${TOPOLOGY_CONVERTER_CMD}" convert -i "${SHIVAS_JSON_FILE}" -o "${CONFIG_OUTPUT_FILE}"; then
    echo -e "\n\nFailed to generate config yaml file for ${DUT_HOSTNAME}"
    exit 1
  fi
  rm "${SHIVAS_JSON_FILE}"
  sed -i -e '/^\s*powerUnitHostname:/,/^\s*powerUnitOutlet:/ { /^\s*port:/d; }' \
    -e "/^\s*powerUnitHostname:/,/^\s*address:/c\            powerUnitHostname:\n              address: 127.0.0.1\n              port: ${IP_POWER_SWITCH_TUNNEL_PORT}" "${CONFIG_OUTPUT_FILE}"
  if [[ "${PORT_OFFSET}" -ne 0 ]]; then
    echo "Updating ports in config file with offset ${PORT_OFFSET}..."
    sed -i "s/5555/${DUT_ADB_TUNNEL_PORT}/g" "${CONFIG_OUTPUT_FILE}"
    sed -i "s/8300/${PASSPORT_TUNNEL_PORT}/g" "${CONFIG_OUTPUT_FILE}"
    sed -i "s/9999/${SERVOD_TUNNEL_PORT}/g" "${CONFIG_OUTPUT_FILE}"
  fi
  if [[ "${CROS_TESTING}" == true ]]; then
    echo "Modifying config file for CROS testing..."
    sed -i "s/AndroidDevice:.*/CrosDevice:\n    - hostname: localhost\n      custom_ssh_port: ${DUT_SSH_TUNNEL_PORT}/" "${CONFIG_OUTPUT_FILE}"
  fi
}

function lease_dut() {
  echo -e "\n\nChecking if DUT ${DUT_HOSTNAME} is leased..."
  #check that DUT is leased and if not lease it
  local lease_info
  read -r -a lease_info <<< "$(get_lease_info "${DUT_HOSTNAME}")"
  local lease_id="${lease_info[0]}"
  if [[ "${lease_id}" -eq 0 ]]; then
    if [[ "${PROVISION}" == true ]]; then
      RUN_TYPE="suite"
      local OS_SPECIFIC_ARGS=("-desktop" "-test-name-includes" "tradefed.cts.CtsJvmtiRunTest1911HostTestCases" "crosfleet-placeholder")
      if [[ "${CROS_TESTING}" == true ]]; then
        RUN_TYPE="test"
        OS_SPECIFIC_ARGS=("-harness" "tast" "example.Pass")
      fi
      echo -e "\n\nDUT ${DUT_HOSTNAME} is not leased, provisioning before leasing ...\n\n"
      crosfleet run "${RUN_TYPE}" \
        -board "${BOARD}" \
        -pool "${POOL}" \
        -dims "dut_name:${DUT_HOSTNAME}" \
        "${OS_SPECIFIC_ARGS[@]}"
      if [[ $? -ne 0 ]]; then
        echo -e "\n\nERROR: Failed to provision DUT ${DUT_HOSTNAME}."
        exit 1
      fi
      echo -e "\n\nDUT ${DUT_HOSTNAME} is not leased, waiting 3 minutes for provisioning to start before leasing ..."
      sleep 180
    fi
    echo -e "\n\nDUT ${DUT_HOSTNAME} is not leased, leasing now..."
    crosfleet dut lease -minutes "${DUT_LEASE_MINUTES}" -host "${DUT_HOSTNAME}"
    if [[ $? -ne 0 ]]; then
      echo -e "\n\nERROR: Failed to lease DUT ${DUT_HOSTNAME}."
      exit 1
    fi
  fi
}

# parse the arguments
while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      usage
      ;;
    --cros)
      CROS_TESTING=true
      shift
      ;;
    -d|--dut_hostname)
      DUT_HOSTNAME="$2"
      shift; shift
      ;;
    -s|--satlab_ip)
      SATLAB_IP="$2"
      shift; shift
      ;;
    -p|--provision)
      PROVISION=true
      shift
      ;;
    -m|--minutes)
      DUT_LEASE_MINUTES="$2"
      shift; shift
      ;;
    -c|--config-generate)
      CONFIG_OUTPUT_FILE="$2"
      shift; shift
      ;;
    --skip-lease)
      SKIP_LEASE=true
      shift
      ;;
    --skip-servo-setup)
      SKIP_SETUP_SERVO=true
      shift
      ;;
    --port-offset)
      PORT_OFFSET="$2"
      shift; shift
      ;;
    --sfp)
      SFP=true
      shift
      ;;
    -f|--force)
      FORCE=true
      shift
      ;;
    -r|--recover)
      RECOVER=true
      shift
      ;;
    --query)
      QUERY_ONLY=true
      shift
      ;;
    --release)
      RELEASE_TARGET="$2"
      shift; shift
      ;;
    *)
      echo "Unknown option: $1"
      exit 1
      ;;
  esac
done

if [[ "${QUERY_ONLY}" == true ]]; then
  query_sessions
  exit 0
fi

if [[ -n "${RELEASE_TARGET}" ]]; then
    if [[ "${RELEASE_TARGET}" == "all" ]]; then
        for f in "${SESSION_INFO_BASE}"_*.info; do
            if [[ -e "$f" ]]; then
                unset SESSION_DUT_HOSTNAME
                source "$f"
                close_session_and_abandon_lease "$SESSION_DUT_HOSTNAME"
            fi
        done
    else
        close_session_and_abandon_lease "${RELEASE_TARGET}"
    fi
    exit 0
fi

if [[ -z "${DUT_HOSTNAME}" ]]; then
  usage
fi

if [[ "${SFP}" == true ]]; then
  export SHIVAS_NAMESPACE=os-partner
  SKIP_LEASE=true
  echo "Warning cannot lease or provision DUTs for Satlab for Partners enrolled, skipping these steps."
fi

if [[ -z "${SATLAB_IP}" ]]; then
  set_satlab_ip "${DUT_HOSTNAME}"
fi

if [[ "${PORT_OFFSET}" -ne 0 ]]; then
  echo "Using port offset: ${PORT_OFFSET}"
  DUT_ADB_TUNNEL_PORT=$((DUT_ADB_TUNNEL_PORT + PORT_OFFSET))
  PASSPORT_TUNNEL_PORT=$((PASSPORT_TUNNEL_PORT + PORT_OFFSET))
  DUT_SSH_TUNNEL_PORT=$((DUT_SSH_TUNNEL_PORT + PORT_OFFSET))
  IP_POWER_SWITCH_TUNNEL_PORT=$((IP_POWER_SWITCH_TUNNEL_PORT + PORT_OFFSET))
  SERVOD_TUNNEL_PORT=$((SERVOD_TUNNEL_PORT + PORT_OFFSET))
fi

check_session_conflicts "${DUT_HOSTNAME}" "${PORT_OFFSET}" "${FORCE}"
check_dependencies
# Check SSH access early
check_ssh_access

if [[ "${SKIP_LEASE}" != true || "${PROVISION}" == true ]]; then
  # if we are not doing these steps then we can skip the crosfleet call
  # since we won't need the DUT info for anything else this removes the need
  # for crosfleet and shivas commands
  crosfleet_dut_info
  echo "Setting up DUT board: ${BOARD}, model: ${MODEL}, pool: ${POOL}"
fi

if [[ "${RECOVER}" == true ]]; then
  SKIP_SETUP_SERVO=false
fi

if [[ "${SKIP_LEASE}" != true ]]; then
  lease_dut
fi
generate_config
start_passport
if [[ "${SKIP_SETUP_SERVO}" != true ]]; then
  setup_servo
fi
setup_tunnel
if [[ "${RECOVER}" == true ]]; then
  echo "Force recovery requested via --recover flag..."
  recover_dut
elif [[ "${CROS_TESTING}" == true ]]; then
  echo -e "\n\nChecking SSH connectivity for CrOS tests on DUT with ssh localhost:${DUT_SSH_TUNNEL_PORT}..."
  if ! ssh -p "${DUT_SSH_TUNNEL_PORT}" -o BatchMode=yes -o StrictHostKeyChecking=no root@localhost "echo ALIVE" > /dev/null 2>&1; then
    echo "CrOS DUT appears offline, attempting recovery..."
    recover_dut
  fi
  echo -e "\n\nReady to run CrOS tests on DUT with ssh localhost:${DUT_SSH_TUNNEL_PORT}..."
else
  adb_connect_and_dut_info
  echo -e "\n\nReady to run Android tests on DUT with adb serial localhost:${DUT_ADB_TUNNEL_PORT}..."
  echo "see go/write-pasit-test for more details."
fi