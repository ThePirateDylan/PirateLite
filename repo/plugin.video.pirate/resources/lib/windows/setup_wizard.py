"""First-run and on-demand setup for The Pirate."""
import json
from pathlib import Path
from xml.etree import ElementTree

import xbmc
import xbmcgui

from caches.settings_cache import get_setting
from modules import kodi_utils
from windows.base_window import BaseDialog, open_window
from windows.settings_manager import SettingsActions


WELCOME, TRAKT, ACCOUNTS, SOURCES, COMPLETE = range(5)
PAGES = (
    ('welcome', 'Welcome to The Pirate'),
    ('trakt', 'Trakt'),
    ('accounts', 'Source accounts'),
    ('sources', 'Scraper Configuration'),
    ('complete', 'Setup complete'),
)
# Position the same native action list under the introduction or alongside it.
LIST_ORIGINS = ((475, 515), (475, 535), (862, 237), (128, 465), (475, 457))


def rpc(method, **params):
    response = json.loads(xbmc.executeJSONRPC(json.dumps(
        dict(jsonrpc='2.0', id=1, method=method, params=params))))
    return response.get('result')


def setting(key):
    return (rpc('Settings.GetSettingValue', setting=key) or {}).get('value')


def set_value(key, value):
    if setting(key) != value:
        rpc('Settings.SetSettingValue', setting=key, value=value)
    return setting(key) == value


def show_wizard(startup=False):
    home = xbmcgui.Window(10000)
    if home.getProperty('Pirate.Setup.Open'):
        return
    if startup and (xbmc.getSkinDir() != 'skin.pirate'
                    or xbmc.getCondVisibility('Skin.HasSetting(BingieFirstStartupDone) | Skin.HasSetting(BingieSecondStartupDone)')):
        return
    home.setProperty('Pirate.Setup.Open', '1')
    try:
        if startup:
            monitor = xbmc.Monitor()
            for _ in range(60):
                if monitor.waitForAbort(0.5) or xbmc.getSkinDir() != 'skin.pirate':
                    return
                if xbmc.getCondVisibility('Skin.HasSetting(BingieFirstStartupDone) | Skin.HasSetting(BingieSecondStartupDone)'):
                    return
                if xbmcgui.getCurrentWindowId() in (10000, 11101) and not xbmc.getCondVisibility('System.HasActiveModalDialog'):
                    break
            else:
                return
        dismissed = open_window(('windows.setup_wizard', 'SetupWizard'), 'setup_wizard.xml', first=startup)
        if startup and dismissed and xbmc.getSkinDir() == 'skin.pirate':
            for key in ('BingieFirstStartupDone', 'BingieSecondStartupDone'):
                xbmc.executebuiltin('Skin.SetBool(%s)' % key, True)
            if xbmcgui.getCurrentWindowId() == 11101:
                xbmc.executebuiltin('ReplaceWindow(%s)' % (xbmc.getInfoLabel('System.StartupWindow') or 'home'))
    finally:
        home.clearProperty('Pirate.Setup.Open')


PROGRESS_WIDTH = 196


