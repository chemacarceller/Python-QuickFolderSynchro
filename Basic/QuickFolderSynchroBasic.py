#!/usr/bin/env python3
"""QuickFolderSynchro.py
This script synchronizes two folders, the source and the destination, making the destination folder identical to the source folder.
It copies files from the source to the destination if they do not exist in the destination or if they exist but have a different size or modification date.
It also deletes files from the destination if they do not exist in the source.
Uses native recursion for efficiency and cross-platform compatibility (Windows and Linux).
"""

import sys
import os
import shutil
import signal
from pathlib import Path

import LogFileWriter

# Global instances and flags
logger = None
logger_error = None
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


def AppError_handler(error):
    """AppError handler. Logs the error and exits the app."""
    general_exception_handler(error)

    if isinstance(error.errno, int):
        sys.exit(error.errno)
    else:
        sys.exit(-1)


def general_exception_handler(error):
    """Logs exceptions safely to screen and logger_error without exiting the app."""
    err_code = getattr(error, "errno", None)

    print("Error detected : ", error, end="")
    if isinstance(err_code, int):
        print(" Error Code :", str(err_code))
    else:
        print("\nNo numeric error code was found in the exception, exited with -1")

    try:
        if logger_error is not None:
            logger_error.write_line(f"Error detected : {str(error)}")
            if isinstance(err_code, int):
                logger_error.write_line(f" Error Code : {str(err_code)}")
            else:
                logger_error.write_line("No numeric error code was found in the exception, exited with -1")
    except Exception as log_err:
        log_err_code = getattr(log_err, "errno", None)
        print("Error detected while writing error log : ", log_err, end="")
        if isinstance(log_err_code, int):
            print(" Error Code :", str(log_err_code))
        else:
            print("\nNo numeric error code was found in the exception, exited with -1")


def signal_handler(sig, frame, sourceDirectory):
    """Handles SIGINT and SIGTERM gracefully, letting the current file finish before exiting."""
    global stop_requested
    signal.signal(signal.SIGINT, signal.SIG_IGN)

    sig_name = signal.Signals(sig).name
    msg = f"Source Directory : {sourceDirectory} --> Signal {sig_name} ({sig}) received : Finishing current operation, saving logs and exiting..."
    print(f"\n{msg}")

    try:
        if logger is not None:
            logger.write_line(msg)
        if logger_error is not None:
            logger_error.write_line(msg)
    except Exception as error:
        general_exception_handler(error)

    stop_requested = True
