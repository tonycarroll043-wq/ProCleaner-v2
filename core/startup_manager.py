import winreg
import os
import subprocess

RUN_KEYS = [
    (winreg.HKEY_CURRENT_USER,  r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run",         "HKCU Run",        True),
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run",         "HKLM Run",        False),
    (winreg.HKEY_CURRENT_USER,  r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce",     "HKCU RunOnce",    True),
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce",     "HKLM RunOnce",    False),
]

DISABLED_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


def get_startup_items():
    items = []
    for hive, key_path, location, editable in RUN_KEYS:
        try:
            key = winreg.OpenKey(hive, key_path, access=winreg.KEY_READ)
        except OSError:
            continue
        i = 0
        while True:
            try:
                name, data, _ = winreg.EnumValue(key, i)
                enabled = _is_enabled(hive, name)
                items.append({
                    "name": name,
                    "command": data,
                    "location": location,
                    "enabled": enabled,
                    "editable": editable,
                    "hive": hive,
                    "key_path": key_path,
                })
                i += 1
            except OSError:
                break
        winreg.CloseKey(key)

    startup_folder = os.path.join(
        os.environ.get("APPDATA", ""),
        "Microsoft", "Windows", "Start Menu", "Programs", "Startup"
    )
    if os.path.exists(startup_folder):
        for f in os.listdir(startup_folder):
            fp = os.path.join(startup_folder, f)
            if os.path.isfile(fp):
                items.append({
                    "name": os.path.splitext(f)[0],
                    "command": fp,
                    "location": "Startup Folder",
                    "enabled": True,
                    "editable": True,
                    "hive": None,
                    "key_path": startup_folder,
                })

    return items


def _is_enabled(hive, name):
    try:
        key = winreg.OpenKey(hive, DISABLED_KEY, access=winreg.KEY_READ)
        try:
            data, _ = winreg.QueryValueEx(key, name)
            if isinstance(data, bytes) and len(data) >= 4:
                return data[0] == 2
        except OSError:
            pass
        winreg.CloseKey(key)
    except OSError:
        pass
    return True


def set_startup_enabled(item, enabled):
    hive = item.get("hive")
    name = item["name"]
    if hive is None:
        fp = item["command"]
        if not enabled:
            try:
                os.rename(fp, fp + ".disabled")
                return True
            except OSError:
                return False
        else:
            disabled = fp + ".disabled"
            if os.path.exists(disabled):
                try:
                    os.rename(disabled, fp)
                    return True
                except OSError:
                    return False
        return False

    try:
        key = winreg.OpenKey(hive, DISABLED_KEY, access=winreg.KEY_SET_VALUE | winreg.KEY_READ)
    except OSError:
        try:
            key = winreg.CreateKey(hive, DISABLED_KEY)
        except OSError:
            return False

    try:
        value = b"\x02\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00" if enabled \
            else b"\x03\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
        winreg.SetValueEx(key, name, 0, winreg.REG_BINARY, value)
        winreg.CloseKey(key)
        return True
    except OSError:
        return False


def delete_startup_item(item):
    hive = item.get("hive")
    name = item["name"]
    key_path = item["key_path"]
    if hive is None:
        try:
            os.remove(item["command"])
            return True
        except OSError:
            return False
    try:
        key = winreg.OpenKey(hive, key_path, access=winreg.KEY_SET_VALUE)
        winreg.DeleteValue(key, name)
        winreg.CloseKey(key)
        return True
    except OSError:
        return False


def open_in_task_manager():
    subprocess.Popen(["taskmgr.exe", "/7"])
