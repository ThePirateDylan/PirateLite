#!/usr/bin/python
# -*- coding: utf-8 -*-

import json
import os
import sqlite3
import stat
import time
from contextlib import closing
from urllib.parse import unquote
import xml.etree.ElementTree as ET

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from resources.lib.housekeeping import DAY, PACKAGE_AGE, has_old_files, measure, prune_old_files


ADDON_ID = "script.pirate.maintenance"
ADDON = xbmcaddon.Addon(ADDON_ID)
TITLE = ADDON.getLocalizedString(32010) or ADDON.getAddonInfo("name")
LOG_PREFIX = "The Pirate Maintenance"


PACKAGES = "special://home/addons/packages"
THUMBNAILS = "special://thumbnails"
MIB = 1024 * 1024
CACHE_TASKS = (("temp", "special://temp", DAY, "temp_files", 5),
               ("temp", "special://home/cache", DAY, "temp_files", 25),
               ("packages", PACKAGES, PACKAGE_AGE, "package_files", 38))



def installer_active():
    # Kodi adds the downloading node to its root while installer jobs exist,
    # including local ZIP jobs that have no repository list item.
    folders, _ = xbmcvfs.listdir("addons://")
    nodes = {name.rstrip("/").rsplit("/", 1)[-1] for name in folders}
    return "user" not in nodes or "downloading" in nodes


def cleanup_is_busy(automatic=False):
    """Do not start or continue automatic deletion while Kodi needs the files."""
    try:
        window = xbmcgui.Window(10000)
        return bool(
            xbmc.Player().isPlaying()
            or xbmc.getCondVisibility(
                "Window.IsActive(busydialog) | Window.IsActive(busydialognocancel)"
            )
            or (automatic and xbmc.getCondVisibility("Window.IsActive(addonbrowser) | Window.IsActive(addoninformation)"))
            or (automatic and xbmc.getCondVisibility("System.HasActiveModalDialog"))
            or window.getProperty("fenlight.tvguide_preload_running") == "true"
            or window.getProperty("fenlight.tvguide_loading")
            or installer_active()
        )
    except Exception:
        # If Kodi's state cannot be determined, leave its files alone.
        return True


class CleanupCancelled(Exception):
    pass


def log(message, level=xbmc.LOGINFO):
    xbmc.log("%s: %s" % (LOG_PREFIX, message), level)


def _new_result():
    return {
        "temp_files": 0,
        "package_files": 0,
        "artwork_entries": 0,
        "bytes_freed": 0,
        "errors": [],
        "cancelled": False,
    }


def _translate(path):
    try:
        return xbmcvfs.translatePath(path)
    except Exception:
        return path


def _json_rpc(method, params=None):
    request = {
        "jsonrpc": "2.0",
        "method": method,
        "params": params or {},
        "id": 1,
    }
    response = xbmc.executeJSONRPC(json.dumps(request))
    try:
        payload = json.loads(response)
    except Exception as exc:
        raise RuntimeError("Kodi returned an invalid JSON-RPC response") from exc

    if "error" in payload:
        error = payload["error"]
        raise RuntimeError("Kodi JSON-RPC error %s: %s" % (error.get("code"), error.get("message")))
    return payload.get("result")


def _get_textures(allowed_urls=None):
    response = _json_rpc("Textures.GetTextures", {"properties": ["url", "cachedurl"]})
    if not isinstance(response, dict):
        raise RuntimeError("Kodi did not return its cached texture list")
    textures = response.get("textures", [])
    return [texture for texture in textures
            if "textureid" in texture and (allowed_urls is None
                or _artwork_key(texture.get("url", "")) in allowed_urls)]


def _clear_textures(result, progress, monitor, start=60, span=39,
                    allowed_urls=None, should_stop=None):
    textures = _get_textures(allowed_urls)
    total = len(textures)
    root = os.path.normpath(_translate(THUMBNAILS))

    for index, texture in enumerate(textures, 1):
        if monitor.abortRequested() or (should_stop is not None and should_stop()):
            raise CleanupCancelled()
        if progress is not None and progress.iscanceled():
            raise CleanupCancelled()
        try:
            relative = texture.get("cachedurl", "")
            path = os.path.normpath(os.path.join(root, relative))
            if (not relative or not os.path.isabs(root) or os.path.isabs(relative)
                    or os.path.normcase(os.path.commonpath((root, path))) != os.path.normcase(root)
                    or os.path.normcase(os.path.realpath(path)) != os.path.normcase(path)):
                raise ValueError("Skipped unexpected thumbnail path")
            try:
                info = os.lstat(path)
            except FileNotFoundError:
                info = None
            if info and not stat.S_ISREG(info.st_mode):
                raise ValueError("Skipped non-file thumbnail")
            _json_rpc("Textures.RemoveTexture", {"textureid": texture["textureid"]})
            result["artwork_entries"] += 1
            if info:
                try:
                    os.lstat(path)
                except FileNotFoundError:
                    if info.st_nlink <= 1:
                        result["bytes_freed"] += info.st_size
                else:
                    result["errors"].append("Thumbnail file still present after cache removal")
        except Exception as exc:
            result["errors"].append(str(exc))

        if progress is not None and (index == 1 or index % 20 == 0 or index == total):
            percent = start + int((float(index) / max(1, total)) * span)
            progress.update(
                min(99, percent),
                "%s\n%d / %d" % (ADDON.getLocalizedString(32023), index, total),
            )
        if index % 20 == 0:
            xbmc.sleep(5)



