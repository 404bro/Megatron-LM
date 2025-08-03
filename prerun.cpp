#include <iostream>
#include <fstream>
#include <vector>
#include <string>
#include <unordered_map>
#include <mutex>
#include <sstream>
#include <iomanip>
#include <functional>
#include <dlfcn.h>
#include <cuda.h>
#include <string.h> // For strcmp
#include <cstdio>   // For fprintf, stderr
#include <unistd.h> // For getpid

// Define the length of the cubin prefix to be hashed.
#define HASH_PREFIX_LEN 1024

// Use a namespace to avoid polluting the global scope.
namespace prerun {

// Function pointers to the real CUDA driver APIs.
// These will be populated by our dlsym interceptor.
static CUresult (*real_cuModuleLoadData)(CUmodule*, const void*) = nullptr;
static CUresult (*real_cuModuleGetFunction)(CUfunction*, CUmodule, const char*) = nullptr;

// Pointer to the real dlsym function from libdl.
static void* (*real_dlsym)(void*, const char*) = nullptr;

// Mutex to protect assignments of the real function pointers.
static std::mutex real_ptr_mutex;

// Global PID for consistent usage across the library.
static pid_t process_id = getpid();

/**
 * @class GlobalState
 * @brief Manages the global state for the interception library in a thread-safe manner.
 */
/**
 * @class GlobalState
 * @brief Manages the global state for the interception library in a thread-safe manner.
 *        This version writes data to files immediately upon capture.
 */
class GlobalState {
public:
    static GlobalState& getInstance() {
        static GlobalState instance;
        return instance;
    }
 
    // Writes a hash to the cubin_hashes file immediately.
    void addModuleHash(const std::string& hash) {
        std::lock_guard<std::mutex> lock(mtx);
        if (cubin_hashes_file.is_open()) {
            cubin_hashes_file << hash << std::endl;
        }
    }
 
    // This mapping is still needed to associate a function with its module's hash.
    void mapModuleToHash(CUmodule module, const std::string& hash) {
        std::lock_guard<std::mutex> lock(mtx);
        module_to_hash[module] = hash;
    }
 
    // Looks up a module's hash and writes the function name and hash to the function_lookups file immediately.
    void addFunctionLookup(const std::string& func_name, CUmodule module) {
        std::lock_guard<std::mutex> lock(mtx);
        auto it = module_to_hash.find(module);
        if (it != module_to_hash.end()) {
            if (function_lookups_file.is_open()) {
                // Write in "func_name,hash" format.
                function_lookups_file << func_name << "," << it->second << std::endl;
            }
        }
    }
 
private:
    // The constructor now opens the output files.
    GlobalState() {
        std::string cubin_filename = "build/cubin_hashes_" + std::to_string(process_id) + ".txt";
        cubin_hashes_file.open(cubin_filename, std::ios::out | std::ios::trunc);
        if (!cubin_hashes_file.is_open()) {
            fprintf(stderr, "[Pre-run Interceptor PID:%d] Error: Failed to open %s for writing.\n", process_id, cubin_filename.c_str());
        }
 
        std::string func_filename = "build/function_lookups_" + std::to_string(process_id) + ".txt";
        function_lookups_file.open(func_filename, std::ios::out | std::ios::trunc);
        if (!function_lookups_file.is_open()) {
            fprintf(stderr, "[Pre-run Interceptor PID:%d] Error: Failed to open %s for writing.\n", process_id, func_filename.c_str());
        }
    }
 
    // The destructor closes the file handles.
    ~GlobalState() {
        if (cubin_hashes_file.is_open()) {
            cubin_hashes_file.close();
        }
        if (function_lookups_file.is_open()) {
            function_lookups_file.close();
        }
    }
 
    GlobalState(const GlobalState&) = delete;
    GlobalState& operator=(const GlobalState&) = delete;
 
