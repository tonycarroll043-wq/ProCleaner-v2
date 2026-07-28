import winreg
import os
import subprocess
import time

HIVE_NAMES = {
    winreg.HKEY_CURRENT_USER: "HKCU",
    winreg.HKEY_LOCAL_MACHINE: "HKLM",
    winreg.HKEY_CLASSES_ROOT: "HKCR",
}

SCAN_TARGETS = [
    {
        "name": "Missing Shared DLLs",
        "hive": winreg.HKEY_LOCAL_MACHINE,
        "key": r"SOFTWARE\Microsoft\Windows\CurrentVersion\SharedDLLs",
        "check": "shared_dll",
    },
    {
        "name": "Orphaned Extension Handlers",
        "hive": winreg.HKEY_CLASSES_ROOT,
        "key": "",
        "check": "extension_handler",
    },
    {
        "name": "Orphaned Software (HKCU)",
        "hive": winreg.HKEY_CURRENT_USER,
        "key": r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        "check": "uninstall_path",
    },
    {
        "name": "Orphaned Software (HKLM)",
        "hive": winreg.HKEY_LOCAL_MACHINE,
        "key": r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        "check": "uninstall_path",
    },
    {
        "name": "Invalid App Paths",
        "hive": winreg.HKEY_LOCAL_MACHINE,
        "key": r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths",
        "check": "app_path_exists",
    },
    {
        "name": "Invalid Run Keys (HKCU)",
        "hive": winreg.HKEY_CURRENT_USER,
        "key": r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run",
        "check": "run_value_exists",
    },
    {
        "name": "Invalid Run Keys (HKLM)",
        "hive": winreg.HKEY_LOCAL_MACHINE,
        "key": r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run",
        "check": "run_value_exists",
    },
]


def _extract_exe_path(value_str):
    if not value_str:
        return None
    v = value_str.strip().strip('"')
    if " " in v and not v.startswith('"'):
        parts = value_str.split()
        for i in range(len(parts), 0, -1):
            candidate = " ".join(parts[:i]).strip('"')
            if os.path.exists(candidate):
                return candidate
        return parts[0].strip('"')
    return v.split('"')[0] if '"' in v else v.split()[0]


def _key_exists(hive, key_path):
    try:
        k = winreg.OpenKey(hive, key_path)
        winreg.CloseKey(k)
        return True
    except OSError:
        return False


def scan_registry(progress_cb=None):
    issues = []
    for target in SCAN_TARGETS:
        name = target["name"]
        hive = target["hive"]
        key_path = target["key"]
        check = target["check"]
        if progress_cb:
            progress_cb(name)
        try:
            if check == "shared_dll":
                issues += _scan_shared_dlls(hive, key_path, name)
            elif check == "extension_handler":
                issues += _scan_extension_handlers(hive, name)
            elif check == "uninstall_path":
                issues += _scan_uninstall(hive, key_path, name)
            elif check == "app_path_exists":
                issues += _scan_app_paths(hive, key_path, name)
            elif check == "run_value_exists":
                issues += _scan_run_keys(hive, key_path, name)
        except Exception:
            pass
    return issues


def _scan_shared_dlls(hive, key_path, category):
    """SharedDLLs values are DLL paths (the value NAME), data is a REG_DWORD
    refcount — the path must be checked, not the count."""
    issues = []
    try:
        key = winreg.OpenKey(hive, key_path, access=winreg.KEY_READ)
    except OSError:
        return issues
    i = 0
    while True:
        try:
            name, data, _ = winreg.EnumValue(key, i)
            if name and not os.path.exists(name):
                issues.append({
                    "category": category,
                    "key": key_path,
                    "value": name,
                    "data": f"refcount {data}",
                    "hive": hive,
                    "action": "delete_value",
                    "selected": True,
                })
            i += 1
        except OSError:
            break
    winreg.CloseKey(key)
    return issues


def _scan_extension_handlers(hive, category, max_extensions=4000):
    """Each HKCR\\.ext key's default value names a ProgID that should exist
    as its own HKCR key. If it doesn't, the extension's handler is orphaned."""
    issues = []
    try:
        key = winreg.OpenKey(hive, "", access=winreg.KEY_READ)
    except OSError:
        return issues
    i = 0
    checked = 0
    while checked < max_extensions:
        try:
            subkey_name = winreg.EnumKey(key, i)
        except OSError:
            break
        i += 1
        if not subkey_name.startswith("."):
            continue
        checked += 1
        try:
            sub = winreg.OpenKey(hive, subkey_name, access=winreg.KEY_READ)
            try:
                progid, _ = winreg.QueryValueEx(sub, "")
            except OSError:
                progid = None
            winreg.CloseKey(sub)
        except OSError:
            continue
        if not progid or isinstance(progid, str) is False:
            continue
        if not _key_exists(hive, progid):
            issues.append({
                "category": category,
                "key": subkey_name,
                "value": "",
                "data": f"handler '{progid}' not found",
                "hive": hive,
                "action": "delete_value",
                "selected": True,
            })
    winreg.CloseKey(key)
    return issues


