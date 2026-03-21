import discord
from discord.ext import commands
from datetime import datetime
import json
import os

# Bot configuration
intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True
intents.members = True

bot = commands.Bot(command_prefix='!', intents=intents)

# Color scheme - Adventurer's Guild neon green
GUILD_GREEN = 0x00FF41  # Intense neon green
QUEST_GOLD = 0xFFD700   # Gold for rewards
DANGER_RED = 0xFF1744   # For warnings

# Channel IDs
CHARACTER_VC_ID = 1359588246279033023
NPC_VC_ID = 1359602284224446746

# Active events storage
active_events = {}

class EventSession:
    def __init__(self, name, channel_id):
        self.name = name
        self.start_time = datetime.now()
        self.channel_id = channel_id
        self.participants = {}  # {user_id: {"character": name, "type": "character/npc"}}
        
    def add_participant(self, user_id, character_name, participant_type):
        self.participants[user_id] = {
            "character": character_name,
            "type": participant_type
        }
    
    def get_duration(self):
        duration = datetime.now() - self.start_time
        hours, remainder = divmod(int(duration.total_seconds()), 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours}h {minutes}m {seconds}s"

def get_display_name(member):
    """Get server nickname if available, otherwise username"""
    if hasattr(member, 'nick') and member.nick:
        return member.nick
    return member.name

@bot.event
async def on_ready():
    print(f'⚔️  {bot.user} has awakened!')
    print(f'📜 The Adventurer\'s Guild is now accepting quests!')
    print(f'🌟 Ready to chronicle heroic tales...\n')

@bot.group(name='event')
async def event(ctx):
    """Chronicle your heroic adventures and guild quests"""
    if ctx.invoked_subcommand is None:
        embed = discord.Embed(
            title="⚔️ Adventurer's Guild - Quest Chronicle",
            description="Record your epic tales and adventures!",
            color=GUILD_GREEN
        )
        embed.add_field(
            name="📜 Available Commands",
            value=(
                "`!event start <quest_name>` - Begin a new quest\n"
                "`!event join <character_name>` - Join the party\n"
                "`!event stop <gold> <xp>` - Complete the quest\n"
                "`!event status` - Check quest progress\n"
                "`!event leave` - Depart from the party"
            ),
            inline=False
        )
        embed.set_footer(text="May fortune favor the bold!")
        await ctx.send(embed=embed)

@event.command(name='start')
async def event_start(ctx, *, event_name: str):
    """Embark on a new quest
    Usage: !event start <quest_name>
    """
    channel_id = ctx.channel.id
    
    if channel_id in active_events:
        embed = discord.Embed(
            title="⚠️ Quest Already in Progress",
            description=f"The guild is currently undertaking:\n**{active_events[channel_id].name}**\n\nComplete it first with `!event stop`",
            color=DANGER_RED
        )
        await ctx.send(embed=embed)
        return
    
    # Create new event session
    active_events[channel_id] = EventSession(event_name, channel_id)
    
    embed = discord.Embed(
        title="⚔️ Quest Initiated",
        description=f"**{event_name}**",
        color=GUILD_GREEN,
        timestamp=datetime.now()
    )
    embed.add_field(name="🗡️ Quest Master", value=ctx.author.mention, inline=True)
    embed.add_field(name="📍 Guild Hall", value=ctx.channel.mention, inline=True)
    embed.set_footer(text="Adventurers! Use !event join <character> to assemble the party")
    
    await ctx.send(embed=embed)

@event.command(name='join')
async def event_join(ctx, *, character_name: str):
    """Join the adventuring party
    Usage: !event join <character_name>
    """
    channel_id = ctx.channel.id
    
    if channel_id not in active_events:
        embed = discord.Embed(
            title="❌ No Active Quest",
            description="There is no quest currently in progress.\n\nInitiate one with `!event start <quest_name>`",
            color=DANGER_RED
        )
        await ctx.send(embed=embed)
        return
    
    event_session = active_events[channel_id]
    user = ctx.author
    
    # Check if user is in a voice channel
    if user.voice is None:
        embed = discord.Embed(
            title="🚫 Not in Voice Channel",
            description=f"{user.mention}, you must be present in the guild's voice halls to join this quest!",
            color=DANGER_RED
        )
        embed.set_footer(text="Enter either the Adventurer's Hall or the NPC Quarters")
        await ctx.send(embed=embed)
        return
    
    user_vc_id = user.voice.channel.id
    
    # Determine participant type based on VC
    if user_vc_id == CHARACTER_VC_ID:
        participant_type = "character"
        type_emoji = "⚔️"
        type_title = "Adventurer"
    elif user_vc_id == NPC_VC_ID:
        participant_type = "npc"
        type_emoji = "🎭"
        type_title = "NPC"
    else:
        embed = discord.Embed(
            title="⚠️ Wrong Voice Channel",
            description=f"{user.mention}, you are not in the designated guild halls!",
            color=DANGER_RED
        )
        embed.add_field(
            name="Valid Locations",
            value="• Adventurer's Hall (Characters)\n• NPC Quarters (NPCs)",
            inline=False
        )
        await ctx.send(embed=embed)
        return
    
    # Add participant to event
    event_session.add_participant(user.id, character_name, participant_type)
    
    player_name = get_display_name(user)
    await ctx.send(f'{type_emoji} **{character_name}** has joined the party as {type_title}! *(Player: {player_name})*')

