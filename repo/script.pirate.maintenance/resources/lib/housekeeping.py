"""Inspect Kodi's cache roots without following symlinks or junctions."""

import os
import stat
import time


DAY = 86400
PACKAGE_AGE = 7 * DAY


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _cache_files(root, kind, errors, stop):
    if not root or not os.path.isabs(root) or os.path.dirname(root) == root:
        errors.append("Kodi did not supply a local cache directory")
        return
    if os.path.normcase(os.path.realpath(root)) != os.path.normcase(os.path.normpath(root)):
        errors.append("Skipped redirected cache directory")
        return

    def visit(folder):
        with os.scandir(folder) as entries:
            for entry in entries:
                if stop():
                    return
                try:
                    # Kodi on Windows can report a zero size from DirEntry.stat.
                    info = os.lstat(entry.path)
                    if _linked(info):
                        continue
                    name = entry.name.lower()
                    if stat.S_ISDIR(info.st_mode):
                        if kind == "thumbnails":
                            yield from visit(entry.path)
                    elif stat.S_ISREG(info.st_mode):
                        if kind == "packages" and not name.endswith(".zip"):
                            continue
                        if kind == "temp" and (not name.endswith((".tmp", ".cache"))
                                               or any(part in name for part in (".log", ".db", ".sqlite", ".lock"))):
                            continue
                        yield entry.path, info
                except FileNotFoundError:
                    continue
                except OSError as exc:
                    errors.append("Could not read %s (OS error %s)" % (entry.name, exc.errno))

    try:
        yield from visit(root)
    except FileNotFoundError:
        pass  # Kodi creates some of these directories on demand.
    except OSError as exc:
        errors.append("Could not read %s (OS error %s)" % (kind, exc.errno))


def measure(root, kind, stop):
    usage = {"files": 0, "bytes": 0, "errors": []}
    for _, info in _cache_files(root, kind, usage["errors"], stop):
        usage["files"] += 1
        usage["bytes"] += info.st_size
    return usage


def has_old_files(root, age, packages, stop):
    errors = []
    cutoff = time.time() - age
    kind = "packages" if packages else "temp"
    for _, info in _cache_files(root, kind, errors, stop):
        if 0 < info.st_mtime < cutoff:
            return True, errors
    return False, errors


def prune_old_files(root, age_seconds, packages=False, should_stop=None, now=None):
    result = {"files": 0, "bytes": 0, "errors": [], "cancelled": False}
    busy = should_stop or (lambda: False)

    def stop():
        if busy():
            result["cancelled"] = True
        return result["cancelled"]

    cutoff = (time.time() if now is None else now) - age_seconds
    kind = "packages" if packages else "temp"
    next_check = 0.0

    def scan_stop():
        nonlocal next_check
        if time.monotonic() >= next_check:
            next_check = time.monotonic() + 1
            return stop()
        return result["cancelled"]

    for path, scanned in _cache_files(root, kind, result["errors"], scan_stop):
        if not 0 < scanned.st_mtime < cutoff:
            continue
        try:
            if stop():
                break
            current = os.lstat(path)
            if (not stat.S_ISREG(current.st_mode) or _linked(current)
                    or os.path.normcase(os.path.realpath(path)) != os.path.normcase(path)
                    or (scanned.st_dev, scanned.st_ino) != (current.st_dev, current.st_ino)
                    or scanned.st_mtime_ns != current.st_mtime_ns or scanned.st_size != current.st_size):
                continue
            os.remove(path)
            result["files"] += 1
            if current.st_nlink <= 1:
                result["bytes"] += current.st_size
        except FileNotFoundError:
            continue
        except OSError as exc:
            result["errors"].append("Could not remove %s (OS error %s)" % (os.path.basename(path), exc.errno))
    return result
