"""Never infer cross-season conversion from a matching title alone."""


def single_episode(seasons, episodes):
    if (not isinstance(seasons, (list, tuple)) or not isinstance(episodes, (list, tuple))
            or len(seasons) != 1 or len(episodes) != 1):
        return None
    season, episode = seasons[0], episodes[0]
    if type(season) is not int or type(episode) is not int or season < 0 or episode < 1:
        return None
    return season, episode


def parse_scope(seasons, episodes, *, allow_season_pack=True, allow_range_pack=False):
    """Parse canonical scope: single episode, contiguous episode range, or full season.

    Returns (scope_type, season, ep_start, ep_end) or None when ambiguous/multi-season.
    """
    scope, _ = explain_scope(
        seasons,
        episodes,
        allow_season_pack=allow_season_pack,
        allow_range_pack=allow_range_pack,
    )
    return scope


def explain_scope(seasons, episodes, *, allow_season_pack=True, allow_range_pack=False):
    """Parse canonical scope and return (scope, reason) with a clear user-facing skip reason."""
    if not isinstance(seasons, (list, tuple)) or not seasons:
        return None, '无法确认季号或季集范围，已跳过'
    if len(seasons) > 1:
        return None, '多季合集暂不支持，已跳过'
    season = seasons[0]
    if type(season) is not int or season < 1:
        return None, '无法确认季号或季集范围，已跳过'
    eps = list(episodes or [])
    if not eps:
        if allow_season_pack:
            return ('season', season, None, None), ''
        return None, f'已识别为 S{season:02d} 整季，但未开启「接收整季包」，已跳过'
    if any(type(e) is not int or e < 1 for e in eps):
        return None, '无法确认季号或季集范围，已跳过'
    unique = sorted(set(eps))
    if len(unique) == 1:
        return ('episode', season, unique[0], unique[0]), ''
    if unique != list(range(unique[0], unique[-1] + 1)):
        return None, '集数不连续，无法确认覆盖范围，已跳过'
    if not allow_range_pack:
        return (
            None,
            f'已识别为 S{season:02d}E{unique[0]:02d}-E{unique[-1]:02d} 多集包，但未开启「接收多集包」，已跳过',
        )
    return ('range', season, unique[0], unique[-1]), ''


def valid_episode(episodes, season, episode):
    if not episodes:
        return False
    for row in episodes:
        sn = row.get('season_number') if isinstance(row, dict) else getattr(row, 'season_number', None)
        en = row.get('episode_number') if isinstance(row, dict) else getattr(row, 'episode_number', None)
        if sn == season and en == episode:
            return True
    return False


def valid_scope(episodes, scope):
    if not episodes or not scope:
        return False
    scope_type, season, ep_start, ep_end = scope
    if scope_type == 'episode':
        return valid_episode(episodes, season, ep_start)
    if scope_type == 'range':
        return all(valid_episode(episodes, season, ep) for ep in range(ep_start, ep_end + 1))
    if scope_type == 'season':
        for row in episodes:
            sn = row.get('season_number') if isinstance(row, dict) else getattr(row, 'season_number', None)
            if sn == season:
                return True
        return False
    return False


def _parse_year(val):
    if val is None:
        return None
    text = str(val).strip()
    if len(text) >= 4 and text[:4].isdigit():
        y = int(text[:4])
        if 1900 <= y <= 2100:
            return y
    return None


def year_conflict(meta_year, media_year, episodes, scope):
    """Detect obvious TMDB misidentification where release year clashes with both show & episode air years.

    Returns False for long-running shows whose release year matches either show premiere OR target episode air year.
    """
    my = _parse_year(meta_year)
    sy = _parse_year(media_year)
    if my is None or sy is None:
        return False
    if abs(my - sy) < 2:
        return False
    if not episodes or not scope:
        return True
    scope_type, season, ep_start, ep_end = scope
    air_years = []
    for row in episodes:
        sn = row.get('season_number') if isinstance(row, dict) else getattr(row, 'season_number', None)
        en = row.get('episode_number') if isinstance(row, dict) else getattr(row, 'episode_number', None)
        ad = row.get('air_date') if isinstance(row, dict) else getattr(row, 'air_date', None)
        if sn != season:
            continue
        if scope_type == 'episode' and en != ep_start:
            continue
        if scope_type == 'range' and (en is None or not (ep_start <= en <= ep_end)):
            continue
        ay = _parse_year(ad)
        if ay is not None:
            air_years.append(ay)
    if not air_years:
        # No episode air_date metadata available to confirm a 2+ year mismatch -> treat as conflict.
        return True
    return all(abs(my - ay) >= 2 for ay in air_years)
