import os
import platform
import subprocess
import winreg

import psutil


def run_health_check(progress_cb=None):
    checks = []

    if progress_cb: progress_cb("CPU Usage")
    checks.append(_check_cpu())

    if progress_cb: progress_cb("RAM Usage")
    checks.append(_check_ram())

    if progress_cb: progress_cb("Disk Health")
    checks += _check_disks()

    if progress_cb: progress_cb("Startup Items")
    checks.append(_check_startup_count())

    if progress_cb: progress_cb("Windows Updates")
    checks.append(_check_windows_updates())

    if progress_cb: progress_cb("Antivirus")
    checks.append(_check_antivirus())

    if progress_cb: progress_cb("Firewall")
    checks.append(_check_firewall())

    if progress_cb: progress_cb("Windows Version")
    checks.append(_check_windows_version())

    if progress_cb: progress_cb("Temp Files")
    checks.append(_check_temp_size())

    if progress_cb: progress_cb("Running Processes")
    checks.append(_check_processes())

    if progress_cb: progress_cb("Battery")
    battery = _check_battery()
    if battery:
        checks.append(battery)

    return [c for c in checks if c is not None]


def _check_cpu():
    usage = psutil.cpu_percent(interval=1)
    freq = psutil.cpu_freq()
    count = psutil.cpu_count(logical=False)
    logical = psutil.cpu_count(logical=True)
    freq_str = f"{freq.current:.0f} MHz" if freq else "N/A"
    status = "good" if usage < 70 else ("warn" if usage < 90 else "bad")
    return {
        "category": "Performance",
        "name": "CPU Usage",
        "value": f"{usage:.1f}%",
        "detail": f"{count} cores / {logical} threads @ {freq_str}",
        "status": status,
    }


def _check_ram():
    mem = psutil.virtual_memory()
    pct = mem.percent
    status = "good" if pct < 70 else ("warn" if pct < 85 else "bad")
    total_gb = mem.total / (1024 ** 3)
    avail_gb = mem.available / (1024 ** 3)
    return {
        "category": "Performance",
        "name": "RAM Usage",
        "value": f"{pct:.1f}%",
        "detail": f"{avail_gb:.1f} GB free of {total_gb:.1f} GB",
        "status": status,
    }


def _check_disks():
    results = []
    for part in psutil.disk_partitions():
        if "cdrom" in part.opts or part.fstype == "":
            continue
        try:
            usage = psutil.disk_usage(part.mountpoint)
            pct = usage.percent
            free_gb = usage.free / (1024 ** 3)
            total_gb = usage.total / (1024 ** 3)
            status = "good" if pct < 80 else ("warn" if pct < 90 else "bad")
            results.append({
                "category": "Storage",
                "name": f"Disk {part.device.rstrip(chr(92))}",
                "value": f"{pct:.1f}% used",
                "detail": f"{free_gb:.1f} GB free of {total_gb:.1f} GB",
                "status": status,
            })
        except (OSError, PermissionError):
            pass
    return results


def _check_startup_count():
    count = 0
    run_keys = [
        (winreg.HKEY_CURRENT_USER,  r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"),
    ]
    for hive, key_path in run_keys:
        try:
            key = winreg.OpenKey(hive, key_path)
            i = 0
            while True:
                try:
                    winreg.EnumValue(key, i)
                    count += 1
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
        except OSError:
            pass
    status = "good" if count < 10 else ("warn" if count < 20 else "bad")
    return {
        "category": "Startup",
        "name": "Startup Programs",
        "value": str(count),
        "detail": "Items loading at boot" + (" — consider disabling unused ones" if count >= 10 else ""),
        "status": status,
    }


def _check_windows_updates():
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             "(New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher().Search('IsInstalled=0 and Type=\'Software\'').Updates.Count"],
            capture_output=True, text=True, timeout=30
        )
        count_str = result.stdout.strip()
        count = int(count_str) if count_str.isdigit() else -1
        if count == -1:
            return {"category": "Security", "name": "Windows Updates", "value": "Unknown",
                    "detail": "Could not check update status", "status": "warn"}
        status = "good" if count == 0 else ("warn" if count < 5 else "bad")
        return {
            "category": "Security",
            "name": "Windows Updates",
            "value": f"{count} pending" if count > 0 else "Up to date",
            "detail": f"{count} updates waiting to install" if count > 0 else "System is fully updated",
            "status": status,
        }
    except Exception:
        return {"category": "Security", "name": "Windows Updates", "value": "Unknown",
                "detail": "Could not check", "status": "warn"}


