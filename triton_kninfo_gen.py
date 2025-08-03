#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path
from typing import List, Tuple

# --- C++ Code Templates ---

# Template for the C++ header file (kninfo.h)
# MODIFIED: Changed module_seq to modpath_seq and modhash_seq.
#           Renamed module_seq_size to g_num_modules.
HEADER_TEMPLATE = """\
#pragma once

#include <cstddef>
#include <array>
#include <unordered_map>
#include <cstring> // For strcmp

// C-style struct definition for kernel information, matching the project's definition.
#define KN_PATH_SZ 1024
#define KN_PARAM_NUM 32

typedef struct __attribute__((aligned(32))) KnInfo {{
  char mod_path[KN_PATH_SZ];
  size_t num_params;
  size_t param_size[KN_PARAM_NUM];
}} KnInfo;

// Custom hash and equal functors for C-style strings (const char*).
struct CStrHash {{
  size_t operator()(const char* str) const {{
    size_t hash = 5381;
    int c;
    while ((c = *str++)) {{
      hash = ((hash << 5) + hash) + c; // hash * 33 + c
    }}
    return hash;
  }}
}};

struct CStrEqual {{
  bool operator()(const char* a, const char* b) const {{
    return strcmp(a, b) == 0;
  }}
}};


// Extern declarations for global kernel data pools.
// The actual definitions are in the generated .cpp file.
extern const std::array<KnInfo, {kninfo_pool_size}> triton_kninfo_pool;

// MODIFICATION: Replaced module_seq with separate path and hash arrays.
// The size is declared separately and defined in the source file.
extern const size_t g_num_modules;
extern const char* const modpath_seq[];
extern const char* const modhash_seq[];

extern const std::unordered_map<const char*, const char*, CStrHash, CStrEqual> mod2name;

// Declaration for the map from module hash to KnInfo pointer.
extern const std::unordered_map<const char*, const KnInfo*, CStrHash, CStrEqual> mod2kninfo;
"""

# Template for the C++ source file (triton_kninfo.cc.cpp)
# MODIFIED: Changed module_seq definition to modpath_seq and modhash_seq.
#           Renamed module_seq_size to g_num_modules.
SOURCE_TEMPLATE = """\
#include "kninfo.h"
#include <array>
#include <unordered_map>

// Definition of the kernel information pool.
// This data is generated from kninfo.txt and matches the KnInfo C-style struct.
const std::array<KnInfo, {kninfo_pool_size}> triton_kninfo_pool = {{{{
{kninfo_pool_data}
}}}};

// MODIFICATION: Definition of module path and hash sequences as C-style arrays.
// These are generated from cubin_hashes.txt.
const char* const modpath_seq[] = {{
{modpath_seq_data}
}};

const char* const modhash_seq[] = {{
{modhash_seq_data}
}};

// The size is calculated at compile time from one of the arrays.
// Both arrays must have the same size.
const size_t g_num_modules = sizeof(modpath_seq) / sizeof(modpath_seq[0]);


// Definition of the module hash to function name map.
// This data is generated from function_lookups.txt.
const std::unordered_map<const char*, const char*, CStrHash, CStrEqual> mod2name = {{{{
{mod2name_data}
}}}};

// Definition of the module hash to KnInfo pointer map.
// The key is the module hash string (from kninfo.txt).
// The value is a pointer to the corresponding KnInfo struct in triton_kninfo_pool.
const std::unordered_map<const char*, const KnInfo*, CStrHash, CStrEqual> mod2kninfo = {{{{
{mod2kninfo_data}
}}}};
"""

# Constants from the C/C++ header, used for validation
KN_PATH_SZ = 1024
KN_PARAM_NUM = 32

