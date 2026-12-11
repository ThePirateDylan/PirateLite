"""Bouncing logo screensaver for The Pirate."""
import os
import random
import threading
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from motion import advance_axis

# The XML uses a 1280 x 720 coordinate space, scaled by Kodi.
WIDTH, HEIGHT = 1280, 720
LOGO_WIDTH, LOGO_HEIGHT = 288, 162
FRAME_INTERVAL = 1.0 / 30.0


class ExitMonitor(xbmc.Monitor):
    def __init__(self, stop):
        super().__init__()
        self.stop = stop

    def onScreensaverDeactivated(self):
        self.stop.set()


class LogoWindow(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.logo = None
        self.logo_path = ''
        self.black_path = ''
        self.x = random.uniform(0, WIDTH - LOGO_WIDTH)
        self.y = random.uniform(0, HEIGHT - LOGO_HEIGHT)

    def onInit(self):
        try:
            self.getControl(10).setImage(self.black_path)
            self.logo = self.getControl(20)
            self.logo.setImage(self.logo_path)
            self.logo.setPosition(round(self.x), round(self.y))
        except Exception as exc:
            xbmc.log('[screensaver.pirate] Initialization failed: {}'.format(exc), xbmc.LOGERROR)
            self.stop.set()
        finally:
            self.ready.set()

    def onAction(self, action):
        if action.getId() != 0:
            self.stop.set()


def main():
    addon = xbmcaddon.Addon()
    addon_path = xbmcvfs.translatePath(addon.getAddonInfo('path'))
    skin_path = xbmcvfs.translatePath(xbmcaddon.Addon('skin.pirate').getAddonInfo('path'))
    logo_path = os.path.join(skin_path, 'media', 'branding', 'thepirate-logo.png')
    if not xbmcvfs.exists(logo_path):
        xbmc.log('[screensaver.pirate] Skin logo not found: {}'.format(logo_path), xbmc.LOGERROR)
        return

    window = LogoWindow('pirate-bounce.xml', addon_path, 'Default', '720p')
    window.logo_path = logo_path
    window.black_path = os.path.join(addon_path, 'resources', 'skins', 'Default', 'media', 'black.png')
    monitor = ExitMonitor(window.stop)
    vx = random.choice((-1, 1)) * 105.0
    vy = random.choice((-1, 1)) * 72.0
    try:
        window.show()
        # Wait for the GUI callback without blocking Kodi's event processing.
        deadline = time.monotonic() + 5.0
        while not window.ready.is_set():
            if window.stop.is_set() or monitor.waitForAbort(0.05) or time.monotonic() >= deadline:
                return
        previous = time.monotonic()
        while not window.stop.is_set() and not monitor.abortRequested():
            now = time.monotonic()
            elapsed = min(now - previous, 0.1)
            previous = now
            window.x, vx = advance_axis(window.x, vx, elapsed, WIDTH - LOGO_WIDTH)
            window.y, vy = advance_axis(window.y, vy, elapsed, HEIGHT - LOGO_HEIGHT)
            window.logo.setPosition(round(window.x), round(window.y))
            if monitor.waitForAbort(max(0.001, FRAME_INTERVAL - (time.monotonic() - now))):
                break
    finally:
        window.stop.set()
        window.close()
        del monitor
        del window


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        xbmc.log('[screensaver.pirate] {}'.format(exc), xbmc.LOGERROR)
