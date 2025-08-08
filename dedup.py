import os
import glob
import hashlib
import logging
import re

def setup_logging():
    """Set up basic logging configuration."""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler()
        ]
    )

def compute_file_hash(file_path):
    """Compute the SHA-256 hash of a file."""
    hash_sha256 = hashlib.sha256()
    try:
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_sha256.update(chunk)
    except IOError as e:
        logging.error(f"Could not read file {file_path}: {e}")
        return None
    return hash_sha256.hexdigest()

def process_files(file_pattern, output_name):
    """
    Check file contents, select the one with the smallest PID,
    and rename it, removing others.
    """
    files = glob.glob(file_pattern)
    if not files:
        logging.info(f"No files found for pattern '{file_pattern}'. Skipping.")
        return

    logging.info(f"Processing {len(files)} files for pattern '{file_pattern}'.")

    # Compute hashes for all found files.
    file_hashes = {file: compute_file_hash(file) for file in files}
    # Filter out files that could not be read.
    file_hashes = {f: h for f, h in file_hashes.items() if h is not None}

    if not file_hashes:
        logging.error(f"Could not compute hash for any file matching '{file_pattern}'.")
        return

    # Check for content differences and log a warning if they differ.
    unique_hashes = set(file_hashes.values())
    if len(unique_hashes) > 1:
        logging.warning(f"Files with pattern '{file_pattern}' have different contents.")
    else:
        logging.info(f"All files for pattern '{file_pattern}' are identical.")

    # Find the file with the smallest PID.
    min_pid = float('inf')
    min_pid_file = None
    pid_pattern = re.compile(r'_(\d+)\.txt$')

    for file in file_hashes.keys():
        match = pid_pattern.search(file)
        if match:
            pid = int(match.group(1))
            if pid < min_pid:
                min_pid = pid
                min_pid_file = file
        else:
            logging.warning(f"Could not parse PID from filename: {file}")
    
    if min_pid_file is None:
        logging.error(f"Could not find a file with a valid PID for pattern '{file_pattern}'. No files processed.")
        return

    logging.info(f"Selected file '{min_pid_file}' with the smallest PID ({min_pid}).")
    
    # Keep the file with the smallest PID and remove others.
    try:
        if os.path.lexists(output_name):
            os.remove(output_name)
        os.rename(min_pid_file, output_name)
        logging.info(f"Renamed '{min_pid_file}' to '{output_name}'.")
        
        for file in files:
            if file != min_pid_file:
                os.remove(file)
                logging.info(f"Removed redundant file: '{file}'.")
    except OSError as e:
        logging.error(f"An OS error occurred during file operations: {e}")


def main(directory="."):
    """Main function to process required files."""
    setup_logging()
    logging.info("Starting file processing script.")
    
    # The original design uses chdir, so we'll stick with it for consistency.
    # A try-finally block ensures we return to the original directory.
    original_directory = os.getcwd()
    try:
        os.chdir(directory)
        logging.info(f"Changed directory to '{os.path.abspath(directory)}'.")
    except FileNotFoundError:
        logging.error(f"Directory '{directory}' not found. Aborting.")
        return
    
    try:
        process_files("build/cubin_hashes_*.txt", "build/cubin_hashes.txt")
        process_files("build/function_lookups_*.txt", "build/function_lookups.txt")
        logging.info("File processing completed.")
    except Exception as e:
        logging.error(f"An unexpected error occurred during processing: {e}")
    finally:
        os.chdir(original_directory)
        logging.info(f"Returned to original directory: '{original_directory}'.")


if __name__ == "__main__":
    main()
