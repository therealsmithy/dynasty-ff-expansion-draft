from flask import Flask, render_template, request, jsonify, redirect, url_for
import os
import uuid
from models import (
    DraftState, Player, Team, PlayerStatus, TeamType, Phase,
    save_state, load_state
)

app = Flask(__name__)
app.secret_key = 'your-secret-key-here'

STATE_FILE = 'data/draft_state.json'


def get_state() -> DraftState:
    """Get current draft state, loading from file if needed"""
    return load_state(STATE_FILE)


def save_current_state(state: DraftState):
    """Save current draft state to file"""
    os.makedirs('data', exist_ok=True)
    save_state(state, STATE_FILE)


@app.route('/')
def index():
    """Main dashboard"""
    state = get_state()
    return render_template('index.html', state=state)


@app.route('/players', methods=['GET', 'POST'])
def players():
    """Player management page"""
    state = get_state()
    
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        position = request.form.get('position', '').strip()
        nfl_team = request.form.get('nfl_team', '').strip()
        current_team = request.form.get('current_team', '').strip() or None
        
        if name:
            player = Player(
                name=name,
                position=position,
                nfl_team=nfl_team,
                current_team=current_team,
                id=str(uuid.uuid4())
            )
            state.players.append(player)
            save_current_state(state)
            return redirect(url_for('players'))
    
    return render_template('players.html', state=state)


@app.route('/keepers', methods=['GET', 'POST'])
def keepers():
    """Keeper selection page"""
    state = get_state()
    
    # Initialize teams if not already done
    if not state.teams:
        # Create 8 existing teams
        for i in range(1, 9):
            state.teams.append(Team(name=f"Team {i}", type=TeamType.EXISTING))
        save_current_state(state)
    
    existing_teams = [t for t in state.teams if t.type == TeamType.EXISTING]
    
    if request.method == 'POST':
        team_name = request.form.get('team_name')
        player_id = request.form.get('player_id')
        action = request.form.get('action')
        
        team = state.get_team_by_name(team_name)
        if team and player_id:
            if action == 'add':
                if len(team.keepers) < 4 and player_id not in team.keepers:
                    player = state.get_player_by_id(player_id)
                    if player and player.current_team == team_name:
                        team.keepers.append(player_id)
                        player.status = PlayerStatus.KEPT
                        save_current_state(state)
            elif action == 'remove':
                if player_id in team.keepers:
                    team.keepers.remove(player_id)
                    player = state.get_player_by_id(player_id)
                    if player:
                        player.status = PlayerStatus.AVAILABLE
                    save_current_state(state)
        
        return redirect(url_for('keepers'))
    
    # Group players by team
    players_by_team = {}
    for team in existing_teams:
        players_by_team[team.name] = [
            p for p in state.players 
            if p.current_team == team.name
        ]
    
    return render_template('keepers.html', state=state, existing_teams=existing_teams, players_by_team=players_by_team)


@app.route('/expansion', methods=['GET', 'POST'])
def expansion():
    """Expansion picks page"""
    state = get_state()
    
    # Initialize expansion teams if not already done
    expansion_teams = [t for t in state.teams if t.type == TeamType.EXPANSION]
    if len(expansion_teams) < 2:
        # Create 2 expansion teams
        for i in range(1, 3):
            if not any(t.name == f"Expansion Team {i}" for t in state.teams):
                state.teams.append(Team(name=f"Expansion Team {i}", type=TeamType.EXPANSION))
        save_current_state(state)
        expansion_teams = [t for t in state.teams if t.type == TeamType.EXPANSION]
    
    # Initialize expansion pick order if not set
    if not state.expansion_pick_order:
        state.expansion_pick_order = [t.name for t in expansion_teams]
        save_current_state(state)
    
    if request.method == 'POST':
        team_name = request.form.get('team_name')
        player_id = request.form.get('player_id')
        action = request.form.get('action')
        
        team = state.get_team_by_name(team_name)
        if team and player_id:
            if action == 'add':
                if len(team.expansion_picks) < 4 and player_id not in team.expansion_picks:
                    player = state.get_player_by_id(player_id)
                    if player and player.status == PlayerStatus.AVAILABLE:
                        team.expansion_picks.append(player_id)
                        player.status = PlayerStatus.EXPANSION_PICK
                        player.current_team = team_name
                        save_current_state(state)
            elif action == 'remove':
                if player_id in team.expansion_picks:
                    team.expansion_picks.remove(player_id)
                    player = state.get_player_by_id(player_id)
                    if player:
                        player.status = PlayerStatus.AVAILABLE
                        player.current_team = None
                    save_current_state(state)
        
        return redirect(url_for('expansion'))
    
    available_players = state.get_available_players()
    
    return render_template('expansion.html', state=state, expansion_teams=expansion_teams, available_players=available_players)