def _artwork_key(url):
    if url.startswith("image://"):
        url = unquote(url[len("image://"):]).rstrip("/")
    url = url.split("|", 1)[0]
    return os.path.normcase(_translate(url)).replace("\\", "/")


def _pirate_artwork_urls():
    """Only add-on branding, never posters, fanart from widgets, or user media."""
    urls = set()
    ids = ("skin.pirate", "plugin.video.pirate", "repository.pirate",
           "resource.uisounds.pirate", "screensaver.pirate", "script.pirate.widgets",
           "plugin.video.tmdb.pirate.helper", "script.pirate.toolbox",
           "script.pirate.shortcuts", "script.pirate.helper", "script.module.pirate",
           "script.pirate.maintenance")
    for addon_id in ids:
        try:
            addon_path = xbmcaddon.Addon(addon_id).getAddonInfo("path")
            handle = xbmcvfs.File(os.path.join(addon_path, "addon.xml"))
            try:
                root = ET.fromstring(handle.read())
            finally:
                handle.close()
            assets = root.findall("./extension[@point='xbmc.addon.metadata']/assets/*")
            paths = [item.text for item in assets if item.tag in ("icon", "fanart") and item.text]
            paths += ["icon.png", "fanart.jpg"]
            if addon_id == "skin.pirate":
                paths += ["skin_icon.png", "media/branding/thepirate-logo.png"]
            elif addon_id == "plugin.video.pirate":
                paths += ["resources/media/addon_icons/pirate_icon.png",
                          "resources/media/fenlight_fanart_01.jpg", "resources/media/thepirate-logo.png"]
            for path in paths:
                urls.add(_artwork_key(os.path.join(addon_path, path)))
                urls.add(_artwork_key("special://home/addons/%s/%s" % (addon_id, path)))
        except Exception:
            # An optional Pirate component may not be installed on this profile.
            continue
    return urls



def _format_size(byte_count):
    size = float(byte_count)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if size < 1024 or unit == "GiB":
            return "%.1f %s" % (size, unit)
        size /= 1024


def storage_usage(monitor):
    # Read-only scans can span thousands of thumbnails. Sample Kodi's busy
    # state once a second and discard interrupted samples.
    next_check = 0.0

    def stop():
        nonlocal next_check
        if monitor.abortRequested():
            raise CleanupCancelled()
        if time.monotonic() >= next_check:
            next_check = time.monotonic() + 1
            if cleanup_is_busy():
                raise CleanupCancelled()
        return False

    stop()
    return {kind: measure(_translate(path), kind, stop)
            for kind, path in (("packages", PACKAGES), ("thumbnails", THUMBNAILS))}


def usage_line(kind, usage):
    label = 32036 if kind == "packages" else 32037
    line = ADDON.getLocalizedString(label) % (usage["files"], _format_size(usage["bytes"]))
    if usage["errors"]:
        line += " " + ADDON.getLocalizedString(32038)
    return line


def check_storage(monitor):
    usage = storage_usage(monitor)
    now = int(time.time())
    for kind, stats in usage.items():
        for error in stats["errors"]:
            log(error, xbmc.LOGWARNING)
        if kind == "packages":
            over = (stats["files"] >= ADDON.getSettingInt("package_limit_count") or
                    stats["bytes"] >= ADDON.getSettingInt("package_limit_mib") * MIB)
        else:
            over = stats["bytes"] >= ADDON.getSettingInt("thumbnail_limit_mib") * MIB
        if not over:
            continue
        key = "last_warning_" + kind
        try:
            elapsed = now - int(ADDON.getSetting(key) or 0)
        except ValueError:
            elapsed = 7 * DAY
        if 0 <= elapsed < 7 * DAY:
            continue
        xbmcgui.Dialog().notification(TITLE, usage_line(kind, stats) + ". " +
                                      ADDON.getLocalizedString(32039), ADDON.getAddonInfo("icon"), 9000, False)
        ADDON.setSetting(key, str(now))


