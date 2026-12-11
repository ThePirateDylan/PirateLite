from caches.settings_cache import get_setting, set_setting
from modules import kodi_utils

def record_changelog_version(version):
	set_setting('changelog.last_version', version)
	set_setting('changelog.pending_previous_version', '')

def show_startup_changelog():
	current_version = kodi_utils.addon_info('version')
	last_version = get_setting('fenlight.changelog.last_version', '')
	pending_previous = get_setting('fenlight.changelog.pending_previous_version', '')
	previous_version = last_version or pending_previous
	if not previous_version:
		set_setting('changelog.last_version', current_version)
		return True
	if previous_version == current_version:
		if pending_previous: set_setting('changelog.pending_previous_version', '')
		return True

	choice = kodi_utils.confirm_dialog(
		heading='The Pirate Updated',
		text='The Pirate changed from [B]%s[/B] to [B]%s[/B].[CR]Would you like to view the changelog?' % (previous_version, current_version),
		ok_label='Changelog', cancel_label='Close', default_control=10, back_is_cancel=True
	)
	if choice is None: return False
	if choice:
		path = kodi_utils.translate_path('special://home/addons/plugin.video.pirate/resources/text/changelog.txt')
		if not kodi_utils.show_text('The Pirate Changelog', file=path, font_size='large'): return False
	record_changelog_version(current_version)
	return True


def notify_after_startup(monitor):
	import xbmcvfs
	# Let install/reload dialogs finish before taking focus on Home.
	stable = 0
	while not monitor.waitForAbort(1):
		if not kodi_utils.get_visibility('Window.IsActive(home) + !System.HasActiveModalDialog + !Player.HasMedia'):
			stable = 0
			continue
		stable += 1
		if stable < 4: continue
		stable = 0
		try:
			folders, _ = xbmcvfs.listdir('addons://')
			if any(folder.rstrip('/').rsplit('/', 1)[-1] == 'downloading' for folder in folders): continue
			if show_startup_changelog(): return
		except Exception as exc:
			kodi_utils.logger('Changelog', type(exc).__name__)
			return