    std::mutex mtx;
    // The map is still required to correlate functions to their module hashes.
    std::unordered_map<CUmodule, std::string> module_to_hash;
    // File streams for direct writing.
    std::ofstream cubin_hashes_file;
    std::ofstream function_lookups_file;
};

/**
 * @brief Calculates a 64-bit DJB2 hash for the given data.
 * @param data A pointer to the raw byte data.
 * @param length The number of bytes to hash.
 * @return A 16-character hex string representing the 64-bit hash.
 *         Returns "null_data" if the input pointer is null.
 */
std::string calculate_djb2_hash(const void* data, size_t length) {
    if (!data) {
        return "null_data";
    }
 
    // DJB2 hash initial value.
    uint64_t hash = 5381;
 
    const unsigned char* p = static_cast<const unsigned char*>(data);
 
    // DJB2 algorithm: hash = (hash * 33) + c
    for (size_t i = 0; i < length; ++i) {
        hash = ((hash << 5) + hash) + p[i]; // hash * 33 + c
    }
 
    // Format the 64-bit hash value as a 16-character zero-padded hex string.
    std::stringstream ss;
    ss << std::hex << std::setfill('0') << std::setw(sizeof(uint64_t) * 2) << hash;
    return ss.str();
}

// Function to initialize the real dlsym pointer.
void initialize_dlsym() {
    real_dlsym = (void* (*)(void*, const char*))dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.2.5");
    if (!real_dlsym) {
        fprintf(stderr, "[Pre-run Interceptor PID:%d] Critical Error: Failed to get real dlsym pointer.\n", process_id);
        exit(1);
    }
}

} // namespace prerun

// Library constructor: initialize the real dlsym pointer.
__attribute__((constructor))
void prerun_constructor() {
    fprintf(stderr, "[Pre-run Interceptor PID:%d] Constructor: Library loaded and initializing.\n", prerun::process_id);
    prerun::initialize_dlsym();
    fprintf(stderr, "[Pre-run Interceptor PID:%d] Constructor: Real dlsym pointer has been acquired.\n", prerun::process_id);
}

// Library destructor: writes out the JSON files with PID in filename.
__attribute__((destructor))
void prerun_destructor() {
    fprintf(stderr, "[Pre-run Interceptor PID:%d] Destructor: Library unloading. Captured data has been written to .txt files.\n", prerun::process_id);
}

