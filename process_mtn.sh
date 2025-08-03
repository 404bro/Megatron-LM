#!/bin/bash

python3 dedup.py # generate function_lookups.txt & cubin_hashes.txt
python3 copy_triton_cubin.py # copy triton-dump cubins to ./build/triton_cubin
python3 process_cubin_info.py # get kernel params by cuobjdump and generate kninfo.txt
python3 triton_kninfo_gen.py # generate triton_kninfo.cc