def _check_antivirus():
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             "Get-MpComputerStatus | Select-Object -ExpandProperty AMRunningMode"],
            capture_output=True, text=True, timeout=15
        )
        output = result.stdout.strip()
        if "Normal" in output or "Passive" in output:
            return {"category": "Security", "name": "Antivirus", "value": "Active",
                    "detail": f"Windows Defender: {output}", "status": "good"}
        if output:
            return {"category": "Security", "name": "Antivirus", "value": output,
                    "detail": "Windows Defender status", "status": "warn"}
    except Exception:
        pass
    return {"category": "Security", "name": "Antivirus", "value": "Unknown",
            "detail": "Could not query antivirus status", "status": "warn"}


def _check_firewall():
    try:
        result = subprocess.run(
            ["netsh", "advfirewall", "show", "allprofiles", "state"],
            capture_output=True, text=True, timeout=10
        )
        output = result.stdout
        if "ON" in output.upper():
            return {"category": "Security", "name": "Firewall", "value": "Enabled",
                    "detail": "Windows Firewall is active", "status": "good"}
        return {"category": "Security", "name": "Firewall", "value": "Disabled",
                "detail": "Windows Firewall is OFF!", "status": "bad"}
    except Exception:
        return {"category": "Security", "name": "Firewall", "value": "Unknown",
                "detail": "Could not check firewall", "status": "warn"}


def _check_windows_version():
    ver = platform.version()
    release = platform.release()
    build = platform.version().split(".")[-1] if "." in platform.version() else "?"
    return {
        "category": "System",
        "name": "Windows Version",
        "value": f"Windows {release}",
        "detail": f"Build {build} — {ver}",
        "status": "good",
    }


def _check_temp_size():
    temp = os.environ.get("TEMP", "")
    total = 0
    if os.path.exists(temp):
        for root, _, files in os.walk(temp):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except (OSError, PermissionError):
                    pass
    gb = total / (1024 ** 3)
    mb = total / (1024 ** 2)
    status = "good" if total < 500 * 1024 * 1024 else ("warn" if total < 2 * 1024 ** 3 else "bad")
    return {
        "category": "Storage",
        "name": "Temp Files",
        "value": f"{mb:.1f} MB" if mb < 1024 else f"{gb:.2f} GB",
        "detail": "User temp directory size",
        "status": status,
    }


def _check_processes():
    count = len(psutil.pids())
    status = "good" if count < 150 else ("warn" if count < 250 else "bad")
    return {
        "category": "Performance",
        "name": "Running Processes",
        "value": str(count),
        "detail": "Total active processes",
        "status": status,
    }


def _check_battery():
    battery = psutil.sensors_battery()
    if battery is None:
        return None
    pct = battery.percent
    plugged = battery.power_plugged
    status = "good" if pct > 20 or plugged else ("warn" if pct > 10 else "bad")
    return {
        "category": "Hardware",
        "name": "Battery",
        "value": f"{pct:.0f}%",
        "detail": "Charging" if plugged else f"{pct:.0f}% remaining",
        "status": status,
    }


def get_background_processes():
    procs = []
    for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info", "status"]):
        try:
            info = proc.info
            mem_mb = info["memory_info"].rss / (1024 * 1024) if info["memory_info"] else 0
            procs.append({
                "pid": info["pid"],
                "name": info["name"],
                "cpu": info["cpu_percent"] or 0,
                "memory_mb": mem_mb,
                "status": info["status"],
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    procs.sort(key=lambda x: x["memory_mb"], reverse=True)
    return procs


def kill_process(pid):
    try:
        p = psutil.Process(pid)
        p.kill()
        return True
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False
