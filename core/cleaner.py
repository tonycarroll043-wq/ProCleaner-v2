import os
import ctypes

TEMP_LOCATIONS = {
    "Windows Temp": r"C:\Windows\Temp",
    "User Temp": os.environ.get("TEMP", ""),
    "Prefetch": r"C:\Windows\Prefetch",
    "INet Cache": os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "INetCache"),
    "Error Reports": os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "WER", "ReportQueue"),
    "Thumbnail Cache": os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Explorer"),
    "Recent Documents": os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent"),
    "Windows Log Files": r"C:\Windows\Logs",
    "Crash Dumps": os.path.join(os.environ.get("LOCALAPPDATA", ""), "CrashDumps"),
    "Windows Update Cache": r"C:\Windows\SoftwareDistribution\Download",
    "DirectX Shader Cache": os.path.join(os.environ.get("LOCALAPPDATA", ""), "D3DSCache"),
    "Font Cache": os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "FontCache"),
}

def format_size(size_bytes):
    if size_bytes < 0:
        size_bytes = 0
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def get_folder_size(path):
    total = 0
    try:
        if os.path.isfile(path):
            return os.path.getsize(path)
        for root, dirs, files in os.walk(path):
            for f in files:
                fp = os.path.join(root, f)
                try:
                    total += os.path.getsize(fp)
                except (OSError, PermissionError):
                    pass
    except (OSError, PermissionError):
        pass
    return total


def scan_temp_files(progress_cb=None):
    results = []
    for name, path in TEMP_LOCATIONS.items():
        if not path or not os.path.exists(path):
            continue
        if name == "Thumbnail Cache":
            size = sum(
                os.path.getsize(os.path.join(path, f))
                for f in os.listdir(path)
                if f.lower().startswith("thumbcache") and os.path.isfile(os.path.join(path, f))
            )
        else:
            size = get_folder_size(path)
        if size > 0:
            results.append({"name": name, "path": path, "size": size, "selected": True})
        if progress_cb:
            progress_cb(name)
    results.sort(key=lambda x: x["size"], reverse=True)
    return results


def clean_items(items, progress_cb=None):
    total_cleaned = 0
    total_errors = 0
    for item in items:
        path = item["path"]
        name = item["name"]
        if not os.path.exists(path):
            continue
        cleaned, errors = _clean_path(path, name)
        total_cleaned += cleaned
        total_errors += errors
        if progress_cb:
            progress_cb(name, cleaned)
    return total_cleaned, total_errors


def _clean_path(path, name):
    cleaned = 0
    errors = 0
    try:
        if name == "Thumbnail Cache":
            for f in os.listdir(path):
                if f.lower().startswith("thumbcache"):
                    fp = os.path.join(path, f)
                    try:
                        sz = os.path.getsize(fp)
                        os.remove(fp)
                        cleaned += sz
                    except (OSError, PermissionError):
                        errors += 1
            return cleaned, errors

        if os.path.isfile(path):
            try:
                sz = os.path.getsize(path)
                os.remove(path)
                cleaned += sz
            except (OSError, PermissionError):
                errors += 1
            return cleaned, errors

        for root, dirs, files in os.walk(path, topdown=False):
            for f in files:
                fp = os.path.join(root, f)
                try:
                    sz = os.path.getsize(fp)
                    os.remove(fp)
                    cleaned += sz
                except (OSError, PermissionError):
                    errors += 1
            for d in dirs:
                dp = os.path.join(root, d)
                try:
                    os.rmdir(dp)
                except (OSError, PermissionError):
                    pass
    except (OSError, PermissionError):
        errors += 1
    return cleaned, errors


def get_recycle_bin_size():
    class SHQUERYRBINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_ulong),
            ("i64Size", ctypes.c_longlong),
            ("i64NumItems", ctypes.c_longlong),
        ]
    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(SHQUERYRBINFO)
    try:
        ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info))
        return info.i64Size
    except Exception:
        return 0


def empty_recycle_bin():
    try:
        SHERB_NOCONFIRMATION = 0x00000001
        SHERB_NOPROGRESSUI = 0x00000002
        SHERB_NOSOUND = 0x00000004
        ctypes.windll.shell32.SHEmptyRecycleBinW(
            None, None, SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
        )
        return True
    except Exception:
        return False


def flush_dns():
    import subprocess
    try:
        subprocess.run(["ipconfig", "/flushdns"], capture_output=True, timeout=10)
        return True
    except Exception:
        return False
