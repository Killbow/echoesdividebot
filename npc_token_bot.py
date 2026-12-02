import discord
from discord.ext import commands, tasks
from datetime import datetime, timedelta
import json
import os
import re
import sys

import aiohttp
from dotenv import load_dotenv

# read .env before the settings below (TEAMUP_API_KEY, DISCORD_BOT_TOKEN)
load_dotenv()

# ════════════════════════════════════════════════════════════
#  BOT SETUP
# ════════════════════════════════════════════════════════════

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix='!', intents=intents)

# ── AESTHETIC ────────────────────────────────────────────────
ED_GOLD = 0xC9A84C      # Candlelit Hall parchment gold
DANGER_RED = 0xFF1744
DIAMOND = '◆'

# ── CHANNEL ──────────────────────────────────────────────────
TOKEN_CHANNEL_ID = 1519458678187757689

# ── TEAMUP EVENT TRACKING ────────────────────────────────────
TEAMUP_EVENTS_CHANNEL_ID = 1356952955881914481
TEAMUP_PING_ROLE_ID = 1356029555541938297
TEAMUP_CALENDAR_KEY = 'ksakw1uh1xsbh2rqyp'
TEAMUP_API_KEY = os.getenv('TEAMUP_API_KEY', '')  # kept in .env, never in git
TEAMUP_POLL_MINUTES = 5
TEAMUP_LOOKAHEAD_DAYS = 90

# ── STORAGE ──────────────────────────────────────────────────
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '/persistance/npc_tokens.json')

DEFAULT_DATA = {
    'players': {},              # { "user_id": {"tokens": int} }
    'leaderboard_message_id': None,
    'log': []                   # [{ts, actor_id, actor_name, action, target_id, target_name, amount, new_total}]
}


def load_data() -> dict:
    if not os.path.exists(DATA_FILE):
        save_data(DEFAULT_DATA)
        return json.loads(json.dumps(DEFAULT_DATA))
    with open(DATA_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_data(data: dict) -> None:
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ── TEAMUP SEEN-EVENTS STORAGE ───────────────────────────────
TEAMUP_DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '/persistance/teamup_seen.json')


