import re
import subprocess


def check_winget_available():
    try:
        result = subprocess.run(
            ["winget", "--version"],
            capture_output=True, text=True, timeout=10
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def get_upgradable(progress_cb=None):
    if not check_winget_available():
        return [], "winget not available. Install App Installer from the Microsoft Store."

    try:
        result = subprocess.run(
            ["winget", "upgrade", "--include-unknown"],
            capture_output=True, text=True, timeout=120,
            encoding="utf-8", errors="replace"
        )
        output = result.stdout
        apps = _parse_winget_upgrade(output)
        return apps, None
    except subprocess.TimeoutExpired:
        return [], "winget timed out"
    except Exception as e:
        return [], str(e)


def _parse_winget_upgrade(output):
    apps = []
    lines = output.splitlines()
    header_idx = None
    separator_idx = None

    for i, line in enumerate(lines):
        if re.search(r"Name\s+Id\s+Version\s+Available", line, re.IGNORECASE):
            header_idx = i
        if header_idx is not None and re.match(r"[-\s]+$", line) and i > header_idx:
            separator_idx = i
            break

    if header_idx is None or separator_idx is None:
        return apps

    header_line = lines[header_idx]
    col_name = header_line.index("Name") if "Name" in header_line else 0
    col_id = header_line.index("Id") if "Id" in header_line else 30
    col_version = header_line.index("Version") if "Version" in header_line else 55
    col_available = header_line.index("Available") if "Available" in header_line else 70

    for line in lines[separator_idx + 1:]:
        if not line.strip() or line.startswith(" ") and len(line.strip()) < 5:
            continue
        if len(line) < col_available:
            continue
        try:
            name = line[col_name:col_id].strip()
            app_id = line[col_id:col_version].strip()
            version = line[col_version:col_available].strip()
            available = line[col_available:].strip().split()[0] if len(line) > col_available else ""
            if name and app_id and available and available.lower() not in ("available", "source"):
                apps.append({
                    "name": name,
                    "id": app_id,
                    "current": version,
                    "available": available,
                })
        except (IndexError, ValueError):
            pass

    return apps


def upgrade_app(app_id, progress_cb=None):
    try:
        result = subprocess.run(
            ["winget", "upgrade", "--id", app_id, "--silent", "--accept-package-agreements",
             "--accept-source-agreements"],
            capture_output=True, text=True, timeout=300,
            encoding="utf-8", errors="replace"
        )
        success = result.returncode == 0
        msg = result.stdout if success else result.stderr
        return success, msg
    except subprocess.TimeoutExpired:
        return False, "Update timed out"
    except Exception as e:
        return False, str(e)


def upgrade_all(apps, progress_cb=None):
    results = []
    for app in apps:
        if progress_cb:
            progress_cb(app["name"])
        success, msg = upgrade_app(app["id"])
        results.append({"name": app["name"], "success": success, "message": msg})
    return results
