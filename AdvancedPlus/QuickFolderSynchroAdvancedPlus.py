#!/usr/bin/env python3
"""QuickFolderSynchro.py
Synchronizes two folders (source and destination) making the destination identical to the source.
Parallelizes top-level subdirectories across multiple processes while centralizing
asynchronous logging into a single C++ LogFileWriter singleton instance in the parent process.
"""

import sys
import os
import shutil
import signal
import threading
import multiprocessing as mp

import LogFileWriter

SCRIPT_NAME = os.path.basename(sys.argv[0])

# Shared IPC primitives (initialized in main() and passed to child processes)
global_log_queue = None
stop_requested = None


class AppError(Exception):
    """Base exception for application errors."""

    def __init__(self, message, error_code=-1):
        super().__init__(message)
        self.message = message
        self.errno = error_code

    def __str__(self):
        if self.errno is not None:
            return f"AppError [code {self.errno}]: {self.message}"
        return f"AppError: {self.message}"


def create_empty_stats():
    """Returns a fresh statistics dictionary."""
    return {
        "src_total_items": 0,
        "src_files": 0,
        "src_dirs": 0,
        "copied_existing": 0,
        "not_copied_existing": 0,
        "copied_new": 0,
        "dst_total_items": 0,
        "dst_files": 0,
        "dst_dirs": 0,
        "dst_deleted_files": 0,
        "dst_deleted_dirs": 0,
        "dst_deleted_total": 0,
    }


def is_stop_requested():
    """Safely checks if termination was requested across parent or child processes."""
    return stop_requested is not None and stop_requested.is_set()


def log_listener_worker(log_queue):
    """Runs in a background thread inside the parent process to feed the single C++ logger."""
    while True:
        record = log_queue.get()
        if record is None:  # Sentinel value to shut down the listener cleanly
            break

        level = record[0]
        if level == "INFO":
            _, msg, script_name, line, print_console = record
            LogFileWriter.Writer.LOG_INFO(msg, script_name, line, print_console)
        elif level == "ERROR":
            _, msg, caller, line = record
            LogFileWriter.Writer.LOG_ERROR(msg, caller, line)


def log_info(msg, print_console=False):
    """Sends INFO logs to the centralized queue (or falls back directly to C++)."""
    line = sys._getframe(1).f_lineno
    if global_log_queue is not None:
        global_log_queue.put(("INFO", msg, SCRIPT_NAME, line, print_console))
    else:
        LogFileWriter.Writer.LOG_INFO(msg, SCRIPT_NAME, line, print_console)


def log_error(msg, func_name=None):
    """Sends ERROR logs to the centralized queue (or falls back directly to C++)."""
    frame = sys._getframe(1)
    caller = func_name if func_name else frame.f_code.co_name
    if global_log_queue is not None:
        global_log_queue.put(("ERROR", msg, caller, frame.f_lineno))
    else:
        LogFileWriter.Writer.LOG_ERROR(msg, caller, frame.f_lineno)


def handle_exception(error, exit_app=False):
    """Logs exceptions safely via centralized logger without crashing on missing errno."""
    err_code = getattr(error, "errno", None)
    code_msg = f" Error Code: {err_code}" if isinstance(err_code, int) else " (No numeric error code)"
    full_msg = f"Error detected: {error} |{code_msg}"

    print(full_msg, file=sys.stderr)
    try:
        log_error(full_msg, func_name="handle_exception")
    except Exception as log_err:
        print(f"Error writing to C++ error log: {log_err}", file=sys.stderr)

    if exit_app:
        sys.exit(err_code if isinstance(err_code, int) else -1)


def signal_handler(sig, frame):
    """Sets the shared stop event in the parent process so all workers exit gracefully."""
    sig_name = signal.Signals(sig).name
    msg = f"Signal {sig_name} ({sig}) received. Finishing current operations and saving logs..."
    print(f"\n{msg}")
    try:
        log_info(msg, print_console=False)
    except Exception as e:
        handle_exception(e, exit_app=False)

    if stop_requested is not None:
        stop_requested.set()

