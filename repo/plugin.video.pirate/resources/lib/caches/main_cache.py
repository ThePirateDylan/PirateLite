# -*- coding: utf-8 -*-
from caches.base_cache import BaseCache, get_timestamp
# from modules.kodi_utils import logger

class MainCache(BaseCache):
	def __init__(self):
		BaseCache.__init__(self, 'maincache_db', 'maincache')

	def get_many(self, keys):
		"""Read live entries for a batch using one connection."""
		from ast import literal_eval
		keys = list(set(keys))
		records = {}
		if not keys: return records
		db = self.manual_connect('maincache_db')
		try:
			for start in range(0, len(keys), 400):
				batch = keys[start:start + 400]
				params = ','.join('?' for key in batch)
				query = 'SELECT id, data FROM maincache WHERE expires > ? AND id IN (%s)' % params
				for key, data in db.execute(query, [get_timestamp()] + batch):
					try: records[key] = literal_eval(data)
					except (SyntaxError, ValueError): continue
		finally:
			db.close()
		return records

	def delete_all(self):
		try:
			dbcon = self.manual_connect('maincache_db')
			dbcon.execute('DELETE FROM maincache')
			dbcon.execute('VACUUM')
			return True
		except: return False

	def delete_all_folderscrapers(self):
		dbcon = self.manual_connect('maincache_db')
		try:
			dbcon.execute('DELETE FROM maincache WHERE id LIKE %s' % "'FOLDERSCRAPER_%'")
			dbcon.execute('VACUUM')
			return True
		except: return False

	def clean_database(self):
		try:
			dbcon = self.manual_connect('maincache_db')
			dbcon.execute('DELETE from maincache WHERE CAST(expires AS INT) <= ?', (get_timestamp(),))
			dbcon.execute('VACUUM')
			return True
		except: return False

main_cache = MainCache()

def cache_object(function, string, args, json=True, expiration=24):
	cache = main_cache.get(string)
	if cache is not None: return cache
	if isinstance(args, list): args = tuple(args)
	else: args = (args,)
	if json: result = function(*args).json()
	else: result = function(*args)
	main_cache.set(string, result, expiration=expiration)
	return result