// The C-style interface for the intercepted functions.
extern "C" {

// Our custom cuModuleLoadData interceptor.
CUresult cuModuleLoadData(CUmodule* module, const void* image) {
    fprintf(stderr, "[Pre-run Interceptor PID:%d] ==> Intercepted cuModuleLoadData.\n", prerun::process_id);

    if (!prerun::real_cuModuleLoadData) {
        fprintf(stderr, "[Pre-run Interceptor PID:%d] Error: real_cuModuleLoadData is not initialized. dlsym hook may have failed.\n", prerun::process_id);
        return CUDA_ERROR_UNKNOWN;
    }

    std::string hash = prerun::calculate_djb2_hash(image, HASH_PREFIX_LEN);
    fprintf(stderr, "[Pre-run Interceptor PID:%d]     Calculated cubin hash: %s\n", prerun::process_id, hash.c_str());
    prerun::GlobalState::getInstance().addModuleHash(hash);

    fprintf(stderr, "[Pre-run Interceptor PID:%d]     Calling real cuModuleLoadData...\n", prerun::process_id);
    CUresult result = prerun::real_cuModuleLoadData(module, image);
    fprintf(stderr, "[Pre-run Interceptor PID:%d]     Real cuModuleLoadData returned result code: %d\n", prerun::process_id, result);

    if (result == CUDA_SUCCESS && module) {
        prerun::GlobalState::getInstance().mapModuleToHash(*module, hash);
        fprintf(stderr, "[Pre-run Interceptor PID:%d]     Mapped module handle %p to hash %s\n", prerun::process_id, (void*)*module, hash.c_str());
    }

    return result;
}

// Our custom cuModuleGetFunction interceptor.
CUresult cuModuleGetFunction(CUfunction* hfunc, CUmodule hmod, const char* name) {
    if (name == nullptr) name = "<null>"; // Defensive check
    fprintf(stderr, "[Pre-run Interceptor PID:%d] ==> Intercepted cuModuleGetFunction for function: %s\n", prerun::process_id, name);

    if (!prerun::real_cuModuleGetFunction) {
        fprintf(stderr, "[Pre-run Interceptor PID:%d] Error: real_cuModuleGetFunction is not initialized. dlsym hook may have failed.\n", prerun::process_id);
        return CUDA_ERROR_UNKNOWN;
    }

    fprintf(stderr, "[Pre-run Interceptor PID:%d]     Calling real cuModuleGetFunction for '%s'...\n", prerun::process_id, name);
    CUresult result = prerun::real_cuModuleGetFunction(hfunc, hmod, name);
    fprintf(stderr, "[Pre-run Interceptor PID:%d]     Real cuModuleGetFunction returned result code: %d\n", prerun::process_id, result);

    if (result == CUDA_SUCCESS) {
        prerun::GlobalState::getInstance().addFunctionLookup(name, hmod);
        fprintf(stderr, "[Pre-run Interceptor PID:%d]     Associated function '%s' with module handle %p\n", prerun::process_id, name, (void*)hmod);
    }

    return result;
}

/**
 * @brief The dlsym interceptor function.
 *
 * When the application calls dlsym to find a function, this gets called instead.
 * We check if it's a function we want to intercept. If so, we return a pointer
 * to our own interceptor function. Otherwise, we pass the call to the real dlsym.
 */
void* dlsym(void* handle, const char* symbol) {
    // Prevent recursion when we call dlsym in our constructor.
    if (!prerun::real_dlsym) {
        prerun::initialize_dlsym();
    }
    
    // Intercept cuModuleLoadData
    if (strcmp(symbol, "cuModuleLoadData") == 0) {
        fprintf(stderr, "[Pre-run Interceptor PID:%d] dlsym: Matched 'cuModuleLoadData'. Providing our hook.\n", prerun::process_id);
        // Lazily find and store the real function pointer if we haven't already.
        std::lock_guard<std::mutex> lock(prerun::real_ptr_mutex);
        if (prerun::real_cuModuleLoadData == nullptr) {
            // Use the handle passed to us by the application.
            prerun::real_cuModuleLoadData = (decltype(prerun::real_cuModuleLoadData))prerun::real_dlsym(handle, symbol);
            fprintf(stderr, "[Pre-run Interceptor PID:%d] dlsym: Found and stored real 'cuModuleLoadData' function pointer at %p.\n", prerun::process_id, (void*)prerun::real_cuModuleLoadData);
        }
        return (void*)&cuModuleLoadData; // Return the address of our function.
    }
 
    // Intercept cuModuleGetFunction
    if (strcmp(symbol, "cuModuleGetFunction") == 0) {
        fprintf(stderr, "[Pre-run Interceptor PID:%d] dlsym: Matched 'cuModuleGetFunction'. Providing our hook.\n", prerun::process_id);
        std::lock_guard<std::mutex> lock(prerun::real_ptr_mutex);
        if (prerun::real_cuModuleGetFunction == nullptr) {
             // Use the handle passed to us by the application.
             prerun::real_cuModuleGetFunction = (decltype(prerun::real_cuModuleGetFunction))prerun::real_dlsym(handle, symbol);
             fprintf(stderr, "[Pre-run Interceptor PID:%d] dlsym: Found and stored real 'cuModuleGetFunction' function pointer at %p.\n", prerun::process_id, (void*)prerun::real_cuModuleGetFunction);
        }
        return (void*)&cuModuleGetFunction; // Return the address of our function.
    }
 
    // For any other symbol, just call the real dlsym with the original arguments.
    return prerun::real_dlsym(handle, symbol);
}

} // extern "C"