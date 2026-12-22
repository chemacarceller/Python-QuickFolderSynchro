#!/usr/bin/env python3
"""QuickFolderSynchro.py
Synchronizes two folders (source and destination) making the destination identical to the source.
Uses native recursion for high performance and cross-platform compatibility (Windows/Linux),
delegating log writing to the C++ LogFileWriter module.
"""

import sys
import os
import shutil
import signal
import logging
from pathlib import Path

import LogFileWriter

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


class CppLogFileHandler(logging.Handler):
    """Custom logging handler bridging Python's logging module to the C++ LogFileWriter class."""

    def __init__(self, filepath, overwrite=True):
        super().__init__()
        self.writer = LogFileWriter.Writer(filepath, overwrite)

    def emit(self, record):
        try:
            msg = self.format(record)
            self.writer.write_line(msg)
        except Exception:
            self.handleError(record)

    def close(self):
        try:
            if hasattr(self.writer, "close"):
                self.writer.close()
            self.writer = None
        finally:
            super().close()


def setup_logging():
    """Configures standard and error log files using the C++ LogFileWriter backend."""
    base_name, _ = os.path.splitext(Path(sys.argv[0]))
    log_file = f"{base_name}.log"
    error_log_file = f"{base_name}Error.log"

    logger = logging.getLogger("QuickFolderSynchro")
    logger.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S")

    # Main info log (overwrites on each run)
    info_handler = CppLogFileHandler(log_file, overwrite=True)
    info_handler.setLevel(logging.INFO)
    info_handler.setFormatter(formatter)

    # Error log (overwrites on each run)
    error_handler = CppLogFileHandler(error_log_file, overwrite=True)
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(formatter)

    logger.addHandler(info_handler)
    logger.addHandler(error_handler)
    return logger


def handle_exception(error, logger, exit_app=False):
    """Logs exceptions safely without crashing on missing errno attributes."""
    err_code = getattr(error, "errno", None)
    code_msg = f" Error Code: {err_code}" if isinstance(err_code, int) else " (No numeric error code)"
    full_msg = f"Error detected: {error} |{code_msg}"

    print(full_msg, file=sys.stderr)
    if logger:
        logger.error(full_msg)

    if exit_app:
        sys.exit(err_code if isinstance(err_code, int) else -1)


def signal_handler(sig, frame):
    """Sets the stop flag to finish the current file operation safely before exiting."""
    global stop_requested
    sig_name = signal.Signals(sig).name
    print(f"\nSignal {sig_name} ({sig}) received. Finishing current operation and saving logs...")
    stop_requested = True

def sync_directories(source_dir, target_dir, stats, logger, is_root=True):
    """Recursively synchronizes source_dir into target_dir."""
    if stop_requested:
        return

    if logger:
        logger.info(f"SYNCING: '{source_dir}' -> '{target_dir}'")

    if not os.path.exists(target_dir):
        if not is_root:
            print(f"Creating directory: {target_dir}")
            if logger:
                logger.info(f"Target directory '{target_dir}' does not exist, created.")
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
        handle_exception(e, logger, exit_app=False)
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
                msg = f"Item '{item}' contains square brackets, mapped to '{target_name}' in target."
                print(msg)
                if logger:
                    logger.info(msg)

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

                    # Compare type (symlink vs file), size, and modification time
                    if (
                        is_src_link == is_dst_link
                        and src_size == dst_size
                        and abs(src_mtime - dst_mtime) < 1e-4
                        and (not is_src_link or os.readlink(src_path) == os.readlink(dst_path))
                    ):
                        if logger:
                            logger.info(f"SKIPPED (identical): {src_path}")
                        stats["not_copied_existing"] += 1
                    else:
                        print(f"UPDATING: {src_path}")
                        if logger:
                            logger.info(f"COPIED (updated): {src_path} -> {dst_path}")
                        # Remove existing target first to cleanly replace file <-> symlink or folder <-> symlink
                        if os.path.isdir(dst_path) and not is_dst_link:
                            shutil.rmtree(dst_path)
                        else:
                            os.remove(dst_path)
                        shutil.copy2(src_path, dst_path, follow_symlinks=False)
                        stats["copied_existing"] += 1
                else:
                    print(f"COPYING NEW: {src_path}")
                    if logger:
                        logger.info(f"COPIED (new): {src_path} -> {dst_path}")
                    shutil.copy2(src_path, dst_path, follow_symlinks=False)
                    stats["copied_new"] += 1

        except AppError as e:
            handle_exception(e, logger, exit_app=True)
        except Exception as e:
            handle_exception(e, logger, exit_app=False)

    # 2. Traverse TARGET to remove files/symlinks/directories that no longer exist in SOURCE
    try:
        target_items = sorted(os.listdir(target_dir))
    except Exception as e:
        handle_exception(e, logger, exit_app=False)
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
                    print(f"DELETING ORPHAN DIR: {dst_path}")
                    if logger:
                        logger.info(f"DELETED DIRECTORY: {dst_path}")
                    shutil.rmtree(dst_path)
                    stats["dst_deleted_dirs"] += 1
                else:
                    print(f"DELETING ORPHAN FILE/SYMLINK: {dst_path}")
                    if logger:
                        logger.info(f"DELETED FILE/SYMLINK: {dst_path}")
                    os.remove(dst_path)
                    stats["dst_deleted_files"] += 1
                stats["dst_deleted_total"] += 1

        except AppError as e:
            handle_exception(e, logger, exit_app=True)
        except Exception as e:
            handle_exception(e, logger, exit_app=False)

    # 3. Recursively process subdirectories
    for src_sub, dst_sub in subdirs_to_process:
        if stop_requested:
            return
        sync_directories(src_sub, dst_sub, stats, logger, is_root=False)


def main():
    logger = None
    try:
        logger = setup_logging()
    except Exception as e:
        print(f"Warning: Could not initialize log files ({e}). Continuing without file logging...")

    # Register graceful signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        if len(sys.argv) != 3:
            raise AppError("Wrong arguments. Usage: QuickFolderSynchro.py <source_dir> <target_dir>", 1)

        source_dir = sys.argv[1]
        target_dir = sys.argv[2]

        if logger:
            logger.info(f"SOURCE Directory: {source_dir}")
            logger.info(f"TARGET Directory: {target_dir}")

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

        sync_directories(source_dir, target_dir, stats, logger, is_root=True)

        # Summary report
        summary = (
            f"\n--- SYNCHRONIZATION SUMMARY ---\n"
            f"Source items scanned: {stats['src_total_items']} ({stats['src_files']} files, {stats['src_dirs']} dirs)\n"
            f"Files copied (new): {stats['copied_new']}\n"
            f"Files updated (overwritten): {stats['copied_existing']}\n"
            f"Files skipped (unchanged): {stats['not_copied_existing']}\n"
            f"Target items scanned: {stats['dst_total_items']} ({stats['dst_files']} files, {stats['dst_dirs']} dirs)\n"
            f"Orphan items deleted from target: {stats['dst_deleted_total']} "
            f"({stats['dst_deleted_files']} files, {stats['dst_deleted_dirs']} dirs)\n"
        )
        print(summary)
        if logger:
            logger.info(summary)

        if stop_requested:
            print("Process interrupted by signal. Exiting safely.")
            sys.exit(130)

    except AppError as e:
        handle_exception(e, logger, exit_app=True)
    except Exception as e:
        handle_exception(e, logger, exit_app=True)
    finally:
        logging.shutdown()


if __name__ == "__main__":
    main()
