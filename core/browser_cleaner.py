import os
import json
import shutil
import sqlite3

BROWSERS = {
    "Google Chrome": {
        "base": os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "User Data"),
        "profiles": ["Default", "Profile 1", "Profile 2", "Profile 3"],
        "cache_dirs": ["Cache", "Code Cache", "GPUCache", "ShaderCache"],
        "data_files": {
            "cookies": "Cookies",
            "history": "History",
            "downloads": "History",
        },
        "extensions_dir": "Extensions",
    },
    "Microsoft Edge": {
        "base": os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Edge", "User Data"),
        "profiles": ["Default", "Profile 1"],
        "cache_dirs": ["Cache", "Code Cache", "GPUCache"],
        "data_files": {
            "cookies": "Cookies",
            "history": "History",
        },
        "extensions_dir": "Extensions",
    },
    "Mozilla Firefox": {
        "base": os.path.join(os.environ.get("APPDATA", ""), "Mozilla", "Firefox", "Profiles"),
        "profiles": [],
        "cache_dirs": ["cache2"],
        "data_files": {
            "cookies": "cookies.sqlite",
            "history": "places.sqlite",
        },
        "extensions_dir": "extensions",
        "is_firefox": True,
    },
    "Opera GX": {
        "base": os.path.join(os.environ.get("APPDATA", ""), "Opera Software", "Opera GX Stable"),
        "profiles": [""],
        "cache_dirs": ["Cache", "Code Cache"],
        "data_files": {
            "cookies": "Cookies",
            "history": "History",
        },
        "extensions_dir": "Extensions",
    },
    "Brave": {
        "base": os.path.join(os.environ.get("LOCALAPPDATA", ""), "BraveSoftware", "Brave-Browser", "User Data"),
        "profiles": ["Default", "Profile 1"],
        "cache_dirs": ["Cache", "Code Cache", "GPUCache"],
        "data_files": {
            "cookies": "Cookies",
            "history": "History",
        },
        "extensions_dir": "Extensions",
    },
}


def get_installed_browsers():
    found = []
    for name, cfg in BROWSERS.items():
        if os.path.exists(cfg["base"]):
            found.append(name)
    return found


def _get_dir_size(path):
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


def _get_firefox_profiles(base):
    profiles = []
    if not os.path.exists(base):
        return profiles
    for d in os.listdir(base):
        full = os.path.join(base, d)
        if os.path.isdir(full):
            profiles.append(full)
    return profiles


def scan_browser_data(browsers, data_types, progress_cb=None):
    results = []
    for browser_name in browsers:
        cfg = BROWSERS.get(browser_name)
        if not cfg or not os.path.exists(cfg["base"]):
            continue

        if cfg.get("is_firefox"):
            profiles = _get_firefox_profiles(cfg["base"])
        else:
            profiles = [
                os.path.join(cfg["base"], p)
                for p in cfg["profiles"]
                if os.path.exists(os.path.join(cfg["base"], p))
            ]

        for profile_path in profiles:
            if "cache" in data_types:
                for cache_dir in cfg["cache_dirs"]:
                    full = os.path.join(profile_path, cache_dir)
                    if os.path.exists(full):
                        size = _get_dir_size(full)
                        if size > 0:
                            results.append({
                                "browser": browser_name,
                                "type": "Cache",
                                "path": full,
                                "size": size,
                                "selected": True,
                            })

            for dtype in ("cookies", "history"):
                if dtype not in data_types:
                    continue
                fname = cfg["data_files"].get(dtype)
                if not fname:
                    continue
                fp = os.path.join(profile_path, fname)
                if os.path.exists(fp):
                    size = os.path.getsize(fp)
                    results.append({
                        "browser": browser_name,
                        "type": dtype.capitalize(),
                        "path": fp,
                        "size": size,
                        "selected": True,
                    })

        if progress_cb:
            progress_cb(browser_name)

    return results


def clean_browser_items(items, cookie_whitelist=None, progress_cb=None):
    cleaned = 0
    errors = 0
    for item in items:
        path = item["path"]
        dtype = item["type"]
        if not os.path.exists(path):
            continue
        try:
            if dtype == "Cache" and os.path.isdir(path):
                for root, dirs, files in os.walk(path, topdown=False):
                    for f in files:
                        fp = os.path.join(root, f)
                        try:
                            sz = os.path.getsize(fp)
                            os.remove(fp)
                            cleaned += sz
                        except (OSError, PermissionError):
                            errors += 1
            elif dtype == "Cookies" and cookie_whitelist:
                cleaned += _clean_cookies_with_whitelist(path, cookie_whitelist)
            else:
                if os.path.isfile(path):
                    sz = os.path.getsize(path)
                    try:
                        os.remove(path)
                        cleaned += sz
                    except (OSError, PermissionError):
                        errors += 1
        except Exception:
            errors += 1
        if progress_cb:
            progress_cb(item["browser"], item["type"])
    return cleaned, errors


def _clean_cookies_with_whitelist(db_path, whitelist):
    cleaned = 0
    tmp = db_path + ".tmp_clean"
    try:
        shutil.copy2(db_path, tmp)
        conn = sqlite3.connect(tmp)
        cur = conn.cursor()
        try:
            if whitelist:
                placeholders = ",".join("?" for _ in whitelist)
                cur.execute(f"DELETE FROM cookies WHERE host_key NOT IN ({placeholders})", whitelist)
            else:
                cur.execute("DELETE FROM cookies")
            cleaned = cur.rowcount * 512
            conn.commit()
        finally:
            conn.close()
        shutil.move(tmp, db_path)
    except Exception:
        try:
            os.remove(tmp)
        except Exception:
            pass
    return cleaned


def get_browser_extensions():
    extensions = []
    for browser_name, cfg in BROWSERS.items():
        if not os.path.exists(cfg["base"]):
            continue
        if cfg.get("is_firefox"):
            profiles = _get_firefox_profiles(cfg["base"])
        else:
            profiles = [
                os.path.join(cfg["base"], p)
                for p in cfg["profiles"]
                if os.path.exists(os.path.join(cfg["base"], p))
            ]
        for profile_path in profiles:
            ext_dir = os.path.join(profile_path, cfg.get("extensions_dir", "Extensions"))
            if not os.path.exists(ext_dir):
                continue
            for ext_id in os.listdir(ext_dir):
                ext_path = os.path.join(ext_dir, ext_id)
                if not os.path.isdir(ext_path):
                    continue
                name, version, desc = _parse_extension(ext_path, cfg.get("is_firefox", False))
                extensions.append({
                    "browser": browser_name,
                    "id": ext_id,
                    "name": name,
                    "version": version,
                    "description": desc,
                    "path": ext_path,
                })
    return extensions


def _parse_extension(ext_path, is_firefox=False):
    if is_firefox:
        manifest = os.path.join(ext_path, "manifest.json")
    else:
        manifest = None
        for version_dir in os.listdir(ext_path):
            candidate = os.path.join(ext_path, version_dir, "manifest.json")
            if os.path.exists(candidate):
                manifest = candidate
                break
    if not manifest or not os.path.exists(manifest):
        return os.path.basename(ext_path), "?", ""
    try:
        with open(manifest, encoding="utf-8", errors="ignore") as f:
            data = json.load(f)
        name = data.get("name", os.path.basename(ext_path))
        if name.startswith("__MSG_"):
            name = os.path.basename(ext_path)
        version = data.get("version", "?")
        desc = data.get("description", "")
        if desc.startswith("__MSG_"):
            desc = ""
        return name, version, desc
    except Exception:
        return os.path.basename(ext_path), "?", ""
