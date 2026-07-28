import os
import hashlib
from collections import defaultdict


def find_duplicates(search_paths, min_size=1024, progress_cb=None):
    size_map = defaultdict(list)

    for search_path in search_paths:
        if not os.path.exists(search_path):
            continue
        for root, _, files in os.walk(search_path):
            for f in files:
                fp = os.path.join(root, f)
                try:
                    size = os.path.getsize(fp)
                    if size >= min_size:
                        size_map[size].append(fp)
                except (OSError, PermissionError):
                    pass
                if progress_cb:
                    progress_cb(fp)

    hash_map = defaultdict(list)
    candidates = {size: paths for size, paths in size_map.items() if len(paths) > 1}

    for size, paths in candidates.items():
        for fp in paths:
            try:
                h = _hash_file(fp)
                hash_map[h].append({"path": fp, "size": size, "name": os.path.basename(fp)})
            except (OSError, PermissionError):
                pass

    groups = [group for group in hash_map.values() if len(group) > 1]
    groups.sort(key=lambda g: g[0]["size"] * len(g), reverse=True)
    return groups


def _hash_file(path, block_size=65536):
    h = hashlib.md5()
    with open(path, "rb") as f:
        buf = f.read(block_size)
        while buf:
            h.update(buf)
            buf = f.read(block_size)
    return h.hexdigest()


def delete_files(paths):
    deleted = 0
    errors = 0
    for fp in paths:
        try:
            size = os.path.getsize(fp)
            os.remove(fp)
            deleted += size
        except (OSError, PermissionError):
            errors += 1
    return deleted, errors


def get_wasted_space(groups):
    total = 0
    for group in groups:
        if len(group) > 1:
            size = group[0]["size"]
            total += size * (len(group) - 1)
    return total
