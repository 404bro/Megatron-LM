#!/bin/bash

# Runs the "175B" parameter model

source "$(dirname "$0")/config.sh"

rm -rf ${CHECKPOINT_PATH}/*
pkill server

torchrun ${DISTRIBUTED_ARGS[@]} ${MAIN_PROGRAM} \
    ${GPT_MODEL_ARGS[@]} \
    ${TRAINING_ARGS[@]} \
    ${MODEL_PARALLEL_ARGS[@]} \
    ${DATA_ARGS[@]} \
    ${EVAL_AND_LOGGING_ARGS[@]}