def _clean(scopes, monitor, progress, automatic):
    result = _new_result()

    def stop():
        return (monitor.abortRequested() or (progress is not None and progress.iscanceled())
                or cleanup_is_busy(automatic))

    try:
        # Kodi can run the service and multiple manual script invocations in
        # separate interpreters. The OS releases this lock even after a crash.
        profile = _translate(ADDON.getAddonInfo("profile"))
        if not os.path.isabs(profile):
            raise OSError("Maintenance profile unavailable")
        os.makedirs(profile, exist_ok=True)
        with closing(sqlite3.connect(os.path.join(profile, "cleanup-lock.sqlite"), timeout=0)) as lock:
            lock.execute("BEGIN IMMEDIATE")
            seen = set()
            for kind, path, age, key, percent in CACHE_TASKS:
                if kind not in scopes:
                    continue
                if stop():
                    raise CleanupCancelled()
                folder = _translate(path)
                canonical = os.path.normcase(os.path.realpath(folder))
                if canonical in seen:
                    continue
                seen.add(canonical)
                if progress:
                    progress.update(percent, ADDON.getLocalizedString(32022 if kind == "packages" else 32021))
                part = prune_old_files(folder, age, packages=kind == "packages", should_stop=stop)
                result[key] += part["files"]
                result["bytes_freed"] += part["bytes"]
                result["errors"].extend(part["errors"])
                if part["cancelled"]:
                    raise CleanupCancelled()
            if "artwork" in scopes or "branding" in scopes:
                if stop():
                    raise CleanupCancelled()
                urls = _pirate_artwork_urls() if "branding" in scopes else None
                _clear_textures(result, progress, monitor, allowed_urls=urls, should_stop=stop)
    except CleanupCancelled:
        result["cancelled"] = True
    except Exception as exc:
        result["errors"].append(str(exc))
    return result


def report(result, startup=False):
    for error in result["errors"]:
        log(error, xbmc.LOGWARNING)
    heading = 32015 if result["cancelled"] else 32031 if result["errors"] else 32014
    summary = ADDON.getLocalizedString(32030) % (
        result["temp_files"], result["package_files"], result["artwork_entries"],
        _format_size(result["bytes_freed"]))
    if startup and heading == 32014 and not any(result[k] for k in ("temp_files", "package_files", "artwork_entries")):
        summary = ADDON.getLocalizedString(32034)
    log(summary)
    xbmcgui.Dialog().notification(ADDON.getLocalizedString(heading), summary,
                                  ADDON.getAddonInfo("icon"), 7000, False)


def startup_needs_consent(monitor):
    if ADDON.getSettingBool("startup_clear_artwork"):
        return True
    for kind, path, age, _, _ in CACHE_TASKS:
        eligible, errors = has_old_files(_translate(path), age, kind == "packages", monitor.abortRequested)
        for error in errors:
            log(error, xbmc.LOGWARNING)
        if eligible or errors:
            return True
    return False


def run_startup_cleanup(include_artwork=False, monitor=None):
    scopes = ("temp", "packages", "artwork") if include_artwork else ("temp", "packages")
    return _clean(scopes, monitor or xbmc.Monitor(), None, True)


def run_manual():
    dialog = xbmcgui.Dialog()
    monitor = xbmc.Monitor()
    try:
        usage = storage_usage(monitor)
    except CleanupCancelled:
        dialog.notification(TITLE, ADDON.getLocalizedString(32013))
        return
    for stats in usage.values():
        for error in stats["errors"]:
            log(error, xbmc.LOGWARNING)
    choices = [(usage_line("packages", usage["packages"]), ("packages",), 32040),
               (usage_line("thumbnails", usage["thumbnails"]), ("artwork",), 32041),
               (ADDON.getLocalizedString(32001), ("temp", "packages", "artwork"), 32012),
               (ADDON.getLocalizedString(32033), ("branding",), 32042)]
    selected = dialog.select(ADDON.getLocalizedString(32011),
                             [row[0] for row in choices] + [ADDON.getLocalizedString(32029)])
    if not 0 <= selected < len(choices):
        return
    label, scopes, prompt = choices[selected]
    if not dialog.yesno(label, ADDON.getLocalizedString(prompt)):
        return
    progress = xbmcgui.DialogProgress()
    progress.create(TITLE, ADDON.getLocalizedString(32024))
    try:
        result = _clean(scopes, monitor, progress, False)
    finally:
        progress.close()
    report(result)
