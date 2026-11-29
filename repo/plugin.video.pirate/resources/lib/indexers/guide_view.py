"""Small, atomically published guide listings prepared by the existing worker."""
import hashlib
import json
from datetime import datetime


def cache_key(snapshot_key, now, context=None):
    from indexers.guide_catalog import source_context
    context = json.dumps(source_context() if context is None else context, sort_keys=True, default=str)
    revision = hashlib.sha256(context.encode('utf-8')).hexdigest()[:16]
    return 'guide_view_v2_%s_%s_%s' % (snapshot_key, revision, now.date().isoformat())


def read(cache, key, channels, now):
    view = cache.get(key)
    if not isinstance(view, dict) or view.get('channels') != [c['id'] for c in channels]:
        return None
    if view.get('state') != 'ready':
        return view
    rows, missing = {}, []
    for channel in channels:
        cid = channel['id']
        slots = view.get('rows', {}).get(cid, ())
        try:
            if slots and slots[0]['start'] <= now.isoformat() < slots[-3]['end']:
                rows[cid] = [dict(slot, start=datetime.fromisoformat(slot['start']),
                                  end=datetime.fromisoformat(slot['end'])) for slot in slots]
                continue
        except (IndexError, KeyError, TypeError, ValueError):
            pass
        missing.append(cid)
    return dict(view, rows=rows, missing=missing, prepared=len(rows))


def publish(cache, key, channels, programs, states, now):
    """Read published schedules only; never fetch metadata, scrape or start playback."""
    from indexers.guide_rotation import schedule
    axis = now.replace(minute=(now.minute // 30) * 30, second=0, microsecond=0)
    rows, missing = {}, []
    for channel in channels:
        cid = channel['id']
        slots = schedule(programs.get(cid, []), channel, axis, 9, cache, cache_only=True)
        if sum(slot['end'] > now for slot in slots) < 3:
            missing.append(cid)
            continue
        rows[cid] = [dict(slot, start=slot['start'].isoformat(), end=slot['end'].isoformat())
                     for slot in slots]
    exhausted = all(states.get(cid, {}).get('complete') for cid in missing)
    state = 'ready' if rows else 'failed' if exhausted else 'loading'
    view = dict(state=state, channels=[c['id'] for c in channels],
                prepared=len(rows), total=len(channels), missing=missing,
                unavailable=[cid for cid in missing if states.get(cid, {}).get('complete')])
    if state == 'ready':
        view.update(rows=rows, starts=max(slots[0]['start'] for slots in rows.values()),
                    valid_until=min(slots[-3]['end'] for slots in rows.values()))
    cache.set(key, view, expiration=6)
    return view


def display_revision(key, view, now):
    """Only reload a visible grid when its timeline, channel status or lineup changes."""
    axis = now.replace(minute=now.minute // 30 * 30, second=0, microsecond=0)
    cells = []
    for cid, slots in (view or {}).get('rows', {}).items():
        for slot in slots:
            program = slot['program']
            if slot['end'] <= axis or (slot['start'] - axis).total_seconds() >= 7200:
                continue
            cells.append((cid, slot['start'].isoformat(), slot['end'].isoformat(), slot['end'] > now,
                          program['title'], program.get('tmdb_id'), program.get('_guide_unavailable')))
    data = [key, axis.isoformat(), cells, (view or {}).get('unavailable', [])]
    return hashlib.sha256(json.dumps(data).encode()).hexdigest()