class SetupWizard(SettingsActions, BaseDialog):
    ROWS = 3100

    def __init__(self, *args, first=False, **kwargs):
        super().__init__(*args, needs_player=False)
        self.addon_root = Path(kodi_utils.translate_path(args[1]))
        catalog = ElementTree.parse(self.addon_root / 'resources/settings_catalog.xml')
        self.accounts = catalog.findall("./category[@name='Accounts']/row")
        self.scrapers = catalog.find(".//row[@setting_id='provider.external']")
        self.choose = catalog.find(".//row[@mode='external_scraper_choice']")
        self.dismissed = False
        self.first = first
        self.step = WELCOME
        self.return_step = None
        self.offer_mouse = first and setting('input.enablemouse') is True
        self.positions = {}

    def run(self):
        self.doModal()
        return self.dismissed

    def onInit(self):
        self.render()

    def scraper_state(self):
        module, name = self.module, get_setting('fenlight.external_scraper.name')
        if not module:
            return 'No module selected'
        if name in ('', 'empty_setting'):
            name = module
        if not kodi_utils.addon_enabled(module):
            return name + ' unavailable'
        return name if get_setting('fenlight.provider.external') == 'true' else name + ' (off)'

    def overview(self):
        providers = self.accounts[1:]
        linked = [r.get('label') for r in providers if self.connected(r)]
        accounts = ', '.join(linked) if len(linked) <= 2 else '%d connected' % len(linked)
        return [
            ('Trakt', self.display_value(self.accounts[0]), 1),
            ('Source accounts', accounts or 'None connected', 2),
            (PAGES[SOURCES][1], self.scraper_state(), SOURCES),
        ]

    def rows_for_step(self):
        self.module = get_setting('fenlight.external_scraper.module')
        if self.module == 'empty_setting':
            self.module = ''
        if self.step == WELCOME:
            if self.offer_mouse:
                return ('Mouse navigation can cause bugs in The Pirate. We recommend using a remote, controller or keyboard.[CR][CR]You can turn the mouse back on in Kodi Settings > System > Input (Advanced).',
                        [('Disable mouse (Recommended)', '', 'disable'), ('No, I accept the risk of bugs', '', 'keep')])
            if self.first:
                return 'Connect your accounts and choose where to find playback sources. You can skip any service and return to setup from Settings > System.', []
            return 'Choose a section to edit, or start setup to walk through all three.', self.overview()
        if self.step in (TRAKT, ACCOUNTS):
            rows = self.accounts[:1] if self.step == TRAKT else self.accounts[1:]
            choices = []
            for row in rows:
                name = row.get('label')
                connect = row.find("action[@when='disconnected']")
                action = row
                if not self.connected(row) and connect is not None:
                    action = connect
                if self.step == TRAKT:
                    name = ('Connect ' if action is connect else 'Manage ') + name
                choices.append((name, self.display_value(row), action))
            if self.step == TRAKT:
                return 'Use the same Trakt account on your devices to sync watch history and resume points.', choices
            return 'Choose the services you use for streaming. You can link more than one, or skip this for now.', choices
        if self.step == SOURCES:
            rows = [('Choose scraper', '', self.choose),
                    ('Search external sources', self.display_value(self.scrapers), self.scrapers)]
            if self.module and kodi_utils.addon_enabled(self.module):
                rows.append(('Scraper settings', '', 'configure'))
            if not kodi_utils.addon_installed('script.module.cocoscrapers'):
                rows.append(('Install CocoScrapers', '', 'install'))
            elif not kodi_utils.addon_enabled('script.module.cocoscrapers'):
                rows.append(('Enable CocoScrapers', 'Disabled', 'enable'))
            return 'A scraper looks for links when you select a movie or episode.', rows
        return 'Your choices are saved. Select a section to review it or finish setup.', self.overview()

    def render(self, position=None, focus=None):
        page, title = PAGES[self.step]
        detail, self.rows = self.rows_for_step()
        mouse = self.step == WELCOME and self.offer_mouse
        self.setProperty('page', page)
        self.setProperty('title', title)
        self.setProperty('detail', detail)
        self.setProperty('hasrows', 'yes' if self.rows else '')
        self.setProperty('mousechoice', 'yes' if mouse else '')
        self.setProperty('editing', 'yes' if self.return_step is not None else '')
        if self.step == SOURCES:
            self.setProperty('scraper', self.scraper_state())
        primary = 'Continue'
        if self.return_step is not None:
            primary = 'Done'
        elif self.step == WELCOME:
            primary = 'Start setup'
        elif self.step == COMPLETE:
            primary = 'Finish'
        elif self.step in (TRAKT, ACCOUNTS) and all(state == 'Not connected' for _, state, _ in self.rows):
            primary = 'Skip for now'
        self.setProperty('primary', primary)
        self.setProperty('secondary', ('Finish later' if self.first else 'Close') if self.step == WELCOME else 'Back')

        self.setProperty('progress_label', 'Step %d of %d' % (self.step + 1, len(PAGES)))
        self.getControl(3120).setWidth(PROGRESS_WIDTH * (self.step + 1) // len(PAGES))
        control = self.getControl(self.ROWS)
        origin = (475, 602) if mouse else LIST_ORIGINS[self.step]
        control.setPosition(*origin)
        control.setHeight(96 * max(1, len(self.rows)))
        control.reset()
        if self.rows:
            control.addItems([xbmcgui.ListItem(label=name, label2=state) for name, state, _ in self.rows])
            selected = self.positions.get(self.step, 0) if position is None else position
            control.selectItem(max(0, min(selected, len(self.rows) - 1)))
        if focus is None:
            focus = self.ROWS if mouse or self.rows and self.step not in (WELCOME, COMPLETE) else 3110
        self.setFocusId(focus)

    def remember_row(self):
        if self.rows:
            self.positions[self.step] = self.getControl(self.ROWS).getSelectedPosition()

    def back(self):
        self.remember_row()
        if self.return_step is not None:
            self.step, self.return_step = self.return_step, None
            self.render(focus=self.ROWS)
        elif self.step > WELCOME:
            self.step -= 1
            self.render(focus=3110)
        else:
            self.dismissed = True
            self.close()

    def onAction(self, action):
        if action.getId() in self.closing_actions:
            self.back()

    def onClick(self, control_id):
        if control_id == 3111:
            self.back()
        elif control_id == 3110:
            if self.step == WELCOME and self.offer_mouse:
                return
            if self.return_step is not None:
                self.back()
            elif self.step == COMPLETE:
                self.dismissed = True
                self.close()
            else:
                self.remember_row()
                self.step += 1
                self.render()
        elif control_id == self.ROWS:
            index = self.getControl(self.ROWS).getSelectedPosition()
            if not 0 <= index < len(self.rows):
                return
            self.positions[self.step] = index
            action = self.rows[index][2]
            try:
                if self.step == WELCOME and self.offer_mouse:
                    if action == 'disable' and not set_value('input.enablemouse', False):
                        xbmcgui.Dialog().ok('Mouse support', 'Kodi could not disable mouse support on this device.')
                        self.render(index)
                        return
                    self.offer_mouse = False
                    self.step = TRAKT
                    self.render()
                    return
                if isinstance(action, int):
                    self.return_step, self.step = self.step, action
                    self.render()
                    return
                if action == 'configure':
                    kodi_utils.addon(self.module).openSettings()
                elif action == 'enable':
                    rpc('Addons.SetAddonEnabled', addonid='script.module.cocoscrapers', enabled=True)
                    if not kodi_utils.addon_enabled('script.module.cocoscrapers'):
                        xbmcgui.Dialog().ok('Scraper setup', 'Kodi could not enable CocoScrapers.')
                elif action == 'install':
                    xbmc.executebuiltin('InstallAddon(script.module.cocoscrapers)', True)
                else:
                    self.activate(action)
            except Exception as error:
                xbmc.log('Pirate setup action failed: ' + type(error).__name__, xbmc.LOGWARNING)
                xbmcgui.Dialog().ok(self.getProperty('title') or 'Setup', 'Could not complete this action. You can retry or continue.')
            self.render(index)