def sync_folder(sourceDirectory, targetDirectory, global_stats, is_root=True):
    """Recursively synchronizes sourceDirectory into targetDirectory."""
    if stop_requested:
        return

    # Update signal handler context so logs report the active directory if interrupted
    signal.signal(signal.SIGTERM, lambda s, f: signal_handler(s, f, sourceDirectory))
    signal.signal(signal.SIGINT, lambda s, f: signal_handler(s, f, sourceDirectory))

    # Local statistics for the current directory
    foundFilesAndDir = 0
    foundFiles = 0
    foundDirectories = 0
    copiedFoundFiles = 0
    notCopiedFoundFiles = 0
    copiedNotFoundFiles = 0

    targetFoundFilesAndDir = 0
    targetFoundFiles = 0
    targetFoundDirectories = 0
    targetFoundFilesNotInSource = 0
    targetFoundDirNotInSource = 0
    targetDeletedFilesAndDir = 0

    if logger is not None:
        logger.write_line("SOURCE Directory : " + sourceDirectory)
        logger.write_line("TARGET Directory : " + targetDirectory)

    # Check if destination directory exists
    if not os.path.exists(targetDirectory):
        if not is_root:
            print(f"The destination directory {targetDirectory} does not exist, it is created")
            if logger is not None:
                logger.write_line(f"The destination directory {targetDirectory} does not exist, it is created")
            os.mkdir(targetDirectory)
        else:
            raise AppError(f"The destination directory {targetDirectory} does not exist", 4)

    if logger is not None:
        logger.write_line(f"SEARCHING FOR FILES IN {sourceDirectory} :")

    subdirs_to_sync = []
    table = str.maketrans("[]", "--")

    # 1. Traverse SOURCE directory
    try:
        source_items = sorted(os.listdir(sourceDirectory))
    except Exception as error:
        general_exception_handler(error)
        return

    if len(source_items) == 0:
        if logger is not None:
            logger.write_line(f"There are no files in {sourceDirectory} : ")
    else:
        for fileItem in source_items:
            if stop_requested:
                return

            try:
                foundFilesAndDir += 1
                sourceName = fileItem
                sourcePath = os.path.join(sourceDirectory, sourceName)
                sourceFileSize = os.path.getsize(sourcePath)
                sourceFileModificationTime = os.path.getmtime(sourcePath)

                # Rename files/directories with square brackets in source
                sourceNameModified = sourceName.translate(table)
                if sourceName != sourceNameModified:
                    print(f"File {sourceName} contains square brackets, it is renamed to {sourceNameModified}")
                    if logger is not None:
                        logger.write_line(f"File {sourceName} contains square brackets, it is renamed to {sourceNameModified}")
                    os.rename(sourcePath, os.path.join(sourceDirectory, sourceNameModified))
                    sourceName = sourceNameModified
                    sourcePath = os.path.join(sourceDirectory, sourceName)

                targetPath = os.path.join(targetDirectory, sourceName)

                if not os.path.isdir(sourcePath):
                    foundFiles += 1

                    if os.path.exists(targetPath):
                        targetFileSize = os.path.getsize(targetPath)
                        targetFileModificationTime = os.path.getmtime(targetPath)

                        # Compare size and modification time (with tiny float tolerance for cross-FS)
                        if sourceFileSize == targetFileSize and abs(sourceFileModificationTime - targetFileModificationTime) < 1e-4:
                            if logger is not None:
                                logger.write_line(f"{sourceDirectory.upper()} : File {sourcePath} already exists in the destination directory with the same size and modification time, it is not copied")
                            notCopiedFoundFiles += 1
                        else:
                            print(f"{sourceDirectory.upper()} : File {sourcePath} already exists in the destination directory but with different size or modification time, it is copied")
                            if logger is not None:
                                logger.write_line(f"{sourceDirectory.upper()} : File {sourcePath} already exists in the destination directory but with different size or modification time, it is copied")
                            shutil.copy2(sourcePath, targetPath)
                            copiedFoundFiles += 1
                    else:
                        print(f"{sourceDirectory.upper()} : File {sourcePath} does not exist in the destination directory, it is copied")
                        if logger is not None:
                            logger.write_line(f"{sourceDirectory.upper()} : File {sourcePath} does not exist in the destination directory, it is copied")
                        shutil.copy2(sourcePath, targetPath)
                        copiedNotFoundFiles += 1
                else:
                    foundDirectories += 1
                    subdirs_to_sync.append((sourcePath, targetPath))

            except AppError as error:
                AppError_handler(error)
            except Exception as error:
                general_exception_handler(error)

    # Log statistics for SOURCE directory
    if logger is not None:
        logger.write_line(f"\nSTATISTICS FOR {sourceDirectory} : ")
        logger.write_line(f"Number of total items found in source directory: {foundFilesAndDir}")
        logger.write_line(f"Number of files found in source directory: {foundFiles}")
        logger.write_line(f"Number of directories found in source directory: {foundDirectories}")
        logger.write_line(f"Number of source files found in target directory: {copiedFoundFiles + notCopiedFoundFiles}")
        logger.write_line(f"Number of source files copied to target directory: {copiedFoundFiles + copiedNotFoundFiles}")
        logger.write_line(f"Number of source files found in target not copied to target directory: {notCopiedFoundFiles}")
        logger.write_line(f"SEARCHING FOR FILES IN {targetDirectory} : ")
    # 2. Traverse TARGET directory to delete items not present in SOURCE
    try:
        target_items = sorted(os.listdir(targetDirectory))
    except Exception as error:
        general_exception_handler(error)
        return

    if len(target_items) == 0:
        if logger is not None:
            logger.write_line(f"There are no files in {targetDirectory} : ")
    else:
        for fileItem in target_items:
            if stop_requested:
                return

            try:
                if logger is not None:
                    logger.write_line(f"Processing {targetDirectory.upper()} : {fileItem}")

                targetFoundFilesAndDir += 1
                targetName = fileItem
                targetPath = os.path.join(targetDirectory, targetName)

                if not os.path.isdir(targetPath):
                    targetFoundFiles += 1
                else:
                    targetFoundDirectories += 1

                sourcePath = os.path.join(sourceDirectory, targetName)

                if not os.path.exists(sourcePath):
                    targetDeletedFilesAndDir += 1

                    if not os.path.isdir(targetPath):
                        targetFoundFilesNotInSource += 1
                        print(f"{targetDirectory.upper()} : File {targetPath} exists in the destination directory but does not exist in the source directory, it is deleted")
                        if logger is not None:
                            logger.write_line(f"{targetDirectory.upper()} : File {targetPath} exists in the destination directory but does not exist in the source directory, it is deleted")
                        os.remove(targetPath)
                    else:
                        targetFoundDirNotInSource += 1
                        print(f"Directory {targetPath} exists in the destination directory but does not exist in the source directory, it is deleted")
                        if logger is not None:
                            logger.write_line(f"{targetDirectory.upper()} : Directory {targetPath} exists in the destination directory but does not exist in the source directory, it is deleted")
                        shutil.rmtree(targetPath)

            except AppError as error:
                AppError_handler(error)
            except Exception as error:
                general_exception_handler(error)

    # Log statistics for TARGET directory
    if logger is not None:
        logger.write_line(f"\nSTATISTICS FOR {targetDirectory} : ")
        logger.write_line(f"Total files and directories in target directory: {targetFoundFilesAndDir}")
        logger.write_line(f"Files found in target directory: {targetFoundFiles}")
        logger.write_line(f"Directories found in target directory: {targetFoundDirectories}")
        logger.write_line(f"Files found in target directory but not in source directory then deleted : {targetFoundFilesNotInSource}")
        logger.write_line(f"Directories found in target directory but not in source directory then deleted : {targetFoundDirNotInSource}")
        logger.write_line(f"Files and directories deleted from target directory: {targetDeletedFilesAndDir}")

    # Accumulate into global statistics
    global_stats["foundFilesAndDir"] += foundFilesAndDir
    global_stats["foundFiles"] += foundFiles
    global_stats["foundDirectories"] += foundDirectories
    global_stats["copiedFoundFiles"] += copiedFoundFiles
    global_stats["notCopiedFoundFiles"] += notCopiedFoundFiles
    global_stats["copiedNotFoundFiles"] += copiedNotFoundFiles
    global_stats["targetFoundFilesAndDir"] += targetFoundFilesAndDir
    global_stats["targetFoundFiles"] += targetFoundFiles
    global_stats["targetFoundDirectories"] += targetFoundDirectories
    global_stats["targetFoundFilesNotInSource"] += targetFoundFilesNotInSource
    global_stats["targetFoundDirNotInSource"] += targetFoundDirNotInSource
    global_stats["targetDeletedFilesAndDir"] += targetDeletedFilesAndDir

    # 3. Process subdirectories recursively
    for src_sub, dst_sub in subdirs_to_sync:
        if stop_requested:
            return
        try:
            if logger is not None:
                logger.write_line(f"\nThe directory {src_sub} is going to be processed")
            sync_folder(src_sub, dst_sub, global_stats, is_root=False)
        except AppError as error:
            AppError_handler(error)
        except Exception as error:
            general_exception_handler(error)


