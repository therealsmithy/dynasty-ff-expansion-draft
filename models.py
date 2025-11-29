import json
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, asdict
from enum import Enum


class PlayerStatus(Enum):
    AVAILABLE = "available"
    KEPT = "kept"
    EXPANSION_PICK = "expansion_pick"
    DRAFTED = "drafted"


class TeamType(Enum):
    EXISTING = "existing"
    EXPANSION = "expansion"


class Phase(Enum):
    PLAYERS = "players"
    KEEPERS = "keepers"
    EXPANSION = "expansion"
    DRAFT = "draft"


@dataclass
class Player:
    name: str
    position: str
    nfl_team: str
    current_team: Optional[str] = None
    status: PlayerStatus = PlayerStatus.AVAILABLE
    draft_pick_number: Optional[int] = None
    id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data['status'] = self.status.value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Player':
        data = data.copy()
        data['status'] = PlayerStatus(data['status'])
        return cls(**data)


@dataclass
class Team:
    name: str
    type: TeamType
    keepers: List[str] = None
    expansion_picks: List[str] = None
    draft_picks: List[str] = None

    def __post_init__(self):
        if self.keepers is None:
            self.keepers = []
        if self.expansion_picks is None:
            self.expansion_picks = []
        if self.draft_picks is None:
            self.draft_picks = []

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data['type'] = self.type.value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Team':
        data = data.copy()
        data['type'] = TeamType(data['type'])
        return cls(**data)


@dataclass
class DraftState:
    current_phase: Phase = Phase.PLAYERS
    draft_order: List[str] = None
    current_pick: int = 0
    teams: List[Team] = None
    players: List[Player] = None
    expansion_pick_order: List[str] = None
    expansion_current_pick: int = 0

    def __post_init__(self):
        if self.draft_order is None:
            self.draft_order = []
        if self.teams is None:
            self.teams = []
        if self.players is None:
            self.players = []
        if self.expansion_pick_order is None:
            self.expansion_pick_order = []

    def to_dict(self) -> Dict[str, Any]:
        return {
            'current_phase': self.current_phase.value,
            'draft_order': self.draft_order,
            'current_pick': self.current_pick,
            'teams': [team.to_dict() for team in self.teams],
            'players': [player.to_dict() for player in self.players],
            'expansion_pick_order': self.expansion_pick_order,
            'expansion_current_pick': self.expansion_current_pick
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'DraftState':
        state = cls()
        state.current_phase = Phase(data['current_phase'])
        state.draft_order = data.get('draft_order', [])
        state.current_pick = data.get('current_pick', 0)
        state.teams = [Team.from_dict(t) for t in data.get('teams', [])]
        state.players = [Player.from_dict(p) for p in data.get('players', [])]
        state.expansion_pick_order = data.get('expansion_pick_order', [])
        state.expansion_current_pick = data.get('expansion_current_pick', 0)
        return state

    def get_player_by_id(self, player_id: str) -> Optional[Player]:
        for player in self.players:
            if player.id == player_id:
                return player
        return None

    def get_team_by_name(self, team_name: str) -> Optional[Team]:
        for team in self.teams:
            if team.name == team_name:
                return team
        return None

    def get_available_players(self) -> List[Player]:
        return [p for p in self.players if p.status == PlayerStatus.AVAILABLE]

    def get_keepers_for_team(self, team_name: str) -> List[Player]:
        team = self.get_team_by_name(team_name)
        if not team:
            return []
        return [self.get_player_by_id(pid) for pid in team.keepers if self.get_player_by_id(pid)]

    def calculate_snake_draft_order(self) -> List[str]:
        """Calculate snake draft order for all teams"""
        existing_teams = [t.name for t in self.teams if t.type == TeamType.EXISTING]
        expansion_teams = [t.name for t in self.teams if t.type == TeamType.EXPANSION]
        all_teams = existing_teams + expansion_teams
        
        # Simple snake draft: forward then reverse
        # For multiple rounds, this would alternate
        return all_teams

    def get_current_draft_team(self) -> Optional[str]:
        """Get the team that should pick next in the draft"""
        if not self.draft_order:
            return None
        
        # Check if all players are drafted
        available_count = len(self.get_available_players())
        if available_count == 0:
            return None
        
        round_num = self.current_pick // len(self.draft_order)
        pick_in_round = self.current_pick % len(self.draft_order)
        
        if round_num % 2 == 0:
            # Forward order (odd rounds: 1, 3, 5, ...)
            return self.draft_order[pick_in_round]
        else:
            # Reverse order (even rounds: 2, 4, 6, ...) - snake draft
            return self.draft_order[-(pick_in_round + 1)]


def save_state(state: DraftState, filepath: str = 'data/draft_state.json'):
    """Save draft state to JSON file"""
    with open(filepath, 'w') as f:
        json.dump(state.to_dict(), f, indent=2)


def load_state(filepath: str = 'data/draft_state.json') -> DraftState:
    """Load draft state from JSON file"""
    try:
        with open(filepath, 'r') as f:
            data = json.load(f)
        return DraftState.from_dict(data)
    except FileNotFoundError:
        return DraftState()

