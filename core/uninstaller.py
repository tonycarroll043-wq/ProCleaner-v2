import winreg
import subprocess
import os

UNINSTALL_KEYS = [
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_CURRENT_USER,  r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
]

_STR_FIELDS = [
    ("DisplayName",    "name"),
    ("DisplayVersion", "version"),
    ("Publisher",      "publisher"),
    ("InstallDate",    "install_date"),
    ("InstallLocation","install_location"),
    ("UninstallString","uninstall_string"),
    ("QuietUninstallString", "quiet_uninstall"),
]


def get_installed_software():
    apps = {}
    for hive, key_path in UNINSTALL_KEYS:
        try:
            key = winreg.OpenKey(hive, key_path, access=winreg.KEY_READ)
        except OSError:
            continue
        i = 0
        while True:
            try:
                subkey_name = winreg.EnumKey(key, i)
                sub_path = key_path + "\\" + subkey_name
                try:
                    sub = winreg.OpenKey(hive, sub_path, access=winreg.KEY_READ)
                    app = _read_app(sub, hive, sub_path)
                    if app and app["name"] and app["name"] not in apps:
                        apps[app["name"]] = app
                    winreg.CloseKey(sub)
                except OSError:
                    pass
                i += 1
            except OSError:
                break
        winreg.CloseKey(key)
    result = sorted(apps.values(), key=lambda x: x["name"].lower())
    return result


def _read_app(key, hive, key_path):
    app = {"hive": hive, "key_path": key_path}
    for reg_name, attr in _STR_FIELDS:
        try:
            val, _ = winreg.QueryValueEx(key, reg_name)
            app[attr] = str(val).strip() if val else ""
        except OSError:
            app[attr] = ""

    try:
        system_component, _ = winreg.QueryValueEx(key, "SystemComponent")
        if system_component == 1:
            return None
    except OSError:
        pass

    if not app.get("name"):
        return None
    if not app.get("uninstall_string") and not app.get("install_location"):
        return None

    try:
        size_val, _ = winreg.QueryValueEx(key, "EstimatedSize")
        app["size"] = int(size_val) * 1024
    except OSError:
        app["size"] = 0

    return app


def uninstall_software(app):
    uninstall_cmd = app.get("quiet_uninstall") or app.get("uninstall_string", "")
    if not uninstall_cmd:
        return False, "No uninstall command found"
    try:
        if uninstall_cmd.lower().startswith("msiexec"):
            cmd = uninstall_cmd.replace("/I", "/X").replace("/i", "/X")
            if "/qn" not in cmd.lower() and "/quiet" not in cmd.lower():
                cmd += " /qn"
            subprocess.Popen(cmd, shell=True)
        else:
            subprocess.Popen(uninstall_cmd, shell=True)
        return True, "Uninstall started"
    except Exception as e:
        return False, str(e)


def force_remove_registry(app):
    hive = app.get("hive")
    key_path = app.get("key_path", "")
    if not hive or not key_path:
        return False
    try:
        _delete_key_recursive(hive, key_path)
        return True
    except OSError:
        return False


def _delete_key_recursive(hive, key_path):
    try:
        key = winreg.OpenKey(hive, key_path, access=winreg.KEY_ALL_ACCESS)
        while True:
            try:
                subkey_name = winreg.EnumKey(key, 0)
                _delete_key_recursive(hive, key_path + "\\" + subkey_name)
            except OSError:
                break
        winreg.CloseKey(key)
        winreg.DeleteKey(hive, key_path)
    except OSError:
        pass


def open_programs_and_features():
    subprocess.Popen(["control.exe", "appwiz.cpl"])