def main():
    global logger, logger_error

    try:
        base_name, _ = os.path.splitext(Path(sys.argv[0]))
        LOGFILE = f"{base_name}.log"
        LOGERRORFILE = f"{base_name}Error.log"

        # Instantiate custom LogFileWriter once for the entire execution
        try:
            logger = LogFileWriter.Writer(LOGFILE, True)
            logger_error = LogFileWriter.Writer(LOGERRORFILE, True)
        except Exception as error:
            general_exception_handler(AppError(f"Continuing without creating or resetting log files : {error}"))

        if len(sys.argv) != 3:
            raise AppError("Wrong arguments", 1)

        sourceDirectory = sys.argv[1]
        targetDirectory = sys.argv[2]

        # Register signal handlers
        signal.signal(signal.SIGTERM, lambda s, f: signal_handler(s, f, sourceDirectory))
        signal.signal(signal.SIGINT, lambda s, f: signal_handler(s, f, sourceDirectory))

        # User confirmation
        resp = input(f"Confirm that {targetDirectory} is correct? Answer Yes to continue, No to cancel : ")
        while resp != "Yes":
            if resp == "No":
                raise AppError("Aborted by the user does not confirm that the destination directory is correct.", 2)
            resp = input(f"Confirm that {targetDirectory} is correct? Answer Yes to continue, No to cancel : ")

        if not os.path.exists(sourceDirectory):
            raise AppError(f"The source directory {sourceDirectory} does not exist", 3)

        if not os.path.exists(targetDirectory):
            raise AppError(f"The destination directory {targetDirectory} does not exist", 4)

        global_stats = {
            "foundFilesAndDir": 0,
            "foundFiles": 0,
            "foundDirectories": 0,
            "copiedFoundFiles": 0,
            "notCopiedFoundFiles": 0,
            "copiedNotFoundFiles": 0,
            "targetFoundFilesAndDir": 0,
            "targetFoundFiles": 0,
            "targetFoundDirectories": 0,
            "targetFoundFilesNotInSource": 0,
            "targetFoundDirNotInSource": 0,
            "targetDeletedFilesAndDir": 0,
        }

        sync_folder(sourceDirectory, targetDirectory, global_stats, is_root=True)

        # Write Global Summary at the end of execution
        if logger is not None:
            logger.write_line("\n==========================================")
            logger.write_line("GLOBAL SYNCHRONIZATION SUMMARY")
            logger.write_line("==========================================")
            logger.write_line(f"Total items in source: {global_stats['foundFilesAndDir']} (Files: {global_stats['foundFiles']}, Dirs: {global_stats['foundDirectories']})")
            logger.write_line(f"Total files copied (new): {global_stats['copiedNotFoundFiles']}")
            logger.write_line(f"Total files updated (overwritten): {global_stats['copiedFoundFiles']}")
            logger.write_line(f"Total files skipped (unchanged): {global_stats['notCopiedFoundFiles']}")
            logger.write_line(f"Total items in target: {global_stats['targetFoundFilesAndDir']} (Files: {global_stats['targetFoundFiles']}, Dirs: {global_stats['targetFoundDirectories']})")
            logger.write_line(f"Total deleted from target: {global_stats['targetDeletedFilesAndDir']} (Files: {global_stats['targetFoundFilesNotInSource']}, Dirs: {global_stats['targetFoundDirNotInSource']})")

        if stop_requested:
            sys.exit(130)

    except AppError as error:
        AppError_handler(error)
    except Exception as error:
        general_exception_handler(error)
        sys.exit(-1)


if __name__ == "__main__":
    main()

