# -*- coding: utf-8 -*-
from pathlib import Path
from xml.etree import ElementTree

import xbmc
import xbmcgui

from caches.settings_cache import get_setting
from windows.base_window import BaseDialog


class SettingsActions:
    def connected(self, row):
        return all(get_setting('fenlight.' + key) not in ('', 'empty_setting')
                   for key in row.get('account').split(','))

    @staticmethod
    def visible(row):
        condition = row.get('visible')
        return not condition or xbmc.getCondVisibility(condition)

    def display_value(self, row):
        if 'account' in row.attrib:
            return 'Connected' if self.connected(row) else 'Not connected'
        if 'info' in row.attrib:
            return xbmc.getInfoLabel(row.get('info')) or 'Unavailable'
        if 'value' in row.attrib:
            value = get_setting('fenlight.' + row.get('value'))
            if row.get('toggle'):
                return 'On' if value == 'true' else 'Off'
            return 'Choose' if value in ('', 'empty_setting', 'None') else value
        if row.get('requires') and not xbmc.getCondVisibility('System.HasAddon(%s)' % row.get('requires')):
            return 'Not installed'
        return row.get('text', 'Open')

    def activate(self, row):
        if row.get('account'):
            connected = self.connected(row)
            state = 'connected' if connected else 'disconnected'
            actions = [a for a in row if a.get('when', state) == state and self.visible(a)]
            labels = [(('Disable account' if self.display_value(a) == 'On' else 'Enable account')
                       if a.get('toggle') else a.get('label')) for a in actions]
            choice = xbmcgui.Dialog().select(row.get('label'), labels)
            if choice < 0:
                return
            row = actions[choice]
        if row.get('mode'):
            from modules.router import dispatch
            params = {'mode': row.get('mode')}
            if row.get('setting_id'):
                params['setting_id'] = row.get('setting_id')
            dispatch(params)
        elif row.get('document'):
            from modules.kodi_utils import show_text
            show_text(row.get('label'), file=str(self.addon_root / row.get('document')), font_size='large')
        elif row.get('builtin'):
            if row.get('requires') and not xbmc.getCondVisibility('System.HasAddon(%s)' % row.get('requires')):
                xbmcgui.Dialog().ok(row.get('label'), 'Install Pirate Maintenance from the repository to use these tools.')
                return
            xbmc.executebuiltin(row.get('builtin'))


class SettingsManager(SettingsActions, BaseDialog):
    FIRST_CATEGORY = 201
    ROWS = 2100

    def __init__(self, *args, **kwargs):
        super().__init__(*args, needs_player=False)
        self.addon_root = Path(args[1])
        self.categories = list(ElementTree.parse(self.addon_root / 'resources/settings_catalog.xml').getroot())
        self.category = 0
        self.rows = []

    def run(self):
        self.doModal()
        self.clearProperties()

    def onInit(self):
        self.render()
        self.setFocusId(self.FIRST_CATEGORY)

    def render(self, position=0, selected=None):
        control = self.getControl(self.ROWS)
        section = self.categories[self.category]
        self.setProperty('section', section.get('name'))
        self.rows = [row for row in section if self.visible(row)]
        items = []
        for row in self.rows:
            item = xbmcgui.ListItem(label=row.get('label'), label2=self.display_value(row))
            item.setProperty('description', row.get('description', ''))
            item.setProperty('toggle', row.get('toggle', 'false'))
            items.append(item)
        control.reset()
        control.addItems(items)
        if items:
            if selected in self.rows:
                position = self.rows.index(selected)
            control.selectItem(min(max(0, position), len(items) - 1))

    def onAction(self, action):
        if action.getId() in self.closing_actions:
            if self.getFocusId() == self.ROWS:
                self.setFocusId(self.FIRST_CATEGORY + self.category)
            else:
                self.close()

    def onClick(self, control_id):
        if self.FIRST_CATEGORY <= control_id < self.FIRST_CATEGORY + len(self.categories):
            category = control_id - self.FIRST_CATEGORY
            if category != self.category:
                self.category = category
                self.render()
            if self.rows:
                self.setFocusId(self.ROWS)
        elif control_id == self.ROWS:
            position = self.getControl(self.ROWS).getSelectedPosition()
            if 0 <= position < len(self.rows):
                row = self.rows[position]
                if row.get('leave'):
                    self.close()
                    xbmc.executebuiltin(row.get('builtin'))
                    return
                self.activate(row)
                self.render(position, selected=row)


class SettingsManagerFolders(BaseDialog):
	def __init__(self, *args, **kwargs):
		BaseDialog.__init__(self, *args)

	def run(self):
		self.doModal()
		self.clearProperties()
