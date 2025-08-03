# Makefile for prerun.so interception library

# Compiler
CXX = g++

# Compiler flags:
# -shared: Create a shared library
# -fPIC:   Generate Position-Independent Code, required for shared libraries
# -std=c++17: Use the C++17 standard
# -Wall -Wextra: Enable most compiler warnings
CXXFLAGS = -shared -fPIC -std=c++17 -Wall -Wextra

# Target library name
TARGET = prerun.so

# Source file
SRC = prerun.cpp

# CUDA location (user can override this, e.g., make CUDA_HOME=/path/to/cuda)
CUDA_HOME ?= /usr/local/cuda
# Include path for cuda.h
CUDA_INCLUDE = -I$(CUDA_HOME)/include

# Linker flags:
# -ldl: Link with the dynamic linking library (for dlsym)
LDFLAGS = -ldl

# Default target
all: $(TARGET)

# Rule to build the target library
$(TARGET): $(SRC)
	$(CXX) $(CXXFLAGS) $(CUDA_INCLUDE) -o $@ $^ $(LDFLAGS)
	@echo "Successfully built $(TARGET)"

# A sample rule to demonstrate how to run with LD_PRELOAD
# Usage: make run TARGET_APP=/path/to/your/cuda_program
run: all
ifndef TARGET_APP
	@echo "Usage: make run TARGET_APP=<your_cuda_program_path>"
	@echo "Example: make run TARGET_APP=./vectorAdd"
	@exit 1
endif
	@echo "Running $(TARGET_APP) with LD_PRELOAD=./$(TARGET)..."
	LD_PRELOAD=./$(TARGET) $(TARGET_APP)

.PHONY: all run