def load_teamup_seen() -> dict:
    if not os.path.exists(TEAMUP_DATA_FILE):
        data = {'seen_ids': [], 'initialized': False}
        save_teamup_seen(data)
        return data
    try:
        with open(TEAMUP_DATA_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(f'⚠ teamup_seen.json is corrupted ({e}) — backing it up and starting fresh.')
        backup_path = TEAMUP_DATA_FILE + '.bak'
        try:
            os.replace(TEAMUP_DATA_FILE, backup_path)
            print(f'  (bad file saved as {backup_path} in case you want to recover data from it)')
        except OSError:
            pass
        data = {'seen_ids': [], 'initialized': False}
        save_teamup_seen(data)
        return data


def save_teamup_seen(data: dict) -> None:
    with open(TEAMUP_DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def strip_html(raw: str) -> str:
    """Teamup notes come as HTML; strip tags for plain display in Discord."""
    if not raw:
        return ''
    return re.sub('<[^<]+?>', '', raw).strip()


def add_log(data: dict, actor: discord.abc.User, action: str,
            target: discord.abc.User, amount: int, new_total: int) -> None:
    data['log'].append({
        'ts': datetime.now().isoformat(timespec='seconds'),
        'actor_id': actor.id,
        'actor_name': str(actor),
        'action': action,
        'target_id': target.id,
        'target_name': str(target),
        'amount': amount,
        'new_total': new_total,
    })
    # keep the log from growing forever
    data['log'] = data['log'][-500:]


# ════════════════════════════════════════════════════════════
#  LEADERBOARD EMBED
# ════════════════════════════════════════════════════════════

def build_leaderboard_embed(data: dict) -> discord.Embed:
    embed = discord.Embed(
        title='NPC Token Tracking',
        color=ED_GOLD,
        timestamp=datetime.now()
    )
    players = data['players']
    if not players:
        embed.description = '*No tokens tracked yet.*'
    else:
        ranked = sorted(players.items(), key=lambda kv: kv[1]['tokens'], reverse=True)
        lines = [f'{DIAMOND} <@{uid}> x{p["tokens"]}' for uid, p in ranked if p['tokens'] > 0]
        embed.description = '\n'.join(lines) if lines else '*No tokens tracked yet.*'
    embed.set_footer(text='Updated')
    return embed


async def get_token_channel(guild: discord.Guild) -> discord.TextChannel:
    channel = guild.get_channel(TOKEN_CHANNEL_ID)
    if channel is None:
        channel = await bot.fetch_channel(TOKEN_CHANNEL_ID)
    return channel


async def update_leaderboard(guild: discord.Guild, data: dict) -> None:
    channel = await get_token_channel(guild)
    embed = build_leaderboard_embed(data)
    msg_id = data.get('leaderboard_message_id')

    message = None
    if msg_id:
        try:
            message = await channel.fetch_message(msg_id)
        except discord.NotFound:
            message = None

    if message is None:
        message = await channel.send(embed=embed)
        try:
            await message.pin()
        except discord.HTTPException:
            pass
        data['leaderboard_message_id'] = message.id
        save_data(data)
    else:
        await message.edit(embed=embed)


# ════════════════════════════════════════════════════════════
#  TEAMUP EVENT TRACKING
# ════════════════════════════════════════════════════════════

async def fetch_teamup_events() -> list:
    if not TEAMUP_CALENDAR_KEY or not TEAMUP_API_KEY:
        print('⚠ TEAMUP_CALENDAR_KEY or TEAMUP_API_KEY not set — skipping check.')
        return []

    start = datetime.now().strftime('%Y-%m-%d')
    end = (datetime.now() + timedelta(days=TEAMUP_LOOKAHEAD_DAYS)).strftime('%Y-%m-%d')
    url = f'https://api.teamup.com/{TEAMUP_CALENDAR_KEY}/events'
    params = {'startDate': start, 'endDate': end}
    headers = {'Teamup-Token': TEAMUP_API_KEY}

    async with aiohttp.ClientSession() as session:
        async with session.get(url, params=params, headers=headers) as resp:
            if resp.status != 200:
                print(f'⚠ Teamup API returned {resp.status}')
                return []
            data = await resp.json()
            return data.get('events', [])


def build_teamup_event_embed(ev: dict) -> discord.Embed:
    title = ev.get('title') or 'Untitled event'
    start_dt = datetime.fromisoformat(ev['start_dt'].replace('Z', '+00:00'))
    end_dt = datetime.fromisoformat(ev['end_dt'].replace('Z', '+00:00'))
    start_ts = int(start_dt.timestamp())
    end_ts = int(end_dt.timestamp())

    if ev.get('all_day'):
        # :D -> full date, no time (viewer's locale, no timezone confusion for all-day events)
        when = f'<t:{start_ts}:D>'
    else:
        # :F -> full date + time, :t -> time only, both rendered in each viewer's local timezone
        when = f'<t:{start_ts}:F> → <t:{end_ts}:t>'

    embed = discord.Embed(
        title=f'{DIAMOND} {title}',
        description=strip_html(ev.get('notes', ''))[:1000] or None,
        color=ED_GOLD,
        timestamp=start_dt  # footer shows the event's own date, not the post time
    )
    embed.add_field(name='When', value=when, inline=False)
    if ev.get('where'):
        embed.add_field(name='Where', value=ev['where'], inline=False)
    embed.set_footer(text='New event on the guild calendar')
    return embed


@tasks.loop(minutes=TEAMUP_POLL_MINUTES)
async def check_teamup_events():
    seen = load_teamup_seen()
    events = await fetch_teamup_events()
    if not events:
        return

    # First run ever: baseline the existing events silently, don't announce the backlog.
    if not seen.get('initialized'):
        seen['seen_ids'] = [str(ev['id']) for ev in events]
        seen['initialized'] = True
        save_teamup_seen(seen)
        print(f'🗓 Teamup tracker initialized with {len(events)} existing events.')
        return

    seen_ids_list = seen['seen_ids']          # ordered, oldest first
    seen_ids_set = set(seen_ids_list)          # for fast membership checks
    new_events = [ev for ev in events if str(ev['id']) not in seen_ids_set]
    if not new_events:
        return

    channel = bot.get_channel(TEAMUP_EVENTS_CHANNEL_ID)
    if channel is None:
        try:
            channel = await bot.fetch_channel(TEAMUP_EVENTS_CHANNEL_ID)
        except discord.HTTPException as e:
            print(f'✗ Could not fetch Teamup events channel: {e}')
            return

    for ev in new_events:
        embed = build_teamup_event_embed(ev)
        try:
            message = await channel.send(
                content=f'<@&{TEAMUP_PING_ROLE_ID}> New event on the guild calendar!',
                embed=embed,
                allowed_mentions=discord.AllowedMentions(roles=True)
            )
            await message.create_thread(name=(ev.get('title') or 'Event')[:90])
        except discord.HTTPException as e:
            print(f'✗ Could not announce Teamup event {ev.get("id")}: {e}')
            continue
        seen_ids_list.append(str(ev['id']))    # append preserves chronological order

    seen['seen_ids'] = seen_ids_list[-1000:]   # trims the oldest entries, not random ones
    save_teamup_seen(seen)


@check_teamup_events.before_loop
async def before_teamup_check():
    await bot.wait_until_ready()


async def cleanup(ctx: commands.Context, delay: int = 4, extra: discord.Message = None) -> None:
    """Delete the invoking command (and an optional extra reply) to keep the channel clean."""
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    if extra is not None:
        try:
            await extra.delete(delay=delay)
        except discord.HTTPException:
            pass


def in_token_channel():
    async def predicate(ctx):
        return ctx.channel.id == TOKEN_CHANNEL_ID
    return commands.check(predicate)


# ════════════════════════════════════════════════════════════
#  COMMANDS
# ════════════════════════════════════════════════════════════

@bot.group(name='tokens', invoke_without_command=True)
@in_token_channel()
async def tokens(ctx):
    data = load_data()
    await update_leaderboard(ctx.guild, data)
    await cleanup(ctx)


@tokens.command(name='add')
@in_token_channel()
async def tokens_add(ctx, member: discord.Member, amount: int = 1):
    data = load_data()
    uid = str(member.id)
    entry = data['players'].setdefault(uid, {'tokens': 0})
    entry['tokens'] = max(0, entry['tokens'] + amount)
    add_log(data, ctx.author, 'add', member, amount, entry['tokens'])
    save_data(data)
    await update_leaderboard(ctx.guild, data)
    reply = await ctx.send(f'{DIAMOND} {member.mention} → {entry["tokens"]} tokens', delete_after=4)
    await cleanup(ctx, extra=reply)


@tokens.command(name='remove')
@in_token_channel()
async def tokens_remove(ctx, member: discord.Member, amount: int = 1):
    data = load_data()
    uid = str(member.id)
    entry = data['players'].setdefault(uid, {'tokens': 0})
    entry['tokens'] = max(0, entry['tokens'] - amount)
    add_log(data, ctx.author, 'remove', member, -amount, entry['tokens'])
    save_data(data)
    await update_leaderboard(ctx.guild, data)
    reply = await ctx.send(f'{DIAMOND} {member.mention} → {entry["tokens"]} tokens', delete_after=4)
    await cleanup(ctx, extra=reply)


@tokens.command(name='set')
@in_token_channel()
async def tokens_set(ctx, member: discord.Member, amount: int):
    data = load_data()
    uid = str(member.id)
    entry = data['players'].setdefault(uid, {'tokens': 0})
    old = entry['tokens']
    entry['tokens'] = max(0, amount)
    add_log(data, ctx.author, 'set', member, entry['tokens'] - old, entry['tokens'])
    save_data(data)
    await update_leaderboard(ctx.guild, data)
    reply = await ctx.send(f'{DIAMOND} {member.mention} → {entry["tokens"]} tokens', delete_after=4)
    await cleanup(ctx, extra=reply)


@tokens.command(name='clear')
@in_token_channel()
async def tokens_clear(ctx, member: discord.Member):
    data = load_data()
    uid = str(member.id)
    if uid in data['players']:
        old = data['players'][uid]['tokens']
        del data['players'][uid]
        add_log(data, ctx.author, 'clear', member, -old, 0)
        save_data(data)
        await update_leaderboard(ctx.guild, data)
    reply = await ctx.send(f'{DIAMOND} {member.mention} removed from tracker', delete_after=4)
    await cleanup(ctx, extra=reply)


@tokens.command(name='log')
@in_token_channel()
async def tokens_log(ctx, count: int = 10):
    data = load_data()
    entries = data['log'][-count:][::-1]
    if not entries:
        lines = ['*No log entries yet.*']
    else:
        lines = []
        for e in entries:
            sign = '+' if e['amount'] >= 0 else ''
            lines.append(
                f"`{e['ts']}` **{e['actor_name']}** {e['action']} {sign}{e['amount']} "
                f"→ **{e['target_name']}** (now {e['new_total']})"
            )
    embed = discord.Embed(title='Token Log', description='\n'.join(lines), color=ED_GOLD)

    sent_dm = False
    try:
        await ctx.author.send(embed=embed)
        sent_dm = True
    except discord.Forbidden:
        pass

    if sent_dm:
        await cleanup(ctx)
    else:
        reply = await ctx.send(embed=embed, delete_after=15)
        await cleanup(ctx, extra=reply)


# ── ERROR HANDLING ───────────────────────────────────────────

@tokens_add.error
@tokens_remove.error
@tokens_set.error
async def tokens_amount_error(ctx, error):
    if isinstance(error, (commands.MissingRequiredArgument, commands.BadArgument)):
        reply = await ctx.send('❌ Usage: `!tokens add @player [amount]` (amount defaults to 1)', delete_after=5)
        await cleanup(ctx, extra=reply)


@tokens_clear.error
async def tokens_clear_error(ctx, error):
    if isinstance(error, (commands.MissingRequiredArgument, commands.BadArgument)):
        reply = await ctx.send('❌ Usage: `!tokens clear @player`', delete_after=5)
        await cleanup(ctx, extra=reply)


@tokens.error
async def tokens_group_error(ctx, error):
    if isinstance(error, commands.CheckFailure):
        return  # silently ignore commands used outside the token channel


# ════════════════════════════════════════════════════════════
#  STARTUP
# ════════════════════════════════════════════════════════════

@bot.event
async def on_ready():
    print(f'🪙 Logged in as {bot.user}')
    data = load_data()
    for guild in bot.guilds:
        channel = guild.get_channel(TOKEN_CHANNEL_ID)
        if channel is not None:
            try:
                await update_leaderboard(guild, data)
                print(f'  ✓ Leaderboard ready in #{channel.name} ({guild.name})')
            except Exception as e:
                print(f'  ✗ Could not set up leaderboard: {e}')

    if not check_teamup_events.is_running():
        check_teamup_events.start()
        print(f'🗓 Teamup event tracker running (every {TEAMUP_POLL_MINUTES} min)')


# ════════════════════════════════════════════════════════════
#  RUN
# ════════════════════════════════════════════════════════════

if __name__ == '__main__':
    from dotenv import load_dotenv

    load_dotenv()
    TOKEN = sys.argv[1] if len(sys.argv) > 1 else os.getenv('DISCORD_BOT_TOKEN')

    if not TOKEN:
        print('=' * 60)
        print('ERROR: No Discord bot token found!')
        print('Provide via .env: DISCORD_BOT_TOKEN=your_token')
        print('Or: python npc_token_bot.py YOUR_TOKEN')
        print('=' * 60)
        sys.exit(1)

    print('🪙 Starting NPC Token Tracker...')
    print('Press Ctrl+C to stop\n')

    try:
        bot.run(TOKEN)
    except discord.LoginFailure:
        print('\nERROR: Invalid token.')
    except KeyboardInterrupt:
        print('\n\nStopped.')
    except Exception as e:
        print(f'\n\nUnexpected error: {e}')