@event.command(name='stop')
async def event_stop(ctx, gold: int = 0, xp: int = 0):
    """Complete the quest and distribute rewards
    Usage: !event stop <gold> <xp>
    """
    channel_id = ctx.channel.id
    
    if channel_id not in active_events:
        embed = discord.Embed(
            title="❌ No Active Quest",
            description="There is no quest to complete in this hall.",
            color=DANGER_RED
        )
        await ctx.send(embed=embed)
        return
    
    event_session = active_events[channel_id]
    
    # Create summary embed
    embed = discord.Embed(
        title="🏆 Quest Complete!",
        description=f"**{event_session.name}**",
        color=QUEST_GOLD,
        timestamp=datetime.now()
    )
    
    embed.add_field(name="⏱️ Duration", value=event_session.get_duration(), inline=True)
    embed.add_field(name="💰 Gold Earned", value=f"{gold:,} gold", inline=True)
    embed.add_field(name="✨ Experience", value=f"{xp:,} XP", inline=True)
    
    # Separate characters and NPCs
    characters = []
    npcs = []
    
    for user_id, data in event_session.participants.items():
        try:
            member = ctx.guild.get_member(user_id)
            if member:
                player_name = get_display_name(member)
            else:
                # Fallback if member not found
                user = await bot.fetch_user(user_id)
                player_name = user.name
            
            entry = f"• **{data['character']}** *({player_name})*"
            
            if data['type'] == 'character':
                characters.append(entry)
            else:
                npcs.append(entry)
        except Exception as e:
            print(f"Error fetching user {user_id}: {e}")
            entry = f"• **{data['character']}** *(Unknown Player)*"
            if data['type'] == 'character':
                characters.append(entry)
            else:
                npcs.append(entry)
    
    # Add attendance fields
    if characters:
        embed.add_field(
            name=f"⚔️ Brave Adventurers ({len(characters)})",
            value="\n".join(characters),
            inline=False
        )
    
    if npcs:
        embed.add_field(
            name=f"🎭 Quest Participants ({len(npcs)})",
            value="\n".join(npcs),
            inline=False
        )
    
    if not characters and not npcs:
        embed.add_field(
            name="Party Roster",
            value="*The halls were empty... A solo adventure perhaps?*",
            inline=False
        )
    
    embed.set_footer(text=f"Quest begun at {event_session.start_time.strftime('%H:%M:%S')} • The guild archives your triumph!")
    
    await ctx.send(embed=embed)
    
    # Remove the event from active events
    del active_events[channel_id]

@event.command(name='status')
async def event_status(ctx):
    """Check the current quest status
    Usage: !event status
    """
    channel_id = ctx.channel.id
    
    if channel_id not in active_events:
        embed = discord.Embed(
            title="ℹ️ Guild Hall Status",
            description="No active quest in this hall.\n\nReady to begin a new adventure?",
            color=GUILD_GREEN
        )
        embed.set_footer(text="Use !event start <quest_name> to begin")
        await ctx.send(embed=embed)
        return
    
    event_session = active_events[channel_id]
    
    embed = discord.Embed(
        title="📊 Quest Progress",
        description=f"**{event_session.name}**",
        color=GUILD_GREEN,
        timestamp=datetime.now()
    )
    
    embed.add_field(name="⏱️ Time Elapsed", value=event_session.get_duration(), inline=True)
    embed.add_field(name="👥 Party Size", value=str(len(event_session.participants)), inline=True)
    
    # List current participants
    if event_session.participants:
        characters = []
        npcs = []
        
        for user_id, data in event_session.participants.items():
            try:
                member = ctx.guild.get_member(user_id)
                if member:
                    player_name = get_display_name(member)
                else:
                    user = await bot.fetch_user(user_id)
                    player_name = user.name
                
                entry = f"• **{data['character']}** *({player_name})*"
                
                if data['type'] == 'character':
                    characters.append(entry)
                else:
                    npcs.append(entry)
            except Exception as e:
                print(f"Error fetching user {user_id}: {e}")
                entry = f"• **{data['character']}** *(Unknown Player)*"
                if data['type'] == 'character':
                    characters.append(entry)
                else:
                    npcs.append(entry)
        
        if characters:
            embed.add_field(
                name="⚔️ Adventurers",
                value="\n".join(characters),
                inline=False
            )
        
        if npcs:
            embed.add_field(
                name="🎭 Quest Participants",
                value="\n".join(npcs),
                inline=False
            )
    
    embed.set_footer(text="The quest continues...")
    await ctx.send(embed=embed)

