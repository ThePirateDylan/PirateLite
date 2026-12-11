"""Resolve saved Similar Titles shortcuts using the regular TMDb discovery source."""
from apis.tmdb_api import tmdb_movies_recommendations, tmdb_tv_recommendations


def ai_similar(media_info, page_no=1):
    media, _, tmdb_id = str(media_info).partition('|')
    if media not in ('movie', 'tvshow') or not tmdb_id.isdigit():
        return {'results': [], 'page': 1, 'total_pages': 1}
    recommend = tmdb_movies_recommendations if media == 'movie' else tmdb_tv_recommendations
    return recommend(tmdb_id, page_no)
