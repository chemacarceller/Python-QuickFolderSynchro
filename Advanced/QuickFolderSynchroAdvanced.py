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
import atexit

# The module with the C++ class is imported
import LogFileWriter

SCRIPT_NAME = os.path.basename(sys.argv[0])
stop_requested = False

# Register worker shutdown/freeze at exit once for the whole process
atexit.register(LogFileWriter.Writer.get_instance().freeze)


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
    """Logs exceptions safely using LogFileWriter.Writer.LOG_ERROR without exiting the app."""
    err_code = getattr(error, "errno", None)

    try:
        LogFileWriter.Writer.LOG_ERROR(f"Error detected : {str(error)}", "general_exception_handler", sys._getframe().f_lineno)

        if isinstance(err_code, int):
            LogFileWriter.Writer.LOG_ERROR(f" Error Code : {str(err_code)}", "general_exception_handler", sys._getframe().f_lineno)
        else:
            LogFileWriter.Writer.LOG_ERROR("No numeric error code was found in the exception, exited with -1", "general_exception_handler", sys._getframe().f_lineno)

    except Exception as log_err:
        log_err_code = getattr(log_err, "errno", None)
        print("Error detected : ", log_err, end="")
        if isinstance(log_err_code, int):
            print(" Error Code :", str(log_err_code))
        else:
            print("No numeric error code was found in the exception, exited with -1")


def signal_handler(sig, frame, sourceDirectory):
    """Handles SIGINT and SIGTERM gracefully, letting the current file finish before exiting."""
    global stop_requested
    signal.signal(signal.SIGINT, signal.SIG_IGN)

    sig_name = signal.Signals(sig).name
    msg = f"Source Directory : {sourceDirectory} --> Signal {sig_name} ({sig}) received : Finishing current operation, saving logs and exiting..."
    print(f"\n{msg}")

    try:
        LogFileWriter.Writer.LOG_INFO(msg, SCRIPT_NAME, sys._getframe().f_lineno, False)
    except Exception as error:
        general_exception_handler(error)

    stop_requested = True