def sync_directories(source_dir, target_dir, stats, is_root=True, recurse=True):
    """Synchronizes source_dir into target_dir.
    When recurse=False, collects top-level subdirectories without recursing into them,
    allowing the caller to dispatch them to separate worker processes.
    """
    if is_stop_requested():
        return []

    log_info(f"SYNCING: '{source_dir}' -> '{target_dir}'")

    # Create target subdirectory if it does not exist (only allowed in non-root steps)
    if not os.path.exists(target_dir):
        if not is_root:
            log_info(f"Target directory '{target_dir}' does not exist, created.", print_console=True)
            os.makedirs(target_dir, exist_ok=True)
        else:
            raise AppError(f"The destination directory '{target_dir}' does not exist.", 4)

    # 1. Traverse SOURCE to copy new/updated files and collect subdirectories
    subdirs_to_process = []
    valid_target_names = set()
    table = str.maketrans("[]", "--")

    try:
        source_items = sorted(os.listdir(source_dir))
    except Exception as e:
        handle_exception(e, exit_app=False)
        return []

    for item in source_items:
        if is_stop_requested():
            return []

        try:
            stats["src_total_items"] += 1
            src_path = os.path.join(source_dir, item)

            # Sanitize square brackets for the target name safely without altering source
            target_name = item.translate(table)
            if item != target_name:
                log_info(f"Item '{item}' contains square brackets, mapped to '{target_name}' in target.", print_console=True)

            valid_target_names.add(target_name)
            dst_path = os.path.join(target_dir, target_name)

            if os.path.isdir(src_path):
                stats["src_dirs"] += 1
                subdirs_to_process.append((src_path, dst_path))
            else:
                stats["src_files"] += 1
                src_size = os.path.getsize(src_path)
                src_mtime = os.path.getmtime(src_path)

                if os.path.exists(dst_path):
                    dst_size = os.path.getsize(dst_path)
                    dst_mtime = os.path.getmtime(dst_path)

                    # Compare size and modification time (allowing tiny float precision differences)
                    if src_size == dst_size and abs(src_mtime - dst_mtime) < 1e-4:
                        log_info(f"SKIPPED (identical): {src_path}", print_console=False)
                        stats["not_copied_existing"] += 1
                    else:
                        log_info(f"COPIED (updated): {src_path} -> {dst_path}", print_console=True)
                        shutil.copy2(src_path, dst_path)
                        stats["copied_existing"] += 1
                else:
                    log_info(f"COPIED (new): {src_path} -> {dst_path}", print_console=True)
                    shutil.copy2(src_path, dst_path)
                    stats["copied_new"] += 1

        except AppError as e:
            handle_exception(e, exit_app=True)
        except Exception as e:
            handle_exception(e, exit_app=False)

    # 2. Traverse TARGET to remove files/directories that no longer exist in SOURCE
    try:
        target_items = sorted(os.listdir(target_dir))
    except Exception as e:
        handle_exception(e, exit_app=False)
        return subdirs_to_process

    for item in target_items:
        if is_stop_requested():
            return []

        try:
            stats["dst_total_items"] += 1
            dst_path = os.path.join(target_dir, item)
            is_dir = os.path.isdir(dst_path)

            if is_dir:
                stats["dst_dirs"] += 1
            else:
                stats["dst_files"] += 1

            if item not in valid_target_names:
                stats["dst_deleted_total"] += 1
                if is_dir:
                    stats["dst_deleted_dirs"] += 1
                    log_info(f"DELETED ORPHAN DIRECTORY: {dst_path}", print_console=True)
                    shutil.rmtree(dst_path)
                else:
                    stats["dst_deleted_files"] += 1
                    log_info(f"DELETED ORPHAN FILE: {dst_path}", print_console=True)
                    os.remove(dst_path)

        except AppError as e:
            handle_exception(e, exit_app=True)
        except Exception as e:
            handle_exception(e, exit_app=False)

    # 3. Recursively process subdirectories if requested
    if recurse:
        for src_sub, dst_sub in subdirs_to_process:
            if is_stop_requested():
                return []
            sync_directories(src_sub, dst_sub, stats, is_root=False, recurse=True)

    return subdirs_to_process


def init_child_process(log_queue, stop_event):
    """Initializes shared IPC primitives inside each spawned worker process."""
    global global_log_queue, stop_requested
    global_log_queue = log_queue
    stop_requested = stop_event
    # Ignore SIGINT in worker processes so only the parent handles Ctrl+C cleanly
    signal.signal(signal.SIGINT, signal.SIG_IGN)


def process_subfolder_worker(folder_pair):
    """Worker entrypoint executed in a separate process for each top-level folder."""
    src_sub, dst_sub = folder_pair
    local_stats = create_empty_stats()
    sync_directories(src_sub, dst_sub, local_stats, is_root=False, recurse=True)
    return local_stats

