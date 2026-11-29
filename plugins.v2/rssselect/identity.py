"""Never infer cross-season conversion from a matching title alone."""
def single_episode(seasons,episodes):
    if not isinstance(seasons,(list,tuple)) or not isinstance(episodes,(list,tuple)) or len(seasons)!=1 or len(episodes)!=1:return None
    season,episode=seasons[0],episodes[0]
    if type(season) is not int or type(episode) is not int or season<0 or episode<1:return None
    return season,episode

def valid_episode(episodes,season,episode):
    if not episodes:return False
    for row in episodes:
        sn=row.get('season_number') if isinstance(row,dict) else getattr(row,'season_number',None)
        en=row.get('episode_number') if isinstance(row,dict) else getattr(row,'episode_number',None)
        if sn==season and en==episode:return True
    return False
