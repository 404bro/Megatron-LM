#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import os
import re
import subprocess
import sys
from typing import List, Tuple, Optional

# Regex to find all Ordinal and Size pairs for EIATTR_KPARAM_INFO.
# It looks for lines containing "EIATTR_KPARAM_INFO" and then finds the
# "Ordinal" and "Size" values in the subsequent lines of the same info block.
# re.DOTALL allows '.' to match newlines, which is crucial here.
KPARAM_INFO_PATTERN = re.compile(
    r"Attribute:\s+EIATTR_KPARAM_INFO.*?"  # Match the attribute line
    r"Ordinal\s*:\s*(0x[0-9a-fA-F]+)\s+.*?" # Capture Ordinal (hex)
    r"Size\s*:\s*(0x[0-9a-fA-F]+)",         # Capture Size (hex)
    re.DOTALL
)

class CubinProcessor:
    """
    A class to process cubin files based on an input lookup file.
    """

    def __init__(self, cubin_dir: str, verbose: bool = False):
        """
        Initializes the processor.

        Args:
            cubin_dir: The directory containing cubin files.
            verbose: If True, enable detailed debug logging.
        """
        if not os.path.isdir(cubin_dir):
            raise FileNotFoundError(f"Cubin directory not found: {cubin_dir}")
        self.cubin_dir = cubin_dir
        self.verbose = verbose

    def get_param_sizes(self, cubin_hash: str) -> Optional[str]:
        """
        Executes objdump on a cubin file and extracts kernel parameter sizes.

        Args:
            cubin_hash: The hash part of the cubin filename.

        Returns:
            A comma-separated string of parameter sizes, sorted by ordinal,
            or None if processing fails or no params are found.
        """
        cubin_path = os.path.join(self.cubin_dir, f"{cubin_hash}.cubin")

        if not os.path.exists(cubin_path):
            print(f"Warning: Cubin file not found, skipping: {cubin_path}", file=sys.stderr)
            return None

        try:
            cmd = ["cuobjdump", "-elf", cubin_path]
            if self.verbose:
                # Log the command being executed
                print(f"DEBUG: Running command: {' '.join(cmd)}", file=sys.stderr)

            # Execute the objdump command
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True,  # Raises CalledProcessError on non-zero exit codes
                encoding='utf-8'
            )
            
            if self.verbose:
                # Log the full stdout for debugging
                print(f"DEBUG: objdump stdout for {cubin_hash}.cubin:\n--- START OUPUT ---\n{result.stdout}\n--- END OUTPUT ---", file=sys.stderr)

            return self._parse_objdump_output(result.stdout)

        except FileNotFoundError:
            print(f"Error: 'objdump' command not found. Please ensure it is in your PATH.", file=sys.stderr)
            sys.exit(1)
        except subprocess.CalledProcessError as e:
            # This error is critical as it means objdump failed
            print(f"Error: objdump failed for {cubin_path} (Exit code: {e.returncode}).", file=sys.stderr)
            print(f"Stderr: {e.stderr.strip()}", file=sys.stderr)
            return None
        except Exception as e:
            print(f"An unexpected error occurred for {cubin_path}: {e}", file=sys.stderr)
            return None

    def _parse_objdump_output(self, objdump_output: str) -> Optional[str]:
        """
        Parses the stdout of objdump to extract kernel parameter info.
        """
        matches = KPARAM_INFO_PATTERN.findall(objdump_output)

        if not matches:
            # If no matches found, it returns None, triggering the "No parameter info found" message.
            return None

        params: List[Tuple[int, int]] = []
        for ordinal_hex, size_hex in matches:
            params.append((int(ordinal_hex, 16), int(size_hex, 16)))

        params.sort(key=lambda x: x[0])
        size_list = [str(size) for ordinal, size in params]
        return ",".join(size_list)

    def process_lookup_file(self, input_path: str, output_path: str):
        """
        Reads the lookup file, processes each line, and writes to the output file.
        """
        print(f"Processing '{input_path}'...")
        processed_count = 0
        line_count = 0
        try:
            with open(input_path, 'r', encoding='utf-8') as infile, \
                 open(output_path, 'w', encoding='utf-8') as outfile:

                for i, line in enumerate(infile):
                    line_count = i + 1
                    original_line = line.strip()
                    if not original_line or ',' not in original_line:
                        outfile.write(original_line + '\n')
                        continue

                    parts = original_line.split(',')
                    if len(parts) != 2:
                        print(f"Warning: Malformed line {line_count}, writing as-is: {original_line}", file=sys.stderr)
                        outfile.write(original_line + '\n')
                        continue

                    func_name, cubin_hash = parts
                    
                    if self.verbose:
                        print(f"\nINFO: Processing line {line_count}: {func_name}", file=sys.stderr)
                        
                    param_sizes_str = self.get_param_sizes(cubin_hash)

                    if param_sizes_str:
                        new_line = f"{original_line},{param_sizes_str}"
                        outfile.write(new_line + '\n')
                        processed_count += 1
                    else:
                        print(f"Info: No parameter info found for '{func_name}', writing original line.", file=sys.stderr)
                        outfile.write(original_line + '\n')
                        
                    print(f"  Lines processed: {line_count}", end='\r')

        except FileNotFoundError:
            print(f"Error: Input file not found at '{input_path}'", file=sys.stderr)
            sys.exit(1)
        
        print(f"\nProcessing complete. Total lines: {line_count}. Kernels updated: {processed_count}.")
        print(f"Output written to '{output_path}'")


def main():
    """
    Main function to parse command-line arguments and run the processor.
    """
    parser = argparse.ArgumentParser(
        description="Parse objdump output for cubin files to extract kernel parameter sizes.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    # ... (arguments are the same as before) ...
    parser.add_argument(
        '-i', '--input-file',
        default='./build/function_lookups.txt',
        help="Path to the input file containing function names and cubin hashes."
    )
    parser.add_argument(
        '-o', '--output-file',
        default='./build/kninfo.txt',
        help="Path to the output file for the results."
    )
    parser.add_argument(
        '-d', '--cubin-dir',
        default='./build/triton_cubin',
        help="Directory where the .cubin files are located."
    )
    # NEW: Add a verbose flag for debugging
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',  # Makes it a flag, e.g., --verbose
        help="Enable detailed debug logging to stderr."
    )
    
    args = parser.parse_args()

    try:
        # Pass the verbose flag to the processor
        processor = CubinProcessor(args.cubin_dir, verbose=args.verbose)
        processor.process_lookup_file(args.input_file, args.output_file)
    except Exception as e:
        print(f"A critical error occurred: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
