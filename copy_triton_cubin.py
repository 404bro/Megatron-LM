import os
import hashlib
import shutil
import argparse

def djb2_hash(data: bytes, length: int) -> str:
    """
    Calculates a 64-bit DJB2 hash for the given byte string.
 
    This function is the Python equivalent of the C++ implementation.
 
    Args:
        data: The input byte string.
        length: The number of bytes from the start of the data to hash.
 
    Returns:
        A 16-character hex string representing the 64-bit hash.
        Returns "null_data" if the input data is None or empty.
    """
    if not data:
        return "null_data"
 
    # DJB2 hash initial value.
    hash_val = 5381
 
    # A 64-bit mask to ensure the behavior is identical to C++'s uint64_t.
    # Python integers have arbitrary precision, so we need to simulate
    # 64-bit unsigned integer overflow.
    mask = 0xFFFFFFFFFFFFFFFF
 
    # Determine the number of bytes to process.
    # This prevents an IndexError if the requested length is greater than the data's length.
    num_bytes_to_process = min(length, len(data))
 
    # Apply the DJB2 algorithm: hash = (hash * 33) + byte
    for i in range(num_bytes_to_process):
        # The core DJB2 calculation
        hash_val = (((hash_val << 5) + hash_val) + data[i]) & mask
 
    # Format the 64-bit hash as a 16-character, zero-padded hex string.
    return f"{hash_val:016x}"

def copy_and_rename_cubin_files(input_dir: str, output_dir: str):
    """Copy and rename .cubin files from input_dir to output_dir."""
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)  # Create output directory if it doesn't exist

    # Walk through the directory
    for root, _, files in os.walk(input_dir):
        for file in files:
            if file.endswith('.cubin'):
                file_path = os.path.join(root, file)

                # Read the first 1024 bytes
                with open(file_path, 'rb') as f:
                    data = f.read(1024)
                
                # Compute the DJB2 hash
                hash_name = djb2_hash(data, len(data))
                
                # Create the new filename
                new_file_name = f"{hash_name}.cubin"
                new_file_path = os.path.join(output_dir, new_file_name)

                # Copy the .cubin file to the new location with the new name
                shutil.copyfile(file_path, new_file_path)
                print(f"Copied {file_path} to {new_file_path}")

def main():
    parser = argparse.ArgumentParser(description='Copy and rename .cubin files.')
    parser.add_argument('--input_dir', type=str, default='./build/triton_dump', help='Input directory')
    parser.add_argument('--output_dir', type=str, default='./build/triton_cubin', help='Output directory')
    args = parser.parse_args()

    copy_and_rename_cubin_files(args.input_dir, args.output_dir)

if __name__ == "__main__":
    main()
