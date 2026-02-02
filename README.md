# Fantasy Football Expansion Draft App

A local Python web application to manage an expansion draft for a dynasty fantasy football league.

## Setup

1. Install Python 3.8 or higher
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the application:
   ```bash
   python app.py
   ```
4. Open your browser and navigate to `http://localhost:5000`

## Usage

1. **Add Players**: Navigate to the Players page and add all players with their details (name, position, NFL team, etc.)

2. **Keeper Phase**: Each of the 8 existing teams selects 4 keepers from their roster

3. **Expansion Phase**: The 2 new expansion teams each pick 4 players from the unprotected pool

4. **Draft Phase**: Conduct a snake draft for the remaining players with all 10 teams

## Features

- Track keepers for existing teams
- Manage expansion team picks
- Conduct snake draft with automatic order calculation
- View available player pool at each phase
- Persistent state saved to JSON file


