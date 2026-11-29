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
    if not isinstance(seasons, (list, tuple)) or len(seasons) != 1:
        return None
    season = seasons[0]
    if type(season) is not int or season < 1:
        return None
    eps = list(episodes or [])
    if not eps:
        return ('season', season, None, None) if allow_season_pack else None
    if any(type(e) is not int or e < 1 for e in eps):
        return None
    unique = sorted(set(eps))
    if len(unique) == 1:
        return ('episode', season, unique[0], unique[0])
    if not allow_range_pack:
        return None
    return ('range', season, unique[0], unique[-1])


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
        return (valid_episode(episodes, season, ep_start)
                and valid_episode(episodes, season, ep_end))
    if scope_type == 'season':
        for row in episodes:
            sn = row.get('season_number') if isinstance(row, dict) else getattr(row, 'season_number', None)
            if sn == season:
                return True
        return False
    return False
