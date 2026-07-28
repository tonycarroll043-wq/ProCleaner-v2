import json
import subprocess

# Uses the built-in Windows Update Agent COM API (no extra module needed,
# unlike PSWindowsUpdate) filtered to Type='Driver'. Some systems/policies
# disable driver offers via Windows Update entirely, in which case Search()
# just returns zero results — that's reported as "no updates found", not
# an error.

_SEARCH_PS1 = r"""
$ErrorActionPreference = 'Stop'
$Session = New-Object -ComObject Microsoft.Update.Session
$Searcher = $Session.CreateUpdateSearcher()
$Result = $Searcher.Search("IsInstalled=0 and Type='Driver'")
$out = @()
foreach ($u in $Result.Updates) {
    $out += [PSCustomObject]@{
        Title       = $u.Title
        Description = $u.Description
        Size        = $u.MaxDownloadSize
        KB          = ($u.KBArticleIDs -join ",")
        Provider    = $u.DriverProvider
        DeviceClass = $u.DriverClass
    }
}
$out | ConvertTo-Json -Compress
"""

_INSTALL_PS1_TEMPLATE = r"""
$ErrorActionPreference = 'Stop'
$titles = @({titles})
$Session = New-Object -ComObject Microsoft.Update.Session
$Searcher = $Session.CreateUpdateSearcher()
$Result = $Searcher.Search("IsInstalled=0 and Type='Driver'")
$toInstall = New-Object -ComObject Microsoft.Update.UpdateColl
foreach ($u in $Result.Updates) {{
    if ($titles -contains $u.Title) {{
        if ($u.EulaAccepted -eq $false) {{ $u.AcceptEula() | Out-Null }}
        $toInstall.Add($u) | Out-Null
    }}
}}
if ($toInstall.Count -eq 0) {{
    [PSCustomObject]@{{ installed = 0; failed = 0; reboot_required = $false;
        error = "No matching updates found - they may already be installed or no longer offered" }} | ConvertTo-Json -Compress
    exit 0
}}
$Downloader = $Session.CreateUpdateDownloader()
$Downloader.Updates = $toInstall
$Downloader.Download() | Out-Null
$Installer = $Session.CreateUpdateInstaller()
$Installer.Updates = $toInstall
$InstallResult = $Installer.Install()
$installed = 0
$failed = 0
for ($i = 0; $i -lt $toInstall.Count; $i++) {{
    $r = $InstallResult.GetUpdateResult($i)
    if ($r.ResultCode -eq 2) {{ $installed++ }} else {{ $failed++ }}
}}
[PSCustomObject]@{{ installed = $installed; failed = $failed;
    reboot_required = [bool]$InstallResult.RebootRequired; error = $null }} | ConvertTo-Json -Compress
"""

_RESTORE_POINT_PS1 = (
    "Checkpoint-Computer -Description 'ProCleaner - before driver update' "
    "-RestorePointType 'MODIFY_SETTINGS'"
)


def _run_powershell(script, timeout):
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True, text=True, timeout=timeout,
    )


# Only these driver categories are surfaced — everything else Windows Update
# might offer (printers, HID, smart cards, etc.) is filtered out. Matched by
# keyword against WU's DriverClass plus the update title/description, since
# the exact DriverClass string varies by device (e.g. "Net" vs "Network").
_CATEGORY_KEYWORDS = {
    "Audio": ("audio", "sound", "media"),
    "Connectivity": ("net", "network", "bluetooth", "wireless", "wifi", "modem", "ethernet"),
    "Display": ("display", "video", "graphics", "monitor"),
    "System": ("system", "chipset", "motherboard", "smbus"),
}


def _categorize(device_class, name, description):
    text = f"{device_class} {name} {description}".lower()
    for category, keywords in _CATEGORY_KEYWORDS.items():
        if any(k in text for k in keywords):
            return category
    return None


def scan_driver_updates(progress_cb=None):
    """Returns (updates, error_message)."""
    if progress_cb:
        progress_cb("Querying Windows Update for driver updates")
    try:
        result = _run_powershell(_SEARCH_PS1, timeout=180)
    except subprocess.TimeoutExpired:
        return [], "Driver update search timed out"
    except Exception as e:
        return [], str(e)
    if result.returncode != 0:
        return [], (result.stderr or "Windows Update search failed").strip()

    out = result.stdout.strip()
    if not out:
        return [], None
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return [], "Could not parse Windows Update response"
    if isinstance(data, dict):
        data = [data]

    updates = []
    for d in data:
        name = d.get("Title") or "Unknown driver"
        device_class = d.get("DeviceClass") or ""
        description = d.get("Description") or ""
        category = _categorize(device_class, name, description)
        if category is None:
            continue  # out of scope: only Audio / Connectivity / Display / System
        updates.append({
            "name": name,
            "category": category,
            "provider": d.get("Provider") or "",
            "device_class": device_class,
            "kb": d.get("KB") or "",
            "size": int(d.get("Size") or 0),
            "description": description,
            "selected": False,  # opt-in: driver installs are riskier than software updates
        })
    return updates, None


def install_driver_updates(updates, progress_cb=None):
    """updates: list of driver dicts from scan_driver_updates (matched by title).
    Returns (installed, failed, reboot_required, error_message)."""
    if not updates:
        return 0, 0, False, "No updates selected"
    if progress_cb:
        progress_cb("Downloading and installing driver updates (this can take a while)")
    titles = [u["name"] for u in updates]
    ps_titles = ",".join("'" + t.replace("'", "''") + "'" for t in titles)
    script = _INSTALL_PS1_TEMPLATE.format(titles=ps_titles)
    try:
        result = _run_powershell(script, timeout=1800)
    except subprocess.TimeoutExpired:
        return 0, len(updates), False, "Install timed out"
    except Exception as e:
        return 0, len(updates), False, str(e)

    out = result.stdout.strip()
    try:
        data = json.loads(out)
    except Exception:
        return 0, len(updates), False, (result.stderr or out or "Unknown error").strip()
    return (
        data.get("installed", 0),
        data.get("failed", 0),
        bool(data.get("reboot_required")),
        data.get("error"),
    )


def create_restore_point():
    """Best-effort — fails harmlessly if System Restore is off or a restore
    point was already created in the last 24h (Windows' own throttling)."""
    try:
        result = _run_powershell(_RESTORE_POINT_PS1, timeout=120)
        if result.returncode == 0:
            return True, None
        return False, (result.stderr or "Could not create a restore point").strip()
    except Exception as e:
        return False, str(e)
