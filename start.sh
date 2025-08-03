#!/bin/bash

# ==============================================================================
# Configuration
# ==============================================================================

source "$(dirname "$0")/config.sh"

# -- Main Program and Logs --
STDERR_LOG_FILE="megatron_stderr.log"
NCCL_LOG_LEVEL="WARN"
# COMPUTE_SANITIZER='compute-sanitizer'

FCCL_BASE_PATH="${MTN_WORKSPACE}/fccl"
FLEXIBLE_CCL_LIB_PATH="${FCCL_BASE_PATH}/lib/flexible-ccl/build/lib"
NCCL_BOOTSTRAP_LIB_PATH="${FCCL_BASE_PATH}/lib/nccl-bootstrap/build"

PROXY_HOME="${MTN_WORKSPACE}/LLM-Train-Fault-Tolerance"
PRELOAD_PROXY_LIB="${PROXY_HOME}/build/libproxy.so"
PRELOAD_BOOTSTRAP_LIB="${NCCL_BOOTSTRAP_LIB_PATH}/libnccl-bootstrap.so"
PRELOAD_FCCL_LIB="${FLEXIBLE_CCL_LIB_PATH}/libnccl.so"

SERVER_EXECUTABLE="${MTN_WORKSPACE}/LLM-Train-Fault-Tolerance/build/server"

# ==============================================================================
# Pre-run Cleanup
# ==============================================================================

# Kill stray processes from previous runs, ignore errors.
echo "Killing stray processes..."
pkill server || true
pkill python3 || true
pkill python3.12 || true

# Clear shared memory.
echo "Cleaning up /dev/shm/..."
rm -rf /dev/shm/* || true

# Clear logs and checkpoints from previous runs.
echo "Cleaning up logs and checkpoints..."
rm -rf *.log
rm -rf ${CHECKPOINT_PATH}/* || true

# Add custom libraries to the dynamic linker path.
export LD_LIBRARY_PATH=`pwd`:${FLEXIBLE_CCL_LIB_PATH}:${NCCL_BOOTSTRAP_LIB_PATH}:${LD_LIBRARY_PATH}


# ==============================================================================
# Main Execution and Orchestration
# ==============================================================================

echo "Starting torchrun for Megatron with ${GPUS_PER_NODE} processes..."
echo "Standard error will be logged to ${STDERR_LOG_FILE}"

# Run torchrun and pipe its stdout to a handler block for real-time orchestration.
# Stderr is redirected to a log file. Custom libraries are preloaded.
NCCL_DEBUG=${NCCL_LOG_LEVEL} \
LD_PRELOAD=${PRELOAD_PROXY_LIB}:${PRELOAD_BOOTSTRAP_LIB}:${PRELOAD_FCCL_LIB} \
torchrun ${DISTRIBUTED_ARGS[@]} ${MAIN_PROGRAM} \
    ${GPT_MODEL_ARGS[@]} \
    ${TRAINING_ARGS[@]} \
    ${MODEL_PARALLEL_ARGS[@]} \
    ${DATA_ARGS[@]} \
    ${EVAL_AND_LOGGING_ARGS[@]} 2> ${STDERR_LOG_FILE} | {

    # Initialize state-tracking variables.
    pids=()
    servers_launched=false
    echo "Waiting for events from program output..."

    # Process torchrun's stdout line by line.
    while IFS= read -r line; do
        # Mirror program output to the console.
        echo "$line"

        # Phase 1: Initial server launch.
        # This block runs only until all initial servers are launched.
        if [[ "$servers_launched" == false && "$line" == *"client PID:"* ]]; then
            # Extract client PID and add it to the list.
            pid=$(echo "$line" | awk '{print $3}')
            if [[ -n "$pid" ]]; then
                pids+=("$pid")
                echo "--> Collected PID: ${pid} (${#pids[@]}/${GPUS_PER_NODE})"
            fi

            # Once all client PIDs are collected, launch one server for each.
            if [[ "${#pids[@]}" -ge "$GPUS_PER_NODE" ]]; then
                echo "All PIDs collected. Launching servers..."
                servers_launched=true # Prevent this block from running again.

                # Sort PIDs for consistent server ordering.
                mapfile -t sorted_pids < <(printf "%s\n" "${pids[@]}" | sort -n)
                echo "Sorted client PIDs: (${sorted_pids[*]})"

                # Launch servers and track their PIDs.
                server_pids=()
                for (( i=0; i<${#sorted_pids[@]}; i++ )); do
                    client_pid=${sorted_pids[$i]}
                    log_file="${i}.log"
                    echo "Starting server for client PID ${client_pid} -> ${log_file}"
                    NCCL_DEBUG=${NCCL_LOG_LEVEL} ${COMPUTE_SANITIZER} ${SERVER_EXECUTABLE} "${client_pid}" 2> "${log_file}" &
                    server_pids+=($!)
                done
                echo "Server PIDs: (${server_pids[*]})"
            fi

        # Phase 2: Handle server restart requests.
        elif [[ "$line" == *"waiting server to restart and connect to client"* ]]; then
            # Extract the client PID that triggered the restart.
            pid_to_restart=$(echo "$line" | awk '{print $NF}')

            if [[ -n "$pid_to_restart" ]]; then
                # Find the server corresponding to the client PID.
                found_index=-1
                for i in "${!sorted_pids[@]}"; do
                   if [[ "${sorted_pids[$i]}" == "${pid_to_restart}" ]]; then
                       found_index="$i"
                       break
                   fi
                done

                # If found, kill the old server and start a new one.
                if [[ "$found_index" -ne -1 ]]; then
                    old_server_pid=${server_pids[$found_index]}
                    echo "--> Restarting server for client PID ${pid_to_restart} (old server PID: ${old_server_pid})"

                    kill "${old_server_pid}"
                    wait "${old_server_pid}" 2>/dev/null # Suppress "terminated" message.

                    # Relaunch the server with the same parameters.
                    log_file="${found_index}.log"
                    NCCL_DEBUG=${NCCL_LOG_LEVEL} ${SERVER_EXECUTABLE} "${pid_to_restart}" 2> "r_${log_file}" &
                    new_server_pid=$!

                    # Update the tracked server PID.
                    server_pids[$found_index]=${new_server_pid}
                    echo "--> New server started with PID ${new_server_pid}. Current server PIDs: (${server_pids[*]})"
                else
                    echo "--> ERROR: Could not find server for client PID ${pid_to_restart}."
                fi
            fi
        fi
    done
}

echo "Script execution finished."
