from flask import Flask, render_template, request, jsonify, redirect, url_for
import os
import uuid
from models import (
    DraftState, DraftConfig, Player, Team, PlayerStatus, TeamType, Phase,
    save_state, load_state
)
from sleeper import fetch_nfl_players, clear_cache as clear_sleeper_cache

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


@app.route('/', methods=['GET', 'POST'])
def index():
    """Setup page - configure draft settings"""
    state = get_state()

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'setup':
            # Save configuration
            state.config.num_existing_teams = int(request.form.get('num_existing_teams', 8))
            state.config.num_expansion_teams = int(request.form.get('num_expansion_teams', 2))
            state.config.keepers_per_team = int(request.form.get('keepers_per_team', 4))
            state.config.expansion_picks_per_team = int(request.form.get('expansion_picks_per_team', 4))

            # Create teams based on config
            state.teams = []
            for i in range(1, state.config.num_existing_teams + 1):
                name = request.form.get(f'existing_team_{i}', f'Team {i}')
                state.teams.append(Team(name=name, type=TeamType.EXISTING))

            for i in range(1, state.config.num_expansion_teams + 1):
                name = request.form.get(f'expansion_team_{i}', f'Expansion {i}')
                state.teams.append(Team(name=name, type=TeamType.EXPANSION))

            state.current_phase = Phase.KEEPERS
            save_current_state(state)
            return redirect(url_for('teams'))

        elif action == 'reset':
            state = DraftState()
            save_current_state(state)
            return redirect(url_for('index'))

    return render_template('index.html', state=state)


@app.route('/teams', methods=['GET', 'POST'])
def teams():
    """Teams page - add keepers to each existing team"""
    state = get_state()

    # Redirect to setup if not configured
    if state.current_phase == Phase.SETUP:
        return redirect(url_for('index'))

    nfl_players = fetch_nfl_players()

    if request.method == 'POST':
        action = request.form.get('action')
        team_name = request.form.get('team_name')
        team = state.get_team_by_name(team_name)

        if action == 'add_keeper' and team:
            sleeper_id = request.form.get('sleeper_id')
            if sleeper_id and len(team.keepers) < state.config.keepers_per_team:
                # Check if player already added
                existing_player = next((p for p in state.players if p.sleeper_id == sleeper_id), None)
                if existing_player:
                    # Player exists, update their team
                    if existing_player.status == PlayerStatus.AVAILABLE:
                        existing_player.current_team = team_name
                        existing_player.status = PlayerStatus.KEPT
                        team.keepers.append(existing_player.id)
                else:
                    # Add new player from Sleeper data
                    sleeper_player = next((p for p in nfl_players if p['sleeper_id'] == sleeper_id), None)
                    if sleeper_player:
                        player = Player(
                            name=sleeper_player['name'],
                            position=sleeper_player['position'],
                            nfl_team=sleeper_player['team'] or '',
                            current_team=team_name,
                            status=PlayerStatus.KEPT,
                            bye_week=sleeper_player['bye_week'],
                            sleeper_id=sleeper_id,
                            id=str(uuid.uuid4())
                        )
                        state.players.append(player)
                        team.keepers.append(player.id)
                save_current_state(state)

        elif action == 'remove_keeper' and team:
            player_id = request.form.get('player_id')
            if player_id and player_id in team.keepers:
                team.keepers.remove(player_id)
                player = state.get_player_by_id(player_id)
                if player:
                    player.status = PlayerStatus.AVAILABLE
                    player.current_team = None
                save_current_state(state)

        elif action == 'continue':
            if state.all_keepers_set():
                state.current_phase = Phase.EXPANSION
                save_current_state(state)
                return redirect(url_for('expansion'))

        elif action == 'update_team_name':
            old_name = request.form.get('old_name')
            new_name = request.form.get('new_name', '').strip()
            if old_name and new_name and old_name != new_name:
                team = state.get_team_by_name(old_name)
                if team:
                    team.name = new_name
                    for player in state.players:
                        if player.current_team == old_name:
                            player.current_team = new_name
                    save_current_state(state)

        return redirect(url_for('teams'))

    # Get added sleeper IDs to mark them in the UI
    added_sleeper_ids = {p.sleeper_id for p in state.players if p.sleeper_id}

    return render_template('teams.html',
                           state=state,
                           nfl_players=nfl_players,
                           added_sleeper_ids=added_sleeper_ids)