def parse_kninfo_file(file_path: Path) -> List[Tuple[str, List[int]]]:
    """Parses the kninfo.txt file."""
    kninfo_data = []
    print(f"Parsing kninfo file: {file_path}")
    with file_path.open('r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split(',')
            # The format is func_name,hash_str,param1,param2,...
            # We need the hash_str (parts[1]) and the params (parts[2:]).
            hash_str = parts[1]
            params = [int(p) for p in parts[2:]]
            kninfo_data.append((hash_str, params))
    print(f"  Found {len(kninfo_data)} kernel entries.")
    return kninfo_data

def parse_hashes_file(file_path: Path) -> List[str]:
    """Parses the cubin_hashes.txt file."""
    hashes = []
    print(f"Parsing hashes file: {file_path}")
    with file_path.open('r') as f:
        for line in f:
            line = line.strip()
            if line:
                hashes.append(line)
    print(f"  Found {len(hashes)} module hashes.")
    return hashes

def parse_lookups_file(file_path: Path) -> List[Tuple[str, str]]:
    """Parses the function_lookups.txt file."""
    lookup_data = []
    print(f"Parsing function lookups file: {file_path}")
    with file_path.open('r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split(',')
            if len(parts) == 2:
                # The map is from module hash (key) to function name (value).
                # file format: func_name,mod_hash
                func_name, mod_hash = parts[0].strip(), parts[1].strip()
                lookup_data.append((mod_hash, func_name))
    print(f"  Found {len(lookup_data)} function lookup entries.")
    return lookup_data

def generate_kninfo_pool_cpp(kninfo_data: List[Tuple[str, List[int]]], cubin_dir: Path) -> str:
    """Generates the C++ initializer list for the C-style KnInfo struct array."""
    lines = []
    for hash_str, params in kninfo_data:
        # Construct the absolute path to the cubin file
        cubin_path = (cubin_dir / f"{hash_str}.cubin").resolve()
        
        # Validate path and parameter counts against C struct limits
        if len(str(cubin_path)) + 1 > KN_PATH_SZ:
            print(f"Error: Path for hash {hash_str} is too long for mod_path array.", file=sys.stderr)
            sys.exit(1)
        if len(params) > KN_PARAM_NUM:
            print(f"Error: Number of params for hash {hash_str} exceeds KN_PARAM_NUM.", file=sys.stderr)
            sys.exit(1)

        # Format parameters for C++ initializer list
        params_str = ", ".join(map(str, params))
        
        # Generate the initializer for the C-style struct.
        line = f'    {{"{cubin_path}", {len(params)}, {{{params_str}}}}},'
        lines.append(line)
    return "\n".join(lines)

# MODIFICATION: Renamed from generate_module_seq_cpp
def generate_modpath_seq_cpp(hashes: List[str], cubin_dir: Path) -> str:
    """Generates the C++ initializer list for modpath_seq."""
    lines = []
    for hash_str in hashes:
        cubin_path = (cubin_dir / f"{hash_str}.cubin").resolve()
        line = f'    "{cubin_path}",'
        lines.append(line)
    return "\n".join(lines)

# NEW: Function to generate the C++ initializer list for modhash_seq.
def generate_modhash_seq_cpp(hashes: List[str]) -> str:
    """Generates the C++ initializer list for modhash_seq."""
    lines = []
    for hash_str in hashes:
        line = f'    "{hash_str}",'
        lines.append(line)
    return "\n".join(lines)


def generate_mod2name_map_cpp(lookup_data: List[Tuple[str, str]]) -> str:
    """Generates the C++ initializer list for the mod2name unordered_map."""
    lines = []
    for mod_hash, func_name in lookup_data:
        # Format: {key, value} -> {"mod_hash", "func_name"}
        line = f'    {{"{mod_hash}", "{func_name}"}},'
        lines.append(line)
    return "\n".join(lines)

def generate_mod2kninfo_map_cpp(kninfo_data: List[Tuple[str, List[int]]]) -> str:
    """
    Generates the C++ initializer list for the mod2kninfo unordered_map.
    The list maps a module hash string to a pointer to its corresponding
    KnInfo struct within the triton_kninfo_pool array.
    """
    lines = []
    # The order of `kninfo_data` corresponds to the order of elements
    # in the `triton_kninfo_pool` array. We can use enumerate to get the index.
    for i, (hash_str, _) in enumerate(kninfo_data):
        # Format: {key, value} -> {"hash_str", &triton_kninfo_pool[index]}
        line = f'    {{"{hash_str}", &triton_kninfo_pool[{i}]}},'
        lines.append(line)
    return "\n".join(lines)


def main():
    """Main function to drive the code generation."""
    parser = argparse.ArgumentParser(
        description="Generate C++ kernel info source files from Triton metadata.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "--kninfo-file",
        type=Path,
        default=Path("./build/kninfo.txt"),
        help="Path to the kernel info file (default: ./build/kninfo.txt)"
    )
    parser.add_argument(
        "--hashes-file",
        type=Path,
        default=Path("./build/cubin_hashes.txt"),
        help="Path to the cubin hashes file (default: ./build/cubin_hashes.txt)"
    )
    parser.add_argument(
        "--function-lookups-file",
        type=Path,
        default=Path("./build/function_lookups.txt"),
        help="Path to the function lookups file (default: ./build/function_lookups.txt)"
    )
    parser.add_argument(
        "--cubin-dir",
        type=Path,
        default=Path("./build/triton_cubin"),
        help="Directory containing the .cubin files (default: ./build/triton_cubin)"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("./build"),
        help="Directory to save the generated C++ files (default: ./build)"
    )
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    
    header_path = args.output_dir / "kninfo.h"
    source_path = args.output_dir / "triton_kninfo.cc.cpp"

    try:
        kninfo_data = parse_kninfo_file(args.kninfo_file)
        hashes_data = parse_hashes_file(args.hashes_file)
        lookups_data = parse_lookups_file(args.function_lookups_file)

        kninfo_pool_cpp = generate_kninfo_pool_cpp(kninfo_data, args.cubin_dir)
        # MODIFICATION: Generate data for the two new arrays.
        modpath_seq_cpp = generate_modpath_seq_cpp(hashes_data, args.cubin_dir)
        modhash_seq_cpp = generate_modhash_seq_cpp(hashes_data)
        mod2name_map_cpp = generate_mod2name_map_cpp(lookups_data)
        mod2kninfo_map_cpp = generate_mod2kninfo_map_cpp(kninfo_data)


        # Generate Header File
        print(f"\nGenerating header file: {header_path}")
        header_content = HEADER_TEMPLATE.format(
            kninfo_pool_size=len(kninfo_data)
        )
        with header_path.open('w') as f:
            f.write(header_content)
        print("  Header file generated successfully.")

        # Generate Source File
        print(f"Generating source file: {source_path}")
        # MODIFICATION: Pass data for the new arrays to the template.
        source_content = SOURCE_TEMPLATE.format(
            kninfo_pool_size=len(kninfo_data),
            kninfo_pool_data=kninfo_pool_cpp,
            modpath_seq_data=modpath_seq_cpp,
            modhash_seq_data=modhash_seq_cpp,
            mod2name_data=mod2name_map_cpp,
            mod2kninfo_data=mod2kninfo_map_cpp
        )
        with source_path.open('w') as f:
            f.write(source_content)
        print("  Source file generated successfully.")

    except FileNotFoundError as e:
        print(f"Error: Input file not found - {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"An unexpected error occurred: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