def main():
    global global_log_queue, stop_requested

    writer_instance = None
    listener_thread = None

    try:
        # 1. Start the C++ async log worker ONCE in the parent process
        writer_instance = LogFileWriter.Writer.get_instance()
        writer_instance.start_worker()
    except Exception as e:
        print(f"Warning: Could not initialize C++ LogFileWriter ({e}).", file=sys.stderr)

    # 2. Set up IPC Manager, centralized log queue, and shared stop event
    manager = mp.Manager()
    global_log_queue = manager.Queue()
    stop_requested = manager.Event()

    # 3. Start background listener thread in the parent process
    listener_thread = threading.Thread(
        target=log_listener_worker,
        args=(global_log_queue,),
        daemon=True
    )
    listener_thread.start()

    # Register graceful signal handlers in the parent process
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        if len(sys.argv) != 3:
            raise AppError("Wrong arguments. Usage: QuickFolderSynchro.py <source_dir> <target_dir>", 1)

        source_dir = sys.argv[1]
        target_dir = sys.argv[2]

        log_info(f"SOURCE Directory: {source_dir}", print_console=False)
        log_info(f"TARGET Directory: {target_dir}", print_console=False)

        # User confirmation
        resp = input(f"Confirm that '{target_dir}' is correct? Answer Yes to continue, No to cancel: ").strip()
        while resp != "Yes":
            if resp == "No":
                raise AppError("Aborted by user: destination directory not confirmed.", 2)
            resp = input(f"Confirm that '{target_dir}' is correct? Answer Yes to continue, No to cancel: ").strip()

        if not os.path.exists(source_dir):
            raise AppError(f"The source directory '{source_dir}' does not exist.", 3)

        if not os.path.exists(target_dir):
            raise AppError(f"The destination directory '{target_dir}' does not exist.", 4)

        stats = create_empty_stats()

        # 4. Sync root-level files and collect top-level subdirectories without recursing yet
        top_level_subdirs = sync_directories(source_dir, target_dir, stats, is_root=True, recurse=False)

        # 5. Dispatch each top-level subdirectory to a worker process
        if top_level_subdirs and not is_stop_requested():
            num_workers = min(len(top_level_subdirs), os.cpu_count() or 1)
            log_info(
                f"Dispatching {len(top_level_subdirs)} top-level folders across {num_workers} worker processes...",
                print_console=True
            )

            with mp.Pool(
                processes=num_workers,
                initializer=init_child_process,
                initargs=(global_log_queue, stop_requested)
            ) as pool:
                child_stats_list = pool.map(process_subfolder_worker, top_level_subdirs)

            # Aggregate statistics returned by all worker processes
            for child_stats in child_stats_list:
                for key in stats:
                    stats[key] += child_stats[key]

        # Summary report
        log_info("==========================================", print_console=True)
        log_info("GLOBAL SYNCHRONIZATION SUMMARY", print_console=True)
        log_info("==========================================", print_console=True)
        log_info(f"Source items scanned: {stats['src_total_items']} ({stats['src_files']} files, {stats['src_dirs']} dirs)", print_console=True)
        log_info(f"Files copied (new): {stats['copied_new']}", print_console=True)
        log_info(f"Files updated (overwritten): {stats['copied_existing']}", print_console=True)
        log_info(f"Files skipped (unchanged): {stats['not_copied_existing']}", print_console=True)
        log_info(f"Target items scanned: {stats['dst_total_items']} ({stats['dst_files']} files, {stats['dst_dirs']} dirs)", print_console=True)
        log_info(f"Orphan items deleted from target: {stats['dst_deleted_total']} ({stats['dst_deleted_files']} files, {stats['dst_deleted_dirs']} dirs)", print_console=True)

        if is_stop_requested():
            log_info("Process interrupted by signal. Exiting safely.", print_console=True)
            sys.exit(130)

    except AppError as e:
        handle_exception(e, exit_app=True)
    except Exception as e:
        handle_exception(e, exit_app=True)
    finally:
        # 6. Graceful shutdown: drain the log queue completely before freezing C++ logger
        if global_log_queue is not None and listener_thread is not None:
            global_log_queue.put(None)
            listener_thread.join()

        if writer_instance is not None:
            try:
                writer_instance.freeze()
            except Exception as e:
                print(f"Error freezing C++ LogFileWriter: {e}", file=sys.stderr)


if __name__ == "__main__":
    mp.freeze_support()  # Ensures safe execution if frozen with PyInstaller on Windows
    main()