def sync_folder(sourceDirectory, targetDirectory, global_stats, is_root=True):
    """Recursively synchronizes sourceDirectory into targetDirectory."""
    if stop_requested:
        return

    # Update signal handler context with the active directory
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

    LogFileWriter.Writer.LOG_INFO("SOURCE Directory : " + sourceDirectory, SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO("TARGET Directory : " + targetDirectory, SCRIPT_NAME, sys._getframe().f_lineno, False)

    # Check if destination directory exists
    if not os.path.exists(targetDirectory):
        if not is_root:
            LogFileWriter.Writer.LOG_INFO(f"The destination directory {targetDirectory} does not exist, it is created", SCRIPT_NAME, sys._getframe().f_lineno, True)
            os.mkdir(targetDirectory)
        else:
            raise AppError(f"The destination directory {targetDirectory} does not exist", 4)

    LogFileWriter.Writer.LOG_INFO(f"SEARCHING FOR FILES IN {sourceDirectory} :", SCRIPT_NAME, sys._getframe().f_lineno, False)

    subdirs_to_sync = []
    table = str.maketrans("[]", "--")

    # 1. Traverse SOURCE directory
    try:
        source_items = sorted(os.listdir(sourceDirectory))
    except Exception as error:
        general_exception_handler(error)
        return

    if len(source_items) == 0:
        LogFileWriter.Writer.LOG_INFO(f"There are no files in {sourceDirectory} : ", SCRIPT_NAME, sys._getframe().f_lineno, False)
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
                    LogFileWriter.Writer.LOG_INFO(f"File {sourceName} contains square brackets, it is renamed to {sourceNameModified}", SCRIPT_NAME, sys._getframe().f_lineno, True)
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
                            LogFileWriter.Writer.LOG_INFO(f"{sourceDirectory.upper()} : File {sourcePath} already exists in the destination directory with the same size and modification time, it is not copied", SCRIPT_NAME, sys._getframe().f_lineno, False)
                            notCopiedFoundFiles += 1
                        else:
                            LogFileWriter.Writer.LOG_INFO(f"{sourceDirectory.upper()} : File {sourcePath} already exists in the destination directory but with different size or modification time, it is copied", SCRIPT_NAME, sys._getframe().f_lineno, True)
                            shutil.copy2(sourcePath, targetPath)
                            copiedFoundFiles += 1
                    else:
                        LogFileWriter.Writer.LOG_INFO(f"{sourceDirectory.upper()} : File {sourcePath} does not exist in the destination directory, it is copied", SCRIPT_NAME, sys._getframe().f_lineno, True)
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
    LogFileWriter.Writer.LOG_INFO(f"STATISTICS FOR {sourceDirectory} : ", SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO(f"Number of total items found in source directory: {foundFilesAndDir}", SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO(f"Number of files found in source directory: {foundFiles}", SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO(f"Number of directories found in source directory: {foundDirectories}", SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO(f"Number of source files found in target directory: {copiedFoundFiles + notCopiedFoundFiles}", SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO(f"Number of source files copied to target directory: {copiedFoundFiles + copiedNotFoundFiles}", SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO(f"Number of source files found in target not copied to target directory: {notCopiedFoundFiles}", SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO(f"SEARCHING FOR FILES IN {targetDirectory} : ", SCRIPT_NAME, sys._getframe().f_lineno, False)
    # 2. Traverse TARGET directory to delete items not present in SOURCE
    try:
        target_items = sorted(os.listdir(targetDirectory))
    except Exception as error:
        general_exception_handler(error)
        return

    if len(target_items) == 0:
        LogFileWriter.Writer.LOG_INFO(f"There are no files in {targetDirectory} : ", SCRIPT_NAME, sys._getframe().f_lineno, False)
    else:
        for fileItem in target_items:
            if stop_requested:
                return

            try:
                LogFileWriter.Writer.LOG_INFO(f"Processing {targetDirectory.upper()} : {fileItem}", SCRIPT_NAME, sys._getframe().f_lineno, False)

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
                        LogFileWriter.Writer.LOG_INFO(f"{targetDirectory.upper()} : File {targetPath} exists in the destination directory but does not exist in the source directory, it is deleted", SCRIPT_NAME, sys._getframe().f_lineno, True)
                        os.remove(targetPath)
                    else:
                        targetFoundDirNotInSource += 1
                        LogFileWriter.Writer.LOG_INFO(f"{targetDirectory.upper()} : Directory {targetPath} exists in the destination directory but does not exist in the source directory, it is deleted", SCRIPT_NAME, sys._getframe().f_lineno, True)
                        shutil.rmtree(targetPath)

            except AppError as error:
                AppError_handler(error)
            except Exception as error:
                general_exception_handler(error)

    # Log statistics for TARGET directory
    LogFileWriter.Writer.LOG_INFO(f"STATISTICS FOR {targetDirectory} : ", SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO(f"Total files and directories in target directory: {targetFoundFilesAndDir}", SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO(f"Files found in target directory: {targetFoundFiles}", SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO(f"Directories found in target directory: {targetFoundDirectories}", SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO(f"Files found in target directory but not in source directory then deleted : {targetFoundFilesNotInSource}", SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO(f"Directories found in target directory but not in source directory then deleted : {targetFoundDirNotInSource}", SCRIPT_NAME, sys._getframe().f_lineno, False)
    LogFileWriter.Writer.LOG_INFO(f"Files and directories deleted from target directory: {targetDeletedFilesAndDir}", SCRIPT_NAME, sys._getframe().f_lineno, False)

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
            LogFileWriter.Writer.LOG_INFO(f"The directory {src_sub} is going to be processed", SCRIPT_NAME, sys._getframe().f_lineno, False)
            sync_folder(src_sub, dst_sub, global_stats, is_root=False)
        except AppError as error:
            AppError_handler(error)
        except Exception as error:
            general_exception_handler(error)


def main():
    try:
        # Start the C++ async log worker once at startup
        LogFileWriter.Writer.get_instance().start_worker()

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
        LogFileWriter.Writer.LOG_INFO("==========================================", SCRIPT_NAME, sys._getframe().f_lineno, True)
        LogFileWriter.Writer.LOG_INFO("GLOBAL SYNCHRONIZATION SUMMARY", SCRIPT_NAME, sys._getframe().f_lineno, True)
        LogFileWriter.Writer.LOG_INFO("==========================================", SCRIPT_NAME, sys._getframe().f_lineno, True)
        LogFileWriter.Writer.LOG_INFO(f"Total items in source: {global_stats['foundFilesAndDir']} (Files: {global_stats['foundFiles']}, Dirs: {global_stats['foundDirectories']})", SCRIPT_NAME, sys._getframe().f_lineno, True)
        LogFileWriter.Writer.LOG_INFO(f"Total files copied (new): {global_stats['copiedNotFoundFiles']}", SCRIPT_NAME, sys._getframe().f_lineno, True)
        LogFileWriter.Writer.LOG_INFO(f"Total files updated (overwritten): {global_stats['copiedFoundFiles']}", SCRIPT_NAME, sys._getframe().f_lineno, True)
        LogFileWriter.Writer.LOG_INFO(f"Total files skipped (unchanged): {global_stats['notCopiedFoundFiles']}", SCRIPT_NAME, sys._getframe().f_lineno, True)
        LogFileWriter.Writer.LOG_INFO(f"Total items in target: {global_stats['targetFoundFilesAndDir']} (Files: {global_stats['targetFoundFiles']}, Dirs: {global_stats['targetFoundDirectories']})", SCRIPT_NAME, sys._getframe().f_lineno, True)
        LogFileWriter.Writer.LOG_INFO(f"Total deleted from target: {global_stats['targetDeletedFilesAndDir']} (Files: {global_stats['targetFoundFilesNotInSource']}, Dirs: {global_stats['targetFoundDirNotInSource']})", SCRIPT_NAME, sys._getframe().f_lineno, True)

        if stop_requested:
            sys.exit(130)

    except AppError as error:
        AppError_handler(error)
    except Exception as error:
        general_exception_handler(error)
        sys.exit(-1)


if __name__ == "__main__":
    main()

