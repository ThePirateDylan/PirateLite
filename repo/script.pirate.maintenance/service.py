#!/usr/bin/python
# -*- coding: utf-8 -*-

import time

import xbmc
import xbmcaddon
import xbmcgui

from resources.lib.maintenance import (CleanupCancelled, check_storage, cleanup_is_busy,
                                       report, run_startup_cleanup, startup_needs_consent)


ADDON_ID = "script.pirate.maintenance"
STARTUP_DELAY = 3
MAX_IDLE_WAIT = 1800


def log(message, level=xbmc.LOGINFO):
    xbmc.log("The Pirate Maintenance: %s" % message, level)


def _apply_startup_defaults(addon):
    """Migrate the old forced thumbnail wipe to the conservative startup policy."""
    if addon.getSetting("startup_policy_migrated") == "true":
        return
    addon.setSetting("startup_clear_artwork", "false")
    addon.setSetting("startup_defaults_migrated", "true")
    addon.setSetting("startup_policy_migrated", "true")


def run():
    addon = xbmcaddon.Addon(ADDON_ID)
    monitor = xbmc.Monitor()
    _apply_startup_defaults(addon)
    if monitor.waitForAbort(STARTUP_DELAY):
        return

    startup = addon.getSettingBool("startup_cleanup")
    deadline = time.monotonic() + MAX_IDLE_WAIT
    next_scan = 0
    while not monitor.abortRequested():
        now = time.monotonic()
        if startup and now >= deadline:
            startup = False
            log("Startup cleanup deferred until next launch")
        if (startup or now >= next_scan) and not cleanup_is_busy(automatic=True):
            if now >= next_scan:
                try:
                    if addon.getSettingBool("storage_monitor"):
                        check_storage(monitor)
                    next_scan = now + 6 * 3600
                except CleanupCancelled:
                    next_scan = now + 60
                except Exception as exc:
                    log("Storage check failed: %s" % exc, xbmc.LOGWARNING)
                    next_scan = now + 6 * 3600
            if startup and addon.getSettingBool("startup_cleanup"):
                consent = addon.getSettingBool("startup_consent")
                if not consent and xbmc.getCondVisibility("Window.IsActive(home)") and not cleanup_is_busy(True):
                    if not startup_needs_consent(monitor):
                        startup = False
                        if not monitor.abortRequested():
                            xbmcgui.Dialog().notification(addon.getAddonInfo("name"), addon.getLocalizedString(32034),
                                                          addon.getAddonInfo("icon"), 4000, False)
                        continue
                    prompt = 32051 if addon.getSettingBool("startup_clear_artwork") else 32044
                    choice = xbmcgui.Dialog().select(addon.getLocalizedString(prompt), [
                        addon.getLocalizedString(32045), addon.getLocalizedString(32046),
                        addon.getLocalizedString(32047)])
                    if choice == 0:
                        addon.setSetting("startup_consent", "true")
                        consent = True
                    elif choice == 2:
                        addon.setSetting("startup_cleanup", "false")
                    startup = consent
                if consent:
                    startup = False
                    result = run_startup_cleanup(addon.getSettingBool("startup_clear_artwork"), monitor)
                    report(result, startup=True)
            else:
                startup = False
        if monitor.waitForAbort(10 if startup else max(10, min(300, next_scan - now))):
            return


if __name__ == "__main__":
    run()