@event.command(name='leave')
async def event_leave(ctx):
    """Depart from the current quest
    Usage: !event leave
    """
    channel_id = ctx.channel.id
    
    if channel_id not in active_events:
        embed = discord.Embed(
            title="❌ No Active Quest",
            description="There is no quest to leave.",
            color=DANGER_RED
        )
        await ctx.send(embed=embed)
        return
    
    event_session = active_events[channel_id]
    user_id = ctx.author.id
    
    if user_id not in event_session.participants:
        await ctx.send(f'❌ {ctx.author.mention}, you are not part of this quest.')
        return
    
    character_name = event_session.participants[user_id]['character']
    del event_session.participants[user_id]
    
    await ctx.send(f'👋 **{character_name}** has departed from the party. Safe travels, adventurer!')

# Error handling
@event_start.error
async def event_start_error(ctx, error):
    if isinstance(error, commands.MissingRequiredArgument):
        embed = discord.Embed(
            title="❌ Missing Quest Name",
            description="Please name your adventure!\n\nUsage: `!event start <quest_name>`",
            color=DANGER_RED
        )
        embed.add_field(
            name="Example",
            value="`!event start The Crystal Caverns Expedition`",
            inline=False
        )
        await ctx.send(embed=embed)

@event_join.error
async def event_join_error(ctx, error):
    if isinstance(error, commands.MissingRequiredArgument):
        embed = discord.Embed(
            title="❌ Missing Character Name",
            description="Who are you, brave adventurer?\n\nUsage: `!event join <character_name>`",
            color=DANGER_RED
        )
        embed.add_field(
            name="Example",
            value="`!event join Aria Shadowblade`",
            inline=False
        )
        await ctx.send(embed=embed)

@event_stop.error
async def event_stop_error(ctx, error):
    if isinstance(error, commands.BadArgument):
        embed = discord.Embed(
            title="❌ Invalid Rewards",
            description="Gold and XP must be numbers!\n\nUsage: `!event stop <gold> <xp>`",
            color=DANGER_RED
        )
        embed.add_field(
            name="Example",
            value="`!event stop 500 2000`",
            inline=False
        )
        await ctx.send(embed=embed)

# Run the bot
if __name__ == '__main__':
    from dotenv import load_dotenv
    import sys
    
    # Load environment variables from .env file
    load_dotenv()
    
    # Try to get token from command line argument first, then environment variable
    TOKEN = sys.argv[1] if len(sys.argv) > 1 else os.getenv('DISCORD_BOT_TOKEN')
    
    if not TOKEN:
        print("=" * 60)
        print("ERROR: No Discord bot token found!")
        print("=" * 60)
        print("\nPlease provide your token using ONE of these methods:\n")
        print("1. Environment Variable (Recommended):")
        print("   - Create a .env file with: DISCORD_BOT_TOKEN=your_token")
        print("   - Then run: python vrchat_session_bot.py\n")
        print("2. Command Line Argument:")
        print("   - Run: python vrchat_session_bot.py YOUR_TOKEN\n")
        print("=" * 60)
        sys.exit(1)
    
    print("🏰 Initializing the Adventurer's Guild...")
    print("⚔️  Press Ctrl+C to close the guild halls\n")
    
    try:
        bot.run(TOKEN)
    except discord.LoginFailure:
        print("\n" + "=" * 60)
        print("ERROR: Invalid guild credentials!")
        print("=" * 60)
        print("\nPlease check that your token is correct.")
        print("You can get a new token from:")
        print("https://discord.com/developers/applications")
        print("=" * 60)
    except KeyboardInterrupt:
        print("\n\n🌙 The guild halls have closed for the night.")
        print("⚔️  Until next time, brave adventurers!")
    except Exception as e:
        print(f"\n\n💥 An unexpected calamity occurred: {e}")
