import os
import ctypes
import string

from core.cleaner import format_size  # re-exported for callers


def get_drives():
    drives = []
    bitmask = ctypes.windll.kernel32.GetLogicalDrives()
    for letter in string.ascii_uppercase:
        if bitmask & 1:
            drive = f"{letter}:\\"
            dtype = ctypes.windll.kernel32.GetDriveTypeW(drive)
            if dtype == 3:
                drives.append(drive)
        bitmask >>= 1
    return drives


def get_drive_info(drive):
    free_bytes = ctypes.c_ulonglong(0)
    total_bytes = ctypes.c_ulonglong(0)
    total_free = ctypes.c_ulonglong(0)
    ctypes.windll.kernel32.GetDiskFreeSpaceExW(
        drive,
        ctypes.byref(free_bytes),
        ctypes.byref(total_bytes),
        ctypes.byref(total_free),
    )
    return {
        "drive": drive,
        "total": total_bytes.value,
        "free": free_bytes.value,
        "used": total_bytes.value - free_bytes.value,
    }


def analyze_folder(path, depth=2, progress_cb=None):
    results = []
    try:
        for entry in os.scandir(path):
            if progress_cb:
                progress_cb(entry.name)
            try:
                if entry.is_dir(follow_symlinks=False):
                    size = _get_size(entry.path)
                    children = []
                    if depth > 1:
                        children = analyze_folder(entry.path, depth - 1)
                    results.append({
                        "name": entry.name,
                        "path": entry.path,
                        "size": size,
                        "type": "folder",
                        "children": children,
                    })
                else:
                    results.append({
                        "name": entry.name,
                        "path": entry.path,
                        "size": entry.stat().st_size,
                        "type": "file",
                        "children": [],
                    })
            except (OSError, PermissionError):
                pass
    except (OSError, PermissionError):
        pass
    results.sort(key=lambda x: x["size"], reverse=True)
    return results


def _get_size(path):
    total = 0
    try:
        for root, _, files in os.walk(path):
            for f in files:
                fp = os.path.join(root, f)
                try:
                    total += os.path.getsize(fp)
                except (OSError, PermissionError):
                    pass
    except (OSError, PermissionError):
        pass
    return total


def find_large_files(drive, min_size_mb=100, progress_cb=None):
    min_bytes = min_size_mb * 1024 * 1024
    large = []
    skip_dirs = {
        "Windows", "Program Files", "Program Files (x86)",
        "$Recycle.Bin", "System Volume Information",
    }
    try:
        for root, dirs, files in os.walk(drive):
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            for f in files:
                fp = os.path.join(root, f)
                try:
                    size = os.path.getsize(fp)
                    if size >= min_bytes:
                        large.append({"name": f, "path": fp, "size": size})
                        if progress_cb:
                            progress_cb(fp)
                except (OSError, PermissionError):
                    pass
    except (OSError, PermissionError):
        pass
    large.sort(key=lambda x: x["size"], reverse=True)
    return large[:500]


