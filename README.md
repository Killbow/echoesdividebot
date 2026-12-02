# Echoes Divide Discord bots

This repo holds two bots:

- **`npc_token_bot.py` (the one running live, in Docker):** NPC token tracking with a leaderboard
  (`!tokens add/remove/set/clear/log`) and Teamup calendar event posts. Copy `.env.example` to `.env`, fill in
  `DISCORD_BOT_TOKEN` and `TEAMUP_API_KEY`, then `docker build -t echos-bot . && docker run -d --name echos-bot
  -v echos-data:/persistance echos-bot`. Token data lives in `/persistance/` inside the container, so keep that
  folder on a volume. `.env` and `persistance/` are never committed.
- **`vrchat_session_bot.py` (older):** the session tracker described below.

# VRChat Roleplay Session Tracker Bot

A Discord bot to track VRChat roleplay sessions with attendance, rewards, and session management.

## Features

- **Session Management**: Start and stop roleplay events with timestamps
- **Automatic Role Detection**: Identifies participants as Characters or NPCs based on voice channel
- **Attendance Tracking**: Records all participants with their character names
- **Reward System**: Track gold and XP for each session
- **Session Summary**: Beautiful embeds showing duration, attendance, and rewards

## Setup

### 1. Install Python Dependencies

```bash
pip install -r requirements.txt
```

### 2. Create a Discord Bot

1. Go to [Discord Developer Portal](https://discord.com/developers/applications)
2. Click "New Application" and give it a name
3. Go to the "Bot" section and click "Add Bot"
4. Under "Privileged Gateway Intents", enable:
   - **MESSAGE CONTENT INTENT**
   - **SERVER MEMBERS INTENT**
   - **PRESENCE INTENT**
5. Copy your bot token (you'll need this to run the bot)

### 3. Invite the Bot to Your Server

1. Go to "OAuth2" → "URL Generator"
2. Select scopes:
   - `bot`
   - `applications.commands`
3. Select bot permissions:
   - `Send Messages`
   - `Embed Links`
   - `Read Message History`
   - `Read Messages/View Channels`
   - `Connect` (for voice channels)
   - `View Voice Channels`
4. Copy the generated URL and open it in your browser to invite the bot

### 4. Run the Bot

```bash
python vrchat_session_bot.py YOUR_BOT_TOKEN
```

Or use an environment variable:
```bash
export DISCORD_BOT_TOKEN=your_token_here
python vrchat_session_bot.py
```

## Commands

### `!event start <event_name>`
Starts a new roleplay session with the given name.

**Example:**
```
!event start The Dragon's Lair Quest
```

### `!event join <character_name>`
Adds your character to the current session. You must be in either the Character or NPC voice channel.

**Example:**
```
!event join Aria Shadowblade
```

**Behavior:**
- If you're in the Character VC (ID: 1359588246279033023), you'll be marked as a Character ⚔️
- If you're in the NPC VC (ID: 1359602284224446746), you'll be marked as an NPC 👤

### `!event stop <gold> <xp>`
Ends the current session and displays a summary with:
- Event name
- Duration
- Gold reward
- XP reward
- List of all Characters
- List of all NPCs

**Example:**
```
!event stop 250 1500
```

### `!event status`
Shows the current status of the active event including duration and participants.

### `!event leave`
Removes yourself from the current event.

## Configuration

To change the voice channel IDs, edit these lines in `vrchat_session_bot.py`:

```python
# Channel IDs
CHARACTER_VC_ID = 1359588246279033023  # Your character VC ID
NPC_VC_ID = 1359602284224446746        # Your NPC VC ID
```

## Example Usage Flow

```
Player 1: !event start The Haunted Mansion Investigation
Bot: 🎬 Event Started: The Haunted Mansion Investigation

Player 1 (in Character VC): !event join Detective Morgan
Bot: ⚔️ Detective Morgan (CHARACTER) joined the event!

Player 2 (in Character VC): !event join Lady Rosewood
Bot: ⚔️ Lady Rosewood (CHARACTER) joined the event!

Player 3 (in NPC VC): !event join Ghostly Butler
Bot: 👤 Ghostly Butler (NPC) joined the event!

Player 1: !event status
Bot: [Shows current participants and duration]

Player 1: !event stop 300 2000
Bot: [Shows beautiful summary with all attendance, duration, and rewards]
```

## Features Breakdown

- ✅ Records start timestamp
- ✅ Records event name
- ✅ Detects Character vs NPC based on VC
- ✅ Tracks all participants
- ✅ Shows duration, gold, and XP
- ✅ Beautiful Discord embeds
- ✅ Multiple events in different channels
- ✅ Status checking
- ✅ Leave command

## Troubleshooting

**Bot not responding to commands:**
- Make sure Message Content Intent is enabled in the Developer Portal
- Verify the bot has permissions to read and send messages in the channel

**Can't join event:**
- Make sure you're in one of the designated voice channels
- Verify the voice channel IDs in the code match your server's channels

**Bot won't start:**
- Check that you have Python 3.8 or higher
- Verify all dependencies are installed
- Make sure your bot token is correct

## Notes

- Each text channel can have one active event at a time
- Participants must be in the correct voice channel to join
- The bot tracks events per channel, so multiple sessions can run simultaneously in different channels
- All times are recorded in the bot's system timezone
