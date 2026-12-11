from caches.settings_cache import get_setting, set_setting
from modules import kodi_utils

def record_changelog_version(version):
	set_setting('changelog.last_version', version)
	set_setting('changelog.pending_previous_version', '')

def show_startup_changelog():
	current_version = kodi_utils.addon_version()
	last_version = get_setting('fenlight.changelog.last_version', '')
	pending_previous = get_setting('fenlight.changelog.pending_previous_version', '')
	previous_version = last_version or pending_previous
	if not previous_version:
		set_setting('changelog.last_version', current_version)
		return False
	if previous_version == current_version:
		if pending_previous: set_setting('changelog.pending_previous_version', '')
		return False

	# Persist before opening UI so a restart cannot show this version twice.
	record_changelog_version(current_version)
	if not kodi_utils.confirm_dialog(
		heading='The Pirate Updated',
		text='The Pirate changed from [B]%s[/B] to [B]%s[/B].[CR]Would you like to view the changelog?' % (previous_version, current_version),
		ok_label='Changelog', cancel_label='Close', default_control=10
	):
		return True
	changelog_path = kodi_utils.translate_path('special://home/addons/plugin.video.pirate/resources/text/changelog.txt')
	kodi_utils.show_text('The Pirate Changelog', file=changelog_path, font_size='large')
	return True
