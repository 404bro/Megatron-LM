#!/bin/bash

# =================================================================
#               Shared Training Configuration
# =================================================================
# This file contains shared settings for distributed training,
# model architecture, paths, and hyperparameters.
# Source this file in your main training scripts.
# =================================================================

export MTN_WORKSPACE=/home/liuyz25/mtn-workspace
export MTN=${MTN_WORKSPACE}/Megatron-LM

export CUDA_DEVICE_MAX_CONNECTIONS=1
export TRITON_ALWAYS_COMPILE=1
export TRITON_KERNEL_DUMP=1
export TRITON_DUMP_DIR=${MTN}/build/triton_dump
export TRITON_KERNEL_OVERRIDE=1
export TRITON_OVERRIDE_DIR=${MTN}/build/triton_override

MAIN_PROGRAM="pretrain_gpt.py"

GPUS_PER_NODE=2
MASTER_ADDR=localhost
MASTER_PORT=6000
NUM_NODES=1
NODE_RANK=0
WORLD_SIZE=$(($GPUS_PER_NODE*$NUM_NODES))

CHECKPOINT_PATH=${MTN_WORKSPACE}/ckpt
TENSORBOARD_LOGS_PATH=${MTN_WORKSPACE}/tensorboard
VOCAB_FILE=${MTN_WORKSPACE}/dataset/vocab.json
MERGE_FILE=${MTN_WORKSPACE}/dataset/merges.txt
DATA_PATH=${MTN_WORKSPACE}/dataset/my-gpt2_text_document

DISTRIBUTED_ARGS=(
    --nproc_per_node $GPUS_PER_NODE 
    --nnodes $NUM_NODES 
    --master_addr $MASTER_ADDR 
    --master_port $MASTER_PORT
)

GPT_MODEL_ARGS=(
    --num-layers 8
    --hidden-size 2048
    --num-attention-heads 16
    --seq-length 2048
    --max-position-embeddings 2048
)

TRAINING_ARGS=(
    --micro-batch-size 1 
    --global-batch-size 64
    --train-iters 5
    --weight-decay 0.1 
    --adam-beta1 0.9 
    --adam-beta2 0.95 
    --init-method-std 0.006 
    --clip-grad 1.0 
    --fp16
    --lr 6.0e-5 
    --lr-decay-style cosine 
    --min-lr 6.0e-6
    --lr-warmup-fraction .001 
    --lr-decay-iters 430000 
    --initial-loss-scale 65536
)

MODEL_PARALLEL_ARGS=(
	--tensor-model-parallel-size 1
	--pipeline-model-parallel-size 2
)

DATA_ARGS=(
    --data-path $DATA_PATH 
    --vocab-file $VOCAB_FILE 
    --merge-file $MERGE_FILE 
    --split 949,50,1
)

EVAL_AND_LOGGING_ARGS=(
    --log-interval 1
    --save-interval 1000000 
    --eval-interval 1000000 
    --eval-iters 1
    --tensorboard-dir $TENSORBOARD_LOGS_PATH 
)