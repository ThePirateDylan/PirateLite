"""TV favorites supply the New Episodes feed. A mute applies only to this row."""
import json
from contextlib import closing

from caches.base_cache import connect_database
from caches.favorites_cache import favorites_cache
from modules import kodi_utils, settings

MUTED = 'new_episode_muted'

def favorite_shows():
	shows = {int(row['tmdb_id']): row['title'] for row in favorites_cache.get_favorites('tvshow') if str(row['tmdb_id']).isdigit()}
	if settings.trakt_user_active():
		from apis.trakt_api import favorite_tv_shows
		for row in favorite_tv_shows():
			show_id = row['media_ids'].get('tmdb')
			if str(show_id).isdigit(): shows[int(show_id)] = row['title']
	return shows

def muted_shows():
	return {int(row['tmdb_id']) for row in favorites_cache.get_favorites(MUTED)}

def set_muted(changes):
	with closing(connect_database('favorites_db')) as db:
		with db:
			db.execute('BEGIN IMMEDIATE')
			for show_id, muted in changes:
				if muted:
					db.execute('INSERT OR IGNORE INTO favourites VALUES (?, ?, ?)', (MUTED, str(show_id), ''))
				else:
					db.execute('DELETE FROM favourites WHERE db_type = ? AND tmdb_id = ?', (MUTED, str(show_id)))

def episode_candidates(shows, muted, history):
	followed = shows.keys() - muted
	rows = [row for row in history if row['media_ids']['tmdb'] in followed]
	started = {row['media_ids']['tmdb'] for row in rows}
	unstarted = followed - started
	rows.extend({'media_ids': {'tmdb': show_id}, 'season': 1, 'episode': 0,
				'unwatched': True, 'title': shows[show_id]} for show_id in shows if show_id in unstarted)
	return rows

def refresh():
	if kodi_utils.path_check('mode=build_next_episode'): kodi_utils.container_refresh()
	kodi_utils.kodi_refresh()

def choose():
	try: shows = favorite_shows()
	except Exception: return kodi_utils.notification('Could not load favorite TV shows')
	if not shows: return kodi_utils.notification('Add a TV show to Favorites to follow its episodes')
	ids = sorted(shows, key=lambda i: (shows[i].casefold(), i))
	muted = muted_shows()
	selected = kodi_utils.select_dialog(ids, items=json.dumps([{'line1': shows[i]} for i in ids]),
		heading='Choose Shows for New Episodes', multi_choice='true',
		preselect=[index for index, show_id in enumerate(ids) if show_id not in muted])
	if selected is None: return
	selected = set(selected)
	previous = set(ids) - muted
	set_muted((i, i not in selected) for i in previous.symmetric_difference(selected))
	refresh()

def toggle_favorite(params):
	from apis import trakt_api
	from caches.trakt_cache import trakt_cache
	show_id = params.get('tmdb_id', '')
	if not show_id.isdigit(): return
	show_id = int(show_id)
	title = params.get('title') or ''
	local = {int(i['tmdb_id']): i['title'] for i in favorites_cache.get_favorites('tvshow')}
	with_trakt = settings.trakt_user_active()
	remote = {}
	if with_trakt:
		# Read actual membership before offering an add/remove operation.
		try: remote = {int(i['media_ids']['tmdb']): i['title'] for i in trakt_api.favorite_tv_shows(refresh=True) if str(i['media_ids'].get('tmdb')).isdigit()}
		except Exception: return kodi_utils.notification('Could not load Trakt favorites')
	title = remote.get(show_id) or local.get(show_id) or title
	if not title:
		from modules.metadata import tvshow_meta
		from modules.utils import get_datetime
		meta = tvshow_meta('tmdb_id', show_id, settings.tmdb_api_key(), settings.mpaa_region(), get_datetime())
		title = (meta or {}).get('title') or 'TV show'
	remove = show_id in local or show_id in remote
	if not kodi_utils.confirm_dialog(heading=title, text='Remove from Favorites?' if remove else 'Add to Favorites?'): return
	if with_trakt and (not remove or show_id in remote):
		path = 'sync/favorites/remove' if remove else 'sync/favorites'
		result = trakt_api.call_trakt(path, data={'shows': [{'ids': {'tmdb': show_id}}]})
		counts = ('deleted',) if remove else ('added', 'existing')
		if not isinstance(result, dict) or not any(result.get(key, {}).get('shows', 0) for key in counts):
			return kodi_utils.notification('Trakt could not update this favorite')
		trakt_cache.delete('trakt_favorites_shows_with_titles')
	if remove and show_id in local:
		if not favorites_cache.delete_favourite('tvshow', show_id, title): return kodi_utils.notification('Could not remove favorite')
	elif not with_trakt and not remove:
		if not favorites_cache.set_favourite('tvshow', show_id, title): return kodi_utils.notification('Could not add favorite')
	set_muted([(show_id, False)])
	refresh()
	kodi_utils.notification('Removed from Favorites' if remove else 'Added to Favorites')