@app.route('/expansion', methods=['GET', 'POST'])
def expansion():
    """Expansion picks page - expansion teams pick from unprotected players"""
    state = get_state()

    # Redirect if not in expansion phase
    if state.current_phase not in [Phase.EXPANSION, Phase.KEEPERS]:
        if state.current_phase == Phase.SETUP:
            return redirect(url_for('index'))
        elif state.current_phase in [Phase.DRAFT_ORDER, Phase.DRAFT]:
            return redirect(url_for('draft_order'))

    nfl_players = fetch_nfl_players()
    current_team_name = state.get_current_expansion_team()

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'pick' and current_team_name:
            sleeper_id = request.form.get('sleeper_id')
            team = state.get_team_by_name(current_team_name)

            if sleeper_id and team:
                # Check if player already exists
                existing_player = next((p for p in state.players if p.sleeper_id == sleeper_id), None)

                if existing_player and existing_player.status == PlayerStatus.AVAILABLE:
                    existing_player.current_team = current_team_name
                    existing_player.status = PlayerStatus.EXPANSION_PICK
                    team.expansion_picks.append(existing_player.id)
                    state.expansion_current_pick += 1
                elif not existing_player:
                    # Add new player
                    sleeper_player = next((p for p in nfl_players if p['sleeper_id'] == sleeper_id), None)
                    if sleeper_player:
                        player = Player(
                            name=sleeper_player['name'],
                            position=sleeper_player['position'],
                            nfl_team=sleeper_player['team'] or '',
                            current_team=current_team_name,
                            status=PlayerStatus.EXPANSION_PICK,
                            bye_week=sleeper_player['bye_week'],
                            sleeper_id=sleeper_id,
                            id=str(uuid.uuid4())
                        )
                        state.players.append(player)
                        team.expansion_picks.append(player.id)
                        state.expansion_current_pick += 1

                save_current_state(state)

        elif action == 'continue':
            if state.all_expansion_picks_done():
                state.current_phase = Phase.DRAFT_ORDER
                # Initialize draft order with all teams
                state.draft_order = [t.name for t in state.teams]
                save_current_state(state)
                return redirect(url_for('draft_order'))

        return redirect(url_for('expansion'))

    # Get players that are available (not kept)
    available_players = state.get_available_players()
    added_sleeper_ids = {p.sleeper_id for p in state.players if p.sleeper_id}

    return render_template('expansion.html',
                           state=state,
                           nfl_players=nfl_players,
                           available_players=available_players,
                           current_team=current_team_name,
                           added_sleeper_ids=added_sleeper_ids)


@app.route('/draft-order', methods=['GET', 'POST'])
def draft_order():
    """Draft order page - arrange team order for snake draft"""
    state = get_state()

    # Redirect if not ready for draft order
    if state.current_phase in [Phase.SETUP, Phase.KEEPERS]:
        return redirect(url_for('index'))

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'save_order':
            # Get the new order from form
            order = request.form.get('order', '')
            if order:
                state.draft_order = order.split(',')
                save_current_state(state)

        elif action == 'start_draft':
            state.current_phase = Phase.DRAFT
            save_current_state(state)
            return redirect(url_for('draft'))

        return redirect(url_for('draft_order'))

    return render_template('draft_order.html', state=state)


@app.route('/draft', methods=['GET', 'POST'])
def draft():
    """Draft page - snake draft for remaining players"""
    state = get_state()

    # Redirect if not in draft phase
    if state.current_phase != Phase.DRAFT:
        return redirect(url_for('index'))

    nfl_players = fetch_nfl_players()
    current_team_name = state.get_current_draft_team()

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'pick' and current_team_name:
            sleeper_id = request.form.get('sleeper_id')
            team = state.get_team_by_name(current_team_name)

            if sleeper_id and team:
                # Check if player exists
                existing_player = next((p for p in state.players if p.sleeper_id == sleeper_id), None)

                if existing_player and existing_player.status == PlayerStatus.AVAILABLE:
                    existing_player.current_team = current_team_name
                    existing_player.status = PlayerStatus.DRAFTED
                    existing_player.draft_pick_number = state.current_pick + 1
                    team.draft_picks.append(existing_player.id)
                    state.current_pick += 1
                elif not existing_player:
                    # Add new player
                    sleeper_player = next((p for p in nfl_players if p['sleeper_id'] == sleeper_id), None)
                    if sleeper_player:
                        player = Player(
                            name=sleeper_player['name'],
                            position=sleeper_player['position'],
                            nfl_team=sleeper_player['team'] or '',
                            current_team=current_team_name,
                            status=PlayerStatus.DRAFTED,
                            draft_pick_number=state.current_pick + 1,
                            bye_week=sleeper_player['bye_week'],
                            sleeper_id=sleeper_id,
                            id=str(uuid.uuid4())
                        )
                        state.players.append(player)
                        team.draft_picks.append(player.id)
                        state.current_pick += 1

                save_current_state(state)

        return redirect(url_for('draft'))

    available_players = state.get_available_players()
    added_sleeper_ids = {p.sleeper_id for p in state.players if p.sleeper_id}

    # Calculate round info
    total_teams = len(state.draft_order)
    current_round = (state.current_pick // total_teams) + 1 if total_teams > 0 else 1
    pick_in_round = (state.current_pick % total_teams) + 1 if total_teams > 0 else 1

    return render_template('draft.html',
                           state=state,
                           nfl_players=nfl_players,
                           available_players=available_players,
                           current_team=current_team_name,
                           current_round=current_round,
                           pick_in_round=pick_in_round,
                           added_sleeper_ids=added_sleeper_ids)


# API endpoints
@app.route('/api/state', methods=['GET'])
def api_state():
    """API endpoint to get current state"""
    state = get_state()
    return jsonify(state.to_dict())


@app.route('/api/reset', methods=['POST'])
def api_reset():
    """Reset draft state"""
    state = DraftState()
    save_current_state(state)
    return jsonify({'success': True})


@app.route('/api/refresh-players', methods=['POST'])
def api_refresh_players():
    """Refresh NFL player data from Sleeper API"""
    clear_sleeper_cache()
    players = fetch_nfl_players()
    return jsonify({'success': True, 'count': len(players)})


if __name__ == '__main__':
    os.makedirs('data', exist_ok=True)
    app.run(debug=True, host='0.0.0.0', port=5001)