@app.route('/draft', methods=['GET', 'POST'])
def draft():
    """Draft page"""
    state = get_state()
    
    # Initialize draft order if not set
    if not state.draft_order:
        existing_teams = [t.name for t in state.teams if t.type == TeamType.EXISTING]
        expansion_teams = [t.name for t in state.teams if t.type == TeamType.EXPANSION]
        all_teams = existing_teams + expansion_teams
        state.draft_order = all_teams
        save_current_state(state)
    
    if request.method == 'POST':
        player_id = request.form.get('player_id')
        if player_id:
            player = state.get_player_by_id(player_id)
            if player and player.status == PlayerStatus.AVAILABLE:
                current_team = state.get_current_draft_team()
                if current_team:
                    team = state.get_team_by_name(current_team)
                    if team:
                        team.draft_picks.append(player_id)
                        player.status = PlayerStatus.DRAFTED
                        player.current_team = current_team
                        player.draft_pick_number = state.current_pick + 1
                        state.current_pick += 1
                        save_current_state(state)
        
        return redirect(url_for('draft'))
    
    available_players = state.get_available_players()
    current_team = state.get_current_draft_team()
    
    # Calculate current round and pick number
    total_teams = len(state.draft_order)
    current_round = (state.current_pick // total_teams) + 1
    pick_in_round = (state.current_pick % total_teams) + 1
    
    return render_template('draft.html', 
                         state=state, 
                         available_players=available_players,
                         current_team=current_team,
                         current_round=current_round,
                         pick_in_round=pick_in_round)


@app.route('/api/pick', methods=['POST'])
def api_pick():
    """API endpoint for making picks"""
    data = request.json
    state = get_state()
    
    player_id = data.get('player_id')
    phase = data.get('phase')
    
    if phase == 'keeper':
        team_name = data.get('team_name')
        team = state.get_team_by_name(team_name)
        if team and len(team.keepers) < 4:
            player = state.get_player_by_id(player_id)
            if player and player.current_team == team_name and player_id not in team.keepers:
                team.keepers.append(player_id)
                player.status = PlayerStatus.KEPT
                save_current_state(state)
                return jsonify({'success': True})
    
    elif phase == 'expansion':
        team_name = data.get('team_name')
        team = state.get_team_by_name(team_name)
        if team and len(team.expansion_picks) < 4:
            player = state.get_player_by_id(player_id)
            if player and player.status == PlayerStatus.AVAILABLE and player_id not in team.expansion_picks:
                team.expansion_picks.append(player_id)
                player.status = PlayerStatus.EXPANSION_PICK
                player.current_team = team_name
                save_current_state(state)
                return jsonify({'success': True})
    
    elif phase == 'draft':
        player = state.get_player_by_id(player_id)
        if player and player.status == PlayerStatus.AVAILABLE:
            current_team = state.get_current_draft_team()
            if current_team:
                team = state.get_team_by_name(current_team)
                if team:
                    team.draft_picks.append(player_id)
                    player.status = PlayerStatus.DRAFTED
                    player.current_team = current_team
                    player.draft_pick_number = state.current_pick + 1
                    state.current_pick += 1
                    save_current_state(state)
                    return jsonify({'success': True})
    
    return jsonify({'success': False, 'error': 'Invalid pick'})


@app.route('/api/state', methods=['GET'])
def api_state():
    """API endpoint to get current state"""
    state = get_state()
    return jsonify(state.to_dict())


@app.route('/api/reset', methods=['POST'])
def api_reset():
    """Reset draft state (optional)"""
    state = DraftState()
    save_current_state(state)
    return jsonify({'success': True})


if __name__ == '__main__':
    os.makedirs('data', exist_ok=True)
    app.run(debug=True, host='0.0.0.0', port=5000)


