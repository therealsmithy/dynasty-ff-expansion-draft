"""Sleeper API integration for fetching NFL player data."""

import requests
from typing import Dict, List, Optional
from collections import defaultdict

SLEEPER_PLAYERS_URL = "https://api.sleeper.app/v1/players/nfl"
SLEEPER_STATE_URL = "https://api.sleeper.app/v1/state/nfl"
SLEEPER_SCHEDULE_URL = "https://api.sleeper.app/schedule/nfl/regular/{season}"

FANTASY_POSITIONS = {"QB", "RB", "WR", "TE", "K", "DEF"}

# Cache for player data
_player_cache: Optional[List[Dict]] = None
_bye_week_cache: Optional[Dict[str, int]] = None


def fetch_nfl_state() -> Dict:
    """Fetch current NFL state from Sleeper API."""
    response = requests.get(SLEEPER_STATE_URL, timeout=10)
    response.raise_for_status()
    return response.json()


def fetch_bye_weeks(season: Optional[str] = None) -> Dict[str, int]:
    """Fetch bye weeks for all NFL teams from schedule data."""
    global _bye_week_cache

    if _bye_week_cache is not None:
        return _bye_week_cache

    if season is None:
        state = fetch_nfl_state()
        season = state.get("season", "2025")

    url = SLEEPER_SCHEDULE_URL.format(season=season)

    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        games = response.json()
    except Exception:
        return {}

    team_weeks = defaultdict(set)
    for game in games:
        week = game.get("week")
        if week:
            team_weeks[game["home"]].add(week)
            team_weeks[game["away"]].add(week)

    all_weeks = set(range(1, 19))
    bye_weeks = {}
    for team, weeks in team_weeks.items():
        bye = all_weeks - weeks
        if bye:
            bye_weeks[team] = min(bye)

    _bye_week_cache = bye_weeks
    return bye_weeks


def fetch_nfl_players() -> List[Dict]:
    """
    Fetch all fantasy-relevant NFL players from Sleeper API.

    Returns list of players with fields:
    - sleeper_id: Sleeper's player ID
    - name: Full name
    - position: Primary position
    - team: NFL team abbreviation
    - bye_week: Team's bye week
    - status: Active/Inactive
    - years_exp: Years of experience
    """
    global _player_cache

    if _player_cache is not None:
        return _player_cache

    print("Fetching NFL players from Sleeper API...")

    response = requests.get(SLEEPER_PLAYERS_URL, timeout=30)
    response.raise_for_status()
    data = response.json()

    bye_weeks = fetch_bye_weeks()

    players = []
    for player_id, player_data in data.items():
        position = player_data.get("position")

        if position not in FANTASY_POSITIONS:
            continue

        if not player_data.get("active"):
            continue

        team = player_data.get("team")
        if not team and position != "DEF":
            continue

        players.append({
            "sleeper_id": player_id,
            "name": player_data.get("full_name") or f"{player_data.get('first_name', '')} {player_data.get('last_name', '')}".strip(),
            "position": position,
            "team": team,
            "bye_week": bye_weeks.get(team),
            "status": player_data.get("status", ""),
            "years_exp": player_data.get("years_exp", 0),
            "search_name": player_data.get("search_full_name", ""),
        })

    players.sort(key=lambda p: (
        {"QB": 0, "RB": 1, "WR": 2, "TE": 3, "K": 4, "DEF": 5}.get(p["position"], 6),
        p["name"]
    ))

    _player_cache = players
    print(f"Loaded {len(players)} fantasy-relevant players")

    return players


def search_players(query: str, players: Optional[List[Dict]] = None) -> List[Dict]:
    """Search players by name."""
    if players is None:
        players = fetch_nfl_players()

    query = query.lower().replace(" ", "")
    return [p for p in players if query in p["search_name"] or query in p["name"].lower().replace(" ", "")]


def clear_cache():
    """Clear the player cache to force a refresh."""
    global _player_cache, _bye_week_cache
    _player_cache = None
    _bye_week_cache = None
