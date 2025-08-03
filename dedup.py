import os
import glob
import hashlib

def compute_file_hash(file_path):
    """Compute the SHA-256 hash of a file."""
    hash_sha256 = hashlib.sha256()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hash_sha256.update(chunk)
    return hash_sha256.hexdigest()

def process_files(file_pattern, output_name):
    """Check file contents, retain one if identical, report error if different."""
    files = glob.glob(file_pattern)
    if not files:
        return  # No files to process

    file_hashes = {}
    for file in files:
        file_hash = compute_file_hash(file)
        file_hashes[file] = file_hash

    unique_hashes = set(file_hashes.values())
    
    if len(unique_hashes) == 1:
        # All files are the same
        first_file = files[0]
        os.rename(first_file, output_name)
        
        # Remove other files
        for file in files[1:]:
            os.remove(file)
    else:
        # Files are different
        raise ValueError(f"Files with pattern '{file_pattern}' have different contents.")

def main(directory="."):
    """Main function to process required files."""
    os.chdir(directory)  # Change to the specified directory

    try:
        process_files("build/cubin_hashes_*.txt", "build/cubin_hashes.txt")
        process_files("build/function_lookups_*.txt", "build/function_lookups.txt")
        print("Files processed successfully.")
    except ValueError as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