def _scan_uninstall(hive, key_path, category):
    issues = []
    try:
        key = winreg.OpenKey(hive, key_path, access=winreg.KEY_READ)
    except OSError:
        return issues
    i = 0
    while True:
        try:
            subkey_name = winreg.EnumKey(key, i)
            subkey_path = key_path + "\\" + subkey_name
            try:
                sub = winreg.OpenKey(hive, subkey_path, access=winreg.KEY_READ)
                try:
                    install_loc, _ = winreg.QueryValueEx(sub, "InstallLocation")
                    if install_loc and not os.path.exists(install_loc):
                        display_name = subkey_name
                        try:
                            display_name, _ = winreg.QueryValueEx(sub, "DisplayName")
                        except OSError:
                            pass
                        issues.append({
                            "category": category,
                            "key": subkey_path,
                            "value": "InstallLocation",
                            "data": f"{display_name} -> {install_loc}",
                            "hive": hive,
                            # Only remove the stale InstallLocation value, not the
                            # whole uninstall entry — the app may just be on a
                            # currently-unmounted drive.
                            "action": "delete_value",
                            "selected": True,
                        })
                except OSError:
                    pass
                winreg.CloseKey(sub)
            except OSError:
                pass
            i += 1
        except OSError:
            break
    winreg.CloseKey(key)
    return issues


def _scan_app_paths(hive, key_path, category):
    issues = []
    try:
        key = winreg.OpenKey(hive, key_path, access=winreg.KEY_READ)
    except OSError:
        return issues
    i = 0
    while True:
        try:
            subkey_name = winreg.EnumKey(key, i)
            subkey_path = key_path + "\\" + subkey_name
            try:
                sub = winreg.OpenKey(hive, subkey_path, access=winreg.KEY_READ)
                try:
                    path_val, _ = winreg.QueryValueEx(sub, "")
                    exe = _extract_exe_path(path_val)
                    if exe and not os.path.exists(exe):
                        issues.append({
                            "category": category,
                            "key": subkey_path,
                            "value": subkey_name,
                            "data": exe,
                            "hive": hive,
                            # The invalid path lives in subkey_path's own
                            # default value — remove that whole leaf subkey.
                            "action": "delete_key",
                            "selected": True,
                        })
                except OSError:
                    pass
                winreg.CloseKey(sub)
            except OSError:
                pass
            i += 1
        except OSError:
            break
    winreg.CloseKey(key)
    return issues


def _scan_run_keys(hive, key_path, category):
    issues = []
    try:
        key = winreg.OpenKey(hive, key_path, access=winreg.KEY_READ)
    except OSError:
        return issues
    i = 0
    while True:
        try:
            name, data, _ = winreg.EnumValue(key, i)
            if isinstance(data, str):
                exe = _extract_exe_path(data)
                if exe and not os.path.exists(exe) and not exe.lower().startswith("rundll32"):
                    issues.append({
                        "category": category,
                        "key": key_path,
                        "value": name,
                        "data": data,
                        "hive": hive,
                        "action": "delete_value",
                        "selected": True,
                    })
            i += 1
        except OSError:
            break
    winreg.CloseKey(key)
    return issues


def fix_registry_issues(issues, progress_cb=None):
    fixed = 0
    errors = 0
    for issue in issues:
        hive = issue["hive"]
        key_path = issue["key"]
        action = issue.get("action", "delete_value")
        try:
            if action == "delete_key":
                winreg.DeleteKey(hive, key_path)
            else:
                value_name = issue["value"]
                key = winreg.OpenKey(hive, key_path, access=winreg.KEY_SET_VALUE)
                winreg.DeleteValue(key, value_name)
                winreg.CloseKey(key)
            fixed += 1
        except OSError:
            errors += 1
        if progress_cb:
            progress_cb(issue["category"])
    return fixed, errors


def backup_registry(backup_path):
    """Full HKCU export (legacy manual-backup button)."""
    try:
        result = subprocess.run(
            ["reg", "export", "HKCU", backup_path, "/y"],
            capture_output=True, timeout=30
        )
        return result.returncode == 0
    except Exception:
        return False


def backup_issues(issues, backup_dir):
    """Export just the registry keys about to be touched, one .reg file per
    unique (hive, key), into backup_dir. Fast and targeted, unlike a full
    hive export. Returns (backup_dir, ok_count, fail_count)."""
    os.makedirs(backup_dir, exist_ok=True)
    seen = set()
    ok = 0
    fail = 0
    stamp = 0
    for issue in issues:
        hive = issue["hive"]
        key_path = issue["key"]
        hive_name = HIVE_NAMES.get(hive)
        if not hive_name or (hive_name, key_path) in seen:
            continue
        seen.add((hive_name, key_path))
        stamp += 1
        safe_name = "".join(c if c.isalnum() else "_" for c in key_path)[:120] or "root"
        file_path = os.path.join(backup_dir, f"{stamp:03d}_{hive_name}_{safe_name}.reg")
        try:
            result = subprocess.run(
                ["reg", "export", f"{hive_name}\\{key_path}", file_path, "/y"],
                capture_output=True, timeout=20
            )
            if result.returncode == 0:
                ok += 1
            else:
                fail += 1
        except Exception:
            fail += 1
    return backup_dir, ok, fail


def default_backup_dir():
    root = os.path.join(os.environ.get("LOCALAPPDATA", "."), "CleanerPro", "backups")
    return os.path.join(root, f"reg_{int(time.time())}")
