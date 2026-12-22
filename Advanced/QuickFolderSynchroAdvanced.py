#!/usr/bin/env python3
"""QuickFolderSynchro.py
Synchronizes two folders (source and destination) making the destination identical to the source.
Uses native recursion for high performance and cross-platform compatibility (Windows/Linux),
delegating asynchronous logging to the C++ LogFileWriter singleton.
"""

import sys
import os
import shutil
import signal
import atexit

import LogFileWriter

SCRIPT_NAME = os.path.basename(sys.argv[0])

# Global flag to handle graceful shutdown on signals (Ctrl+C / SIGTERM)
stop_requested = False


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


def log_info(msg, print_console=False):
    """Wrapper around C++ LogFileWriter.Writer.LOG_INFO capturing caller line automatically."""
    line = sys._getframe(1).f_lineno
    LogFileWriter.Writer.LOG_INFO(msg, SCRIPT_NAME, line, print_console)


def log_error(msg, func_name=None):
    """Wrapper around C++ LogFileWriter.Writer.LOG_ERROR capturing caller info automatically."""
    frame = sys._getframe(1)
    caller = func_name if func_name else frame.f_code.co_name
    LogFileWriter.Writer.LOG_ERROR(msg, caller, frame.f_lineno)


def handle_exception(error, exit_app=False):
    """Logs exceptions safely via C++ logger without crashing on missing errno attributes."""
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
    """Sets the stop flag to finish the current file operation safely before exiting."""
    global stop_requested
    sig_name = signal.Signals(sig).name
    msg = f"Signal {sig_name} ({sig}) received. Finishing current operation and saving logs..."
    print(f"\n{msg}")
    try:
        log_info(msg, print_console=False)
    except Exception as e:
        handle_exception(e, exit_app=False)
    stop_requested = True

def sync_directories(source_dir, target_dir, stats, is_root=True):
    """Recursively synchronizes source_dir into target_dir."""
    if stop_requested:
        return

    log_info(f"SYNCING: '{source_dir}' -> '{target_dir}'")

    # Create target subdirectory if it does not exist (only allowed in recursive steps)
    if not os.path.exists(target_dir):
        if not is_root:
            log_info(f"Target directory '{target_dir}' does not exist, created.", print_console=True)
            os.makedirs(target_dir, exist_ok=True)
        else:
            raise AppError(f"The destination directory '{target_dir}' does not exist.", 4)

    # 1. Traverse SOURCE to copy new/updated files & symlinks, and collect subdirectories
    subdirs_to_process = []
    valid_target_names = set()
    table = str.maketrans("[]", "--")

    try:
        source_items = sorted(os.listdir(source_dir))
    except Exception as e:
        handle_exception(e, exit_app=False)
        return

    for item in source_items:
        if stop_requested:
            return

        try:
            stats["src_total_items"] += 1
            src_path = os.path.join(source_dir, item)

            # Sanitize square brackets for the target name safely without altering source
            target_name = item.translate(table)
            if item != target_name:
                log_info(f"Item '{item}' contains square brackets, mapped to '{target_name}' in target.", print_console=True)

            valid_target_names.add(target_name)
            dst_path = os.path.join(target_dir, target_name)

            # Check symlink BEFORE isdir so symlinks to folders are NOT traversed
            is_src_link = os.path.islink(src_path)

            if os.path.isdir(src_path) and not is_src_link:
                stats["src_dirs"] += 1
                subdirs_to_process.append((src_path, dst_path))
            else:
                stats["src_files"] += 1
                src_stat = os.lstat(src_path)
                src_size = src_stat.st_size
                src_mtime = src_stat.st_mtime

                # Use lexists() so broken symlinks in target are also detected
                if os.path.lexists(dst_path):
                    dst_stat = os.lstat(dst_path)
                    dst_size = dst_stat.st_size
                    dst_mtime = dst_stat.st_mtime
                    is_dst_link = os.path.islink(dst_path)

                    # Compare type (symlink vs file), size, modification time, and link target
                    if (
                        is_src_link == is_dst_link
                        and src_size == dst_size
                        and abs(src_mtime - dst_mtime) < 1e-4
                        and (not is_src_link or os.readlink(src_path) == os.readlink(dst_path))
                    ):
                        log_info(f"SKIPPED (identical): {src_path}", print_console=False)
                        stats["not_copied_existing"] += 1
                    else:
                        log_info(f"COPIED (updated): {src_path} -> {dst_path}", print_console=True)
                        # Remove existing target first to cleanly replace file <-> symlink or folder <-> symlink
                        if os.path.isdir(dst_path) and not is_dst_link:
                            shutil.rmtree(dst_path)
                        else:
                            os.remove(dst_path)
                        shutil.copy2(src_path, dst_path, follow_symlinks=False)
                        stats["copied_existing"] += 1
                else:
                    log_info(f"COPIED (new): {src_path} -> {dst_path}", print_console=True)
                    shutil.copy2(src_path, dst_path, follow_symlinks=False)
                    stats["copied_new"] += 1

        except AppError as e:
            handle_exception(e, exit_app=True)
        except Exception as e:
            handle_exception(e, exit_app=False)

    # 2. Traverse TARGET to remove files/symlinks/directories that no longer exist in SOURCE
    try:
        target_items = sorted(os.listdir(target_dir))
    except Exception as e:
        handle_exception(e, exit_app=False)
        return

    for item in target_items:
        if stop_requested:
            return

        try:
            stats["dst_total_items"] += 1
            dst_path = os.path.join(target_dir, item)
            # Treat symlinks (even to directories) as normal files so os.remove() deletes them
            is_dir = os.path.isdir(dst_path) and not os.path.islink(dst_path)

            if is_dir:
                stats["dst_dirs"] += 1
            else:
                stats["dst_files"] += 1

            if item not in valid_target_names:
                if is_dir:
                    log_info(f"DELETED ORPHAN DIRECTORY: {dst_path}", print_console=True)
                    shutil.rmtree(dst_path)
                    stats["dst_deleted_dirs"] += 1
                else:
                    log_info(f"DELETED ORPHAN FILE/SYMLINK: {dst_path}", print_console=True)
                    os.remove(dst_path)
                    stats["dst_deleted_files"] += 1
                stats["dst_deleted_total"] += 1

        except AppError as e:
            handle_exception(e, exit_app=True)
        except Exception as e:
            handle_exception(e, exit_app=False)

    # 3. Recursively process subdirectories
    for src_sub, dst_sub in subdirs_to_process:
        if stop_requested:
            return
        sync_directories(src_sub, dst_sub, stats, is_root=False)


def main():
    try:
        # Start the C++ async log worker once at startup and register freeze on exit
        writer_instance = LogFileWriter.Writer.get_instance()
        writer_instance.start_worker()
        atexit.register(writer_instance.freeze)
    except Exception as e:
        print(f"Warning: Could not initialize C++ LogFileWriter ({e}).", file=sys.stderr)

    # Register graceful signal handlers once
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

        stats = {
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

        sync_directories(source_dir, target_dir, stats, is_root=True)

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

        if stop_requested:
            log_info("Process interrupted by signal. Exiting safely.", print_console=True)
            sys.exit(130)

    except AppError as e:
        handle_exception(e, exit_app=True)
    except Exception as e:
        handle_exception(e, exit_app=True)


if __name__ == "__main__":
    main()
