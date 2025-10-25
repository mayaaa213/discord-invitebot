import os
import discord
from discord import app_commands
from discord.ext import commands
from keep_alive import keep_alive
import json
from datetime import datetime, timedelta

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

bot = commands.Bot(command_prefix="m!", intents=intents, help_command=None)

PINK = 0xFFB6C1
LIGHT_PINK = 0xFFD1DC
ROSE = 0xFF69B4
SOFT_PINK = 0xFFC0CB

REWARD_ROLES = {
    5: "Beginner inviter",
    10: "Bronze inviter",
    25: "Silver inviter",
    50: "Gold inviter",
    100: "Secret advertiser",
    200: "Celestial advertiser"
}

INVITE_DATA_FILE = "invite_data.json"

if os.path.exists(INVITE_DATA_FILE):
    with open(INVITE_DATA_FILE, "r") as f:
        invite_data = json.load(f)
        for user_id in invite_data:
            if isinstance(invite_data[user_id], int):
                invite_data[user_id] = {
                    "total": invite_data[user_id],
                    "left": 0,
                    "fake": 0,
                    "members": {}
                }
else:
    invite_data = {}

guild_invites = {}
member_join_times = {}

# ---- Announcement channels ----
ANNOUNCE_FILE = "announce_channel.json"
JOIN_FILE = "join_channel.json"

if os.path.exists(ANNOUNCE_FILE):
    with open(ANNOUNCE_FILE, "r") as f:
        announce_data = json.load(f)
else:
    announce_data = {}

if os.path.exists(JOIN_FILE):
    with open(JOIN_FILE, "r") as f:
        join_data = json.load(f)
else:
    join_data = {}


async def assign_invite_roles(member: discord.Member, guild: discord.Guild):
    user_id = str(member.id)

    print(f"🔍 Checking roles for {member.display_name} (ID: {user_id})")

    if user_id not in invite_data:
        print(f"⚠️ No invite data found for {member.display_name}")
        return

    data = invite_data[user_id]
    valid_invites = data["total"] - data["left"] - data["fake"]
    print(
        f"📊 {member.display_name} has {valid_invites} valid invites (Total: {data['total']}, Left: {data['left']}, Fake: {data['fake']})"
    )

    highest_role = None
    highest_threshold = 0

    for threshold, role_name in sorted(REWARD_ROLES.items(), reverse=True):
        if valid_invites >= threshold:
            role = discord.utils.get(guild.roles, name=role_name)
            if role:
                highest_role = role
                highest_threshold = threshold
                print(
                    f"🎯 Highest role for {member.display_name}: {role_name} (threshold: {threshold})"
                )
                break

    all_reward_roles = [
        discord.utils.get(guild.roles, name=name)
        for name in REWARD_ROLES.values()
    ]
    all_reward_roles = [r for r in all_reward_roles if r is not None]
    print(f"📋 Found {len(all_reward_roles)} reward roles on server")

    if highest_role:
        if highest_role not in member.roles:
            try:
                await member.add_roles(
                    highest_role,
                    reason=f"Reached {highest_threshold} valid invites")
                print(
                    f"✅ Role '{highest_role.name}' given to {member.display_name} ({valid_invites} invites)"
                )
            except discord.Forbidden:
                print(
                    f"❌ Permission denied: cannot give '{highest_role.name}' to {member.display_name}"
                )
            except Exception as e:
                print(f"❌ Error giving '{highest_role.name}': {e}")
        else:
            print(
                f"ℹ️ {member.display_name} already has '{highest_role.name}'")

        for role in all_reward_roles:
            if role != highest_role and role in member.roles:
                try:
                    await member.remove_roles(role,
                                              reason="Lower role removed")
                    print(
                        f"🗑️ Role '{role.name}' removed from {member.display_name} (lower role)"
                    )
                except discord.Forbidden:
                    print(
                        f"❌ Permission denied: cannot remove '{role.name}' from {member.display_name}"
                    )
                except Exception as e:
                    print(f"❌ Error removing '{role.name}': {e}")
    else:
        print(
            f"⚠️ No role found for {member.display_name} with {valid_invites} invites"
        )


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")
    for guild in bot.guilds:
        try:
            guild_invites[guild.id] = await guild.invites()
        except:
            pass

    for inviter_id, data in invite_data.items():
        if "members" in data:
            for member_id, member_info in data["members"].items():
                member_join_times[member_id] = {
                    "inviter_id": inviter_id,
                    "joined_at":
                    datetime.fromisoformat(member_info["joined_at"])
                }

    try:
        await bot.tree.sync()
        print("Slash commands synced ✅")
    except:
        pass


@bot.event
async def on_message(message):
    if message.author.bot:
        return

    await bot.process_commands(message)


@bot.event
async def on_member_join(member):
    guild = member.guild
    invites_before = guild_invites.get(guild.id, [])
    invites_after = await guild.invites()

    inviter = None
    for new in invites_after:
        for old in invites_before:
            if old.code == new.code and new.uses > old.uses:
                inviter = new.inviter
                break

    guild_invites[guild.id] = invites_after

    if inviter:
        user_id = str(inviter.id)
        member_id = str(member.id)

        if user_id not in invite_data:
            invite_data[user_id] = {
                "total": 0,
                "left": 0,
                "fake": 0,
                "members": {}
            }

        invite_data[user_id]["total"] += 1
        invite_data[user_id]["members"][member_id] = {
            "joined_at": datetime.now().isoformat(),
            "username": str(member)
        }

        member_join_times[member_id] = {
            "inviter_id": user_id,
            "joined_at": datetime.now()
        }

        inviter_member = guild.get_member(inviter.id)
        if inviter_member:
            await assign_invite_roles(inviter_member, guild)

            # ---- Milestone announcement ----
            total_valid = invite_data[user_id]["total"] - invite_data[user_id][
                "left"] - invite_data[user_id]["fake"]
            for threshold, role_name in sorted(REWARD_ROLES.items()):
                if total_valid >= threshold:
                    role = discord.utils.get(guild.roles, name=role_name)
                    if role and role in inviter_member.roles:
                        announce_channel_id = announce_data.get(str(guild.id))
                        if announce_channel_id:
                            announce_channel = guild.get_channel(
                                announce_channel_id)
                            if announce_channel:
                                embed = discord.Embed(
                                    title="🎉 Milestone Achieved!",
                                    description=
                                    f"✨ {inviter_member.mention} has just reached **{role_name}**!",
                                    color=ROSE)
                                embed.add_field(name="💖 Total Valid Invites",
                                                value=f"**{total_valid}**",
                                                inline=True)
                                embed.set_thumbnail(
                                    url=inviter_member.display_avatar.url)
                                embed.set_footer(
                                    text=
                                    "Keep inviting to unlock more rewards! 🌸")
                                await announce_channel.send(embed=embed)

            # ---- New member join announcement ----
            join_channel_id = join_data.get(str(guild.id))
            if join_channel_id:
                join_channel = guild.get_channel(join_channel_id)
                if join_channel:
                    thresholds = sorted(REWARD_ROLES.keys())
                    next_threshold = None
                    for t in thresholds:
                        if total_valid < t:
                            next_threshold = t
                            break
                    next_text = f"🎯 **{next_threshold - total_valid}** more invites to reach **{REWARD_ROLES[next_threshold]}**!" if next_threshold else "🔥 **Highest rank achieved!**"

                    embed = discord.Embed(
                        title="👋 Welcome to the Server!",
                        description=
                        f"✨ {member.mention} was invited by {inviter_member.mention}!",
                        color=SOFT_PINK)
                    embed.add_field(name="💫 Total Invites",
                                    value=f"**{total_valid}**",
                                    inline=True)
                    embed.add_field(name="🚀 Next Milestone",
                                    value=next_text,
                                    inline=True)
                    embed.set_thumbnail(url=member.display_avatar.url)
                    embed.set_footer(
                        text="Thank you for inviting new members! 💖")
                    await join_channel.send(embed=embed)

        with open(INVITE_DATA_FILE, "w") as f:
            json.dump(invite_data, f, indent=4)


@bot.event
async def on_member_remove(member):
    member_id = str(member.id)
    if member_id in member_join_times:
        join_info = member_join_times[member_id]
        inviter_id = join_info["inviter_id"]
        joined_at = join_info["joined_at"]

        if inviter_id in invite_data:
            if datetime.now() - joined_at < timedelta(days=7):
                invite_data[inviter_id]["fake"] += 1
                print(
                    f"⚠️ Member {member} left within 7 days - marked as fake invite for inviter ID {inviter_id}"
                )
            else:
                invite_data[inviter_id]["left"] += 1
                print(
                    f"📤 Member {member} left - marked as left for inviter ID {inviter_id}"
                )

            if member_id in invite_data[inviter_id]["members"]:
                del invite_data[inviter_id]["members"][member_id]

            inviter_member = member.guild.get_member(int(inviter_id))
            if inviter_member:
                print(
                    f"🔄 Updating roles for inviter {inviter_member.display_name} after member left"
                )
                await assign_invite_roles(inviter_member, member.guild)

            with open(INVITE_DATA_FILE, "w") as f:
                json.dump(invite_data, f, indent=4)

        del member_join_times[member_id]


@bot.command()
async def invites(ctx, member: discord.Member | None = None):
    target = member if member else ctx.author
    user_id = str(target.id)

    if user_id not in invite_data:
        data = {"total": 0, "left": 0, "fake": 0}
    else:
        data = invite_data[user_id]

    total = data["total"]
    left = data["left"]
    fake = data["fake"]
    valid = total - left - fake

    embed = discord.Embed(
        title=f"✨ {target.display_name}'s Invitations",
        description=f"Here are the invitation statistics for {target.mention}",
        color=PINK)
    embed.add_field(name="💫 Total Invites", value=f"**{total}**", inline=True)
    embed.add_field(name="👋 Left Server", value=f"**{left}**", inline=True)
    embed.add_field(name="⚠️ Fake Invites", value=f"**{fake}**", inline=True)
    embed.add_field(name="🌟 Valid Invites", value=f"**{valid}**", inline=False)
    embed.set_thumbnail(url=target.display_avatar.url)
    embed.set_footer(text="Keep inviting to unlock new roles! 💖")

    await ctx.send(embed=embed)


@bot.command()
async def leaderboard(ctx):
    user_scores = sorted([(u, d["total"] - d["left"] - d["fake"])
                          for u, d in invite_data.items()],
                         key=lambda x: x[1],
                         reverse=True)

    embed = discord.Embed(title="🏆 Invitation Leaderboard",
                          description="Top inviters in this server! 💖",
                          color=ROSE)

    medals = ["🥇", "🥈", "🥉"]
    leaderboard_text = ""

    for i, (user_id, count) in enumerate(user_scores[:10], start=1):
        member = ctx.guild.get_member(int(user_id))
        if member:
            medal = medals[i - 1] if i <= 3 else f"**{i}.**"
            leaderboard_text += f"{medal} {member.display_name} — **{count}** valid invites\n"

    if leaderboard_text:
        embed.add_field(name="✨ Top Inviters",
                        value=leaderboard_text,
                        inline=False)
    else:
        embed.add_field(name="✨ Top Inviters",
                        value="No invitation data yet!",
                        inline=False)

    embed.set_footer(text="Invite more friends to climb the leaderboard! 🌸")
    await ctx.send(embed=embed)


@bot.command()
@commands.has_permissions(administrator=True)
async def sync(ctx):
    embed = discord.Embed(
        title="🔄 Syncing Roles...",
        description="Please wait while I update all invitation roles!",
        color=SOFT_PINK)
    msg = await ctx.send(embed=embed)

    synced_count = 0
    for user_id, data in invite_data.items():
        member = ctx.guild.get_member(int(user_id))
        if member:
            await assign_invite_roles(member, ctx.guild)
            synced_count += 1

    success_embed = discord.Embed(
        title="✅ Sync Complete!",
        description=
        f"Successfully synced roles for **{synced_count}** members!",
        color=PINK)
    success_embed.set_footer(text="All roles are now up to date! 💖")
    await msg.edit(embed=success_embed)


# ---- Set / Unset announcement channels ----
@bot.command(aliases=['set'])
@commands.has_permissions(administrator=True)
async def setannounce(ctx, channel: discord.TextChannel):
    announce_data[str(ctx.guild.id)] = channel.id
    with open(ANNOUNCE_FILE, "w") as f:
        json.dump(announce_data, f, indent=4)

    embed = discord.Embed(
        title="✅ Announcement Channel Set!",
        description=
        f"Milestone announcements will now be sent to {channel.mention}",
        color=PINK)
    await ctx.send(embed=embed)


@bot.command(aliases=['unset'])
@commands.has_permissions(administrator=True)
async def unsetannounce(ctx):
    if str(ctx.guild.id) in announce_data:
        del announce_data[str(ctx.guild.id)]
        with open(ANNOUNCE_FILE, "w") as f:
            json.dump(announce_data, f, indent=4)

        embed = discord.Embed(
            title="✅ Announcement Channel Removed",
            description="Milestone announcements have been disabled.",
            color=PINK)
        await ctx.send(embed=embed)
    else:
        embed = discord.Embed(
            title="❌ No Channel Set",
            description="There was no announcement channel configured.",
            color=LIGHT_PINK)
        await ctx.send(embed=embed)


@bot.command()
@commands.has_permissions(administrator=True)
async def setjoin(ctx, channel: discord.TextChannel):
    join_data[str(ctx.guild.id)] = channel.id
    with open(JOIN_FILE, "w") as f:
        json.dump(join_data, f, indent=4)

    embed = discord.Embed(
        title="✅ Welcome Channel Set!",
        description=
        f"New member announcements will now be sent to {channel.mention}",
        color=PINK)
    await ctx.send(embed=embed)


@bot.command()
@commands.has_permissions(administrator=True)
async def unsetjoin(ctx):
    if str(ctx.guild.id) in join_data:
        del join_data[str(ctx.guild.id)]
        with open(JOIN_FILE, "w") as f:
            json.dump(join_data, f, indent=4)

        embed = discord.Embed(
            title="✅ Welcome Channel Removed",
            description="New member announcements have been disabled.",
            color=PINK)
        await ctx.send(embed=embed)
    else:
        embed = discord.Embed(
            title="❌ No Channel Set",
            description="There was no welcome channel configured.",
            color=LIGHT_PINK)
        await ctx.send(embed=embed)


@bot.command()
@commands.has_permissions(administrator=True)
async def checkroles(ctx):
    embed = discord.Embed(title="🔍 Role Configuration Diagnostic",
                          description="Checking role setup and permissions...",
                          color=ROSE)

    missing_roles = []
    existing_roles = []

    for threshold, role_name in REWARD_ROLES.items():
        role = discord.utils.get(ctx.guild.roles, name=role_name)
        if role:
            existing_roles.append(
                f"✅ **{role_name}** (at {threshold} invites)")
        else:
            missing_roles.append(f"❌ **{role_name}** (at {threshold} invites)")

    if existing_roles:
        embed.add_field(name="💖 Found Roles",
                        value="\n".join(existing_roles),
                        inline=False)

    if missing_roles:
        embed.add_field(
            name="⚠️ Missing Roles",
            value="\n".join(missing_roles) +
            "\n\n**You need to create these roles on your Discord server!**",
            inline=False)

    bot_member = ctx.guild.get_member(bot.user.id) if bot.user else None
    if bot_member:
        bot_role = bot_member.top_role
        can_manage = ctx.guild.me.guild_permissions.manage_roles

        embed.add_field(
            name="🤖 Bot Permissions",
            value=f"✅ Manage Roles: {'Yes' if can_manage else '❌ No'}\n"
            f"📊 Highest Role: {bot_role.mention}",
            inline=False)

        if can_manage:
            lower_roles = []
            for threshold, role_name in REWARD_ROLES.items():
                role = discord.utils.get(ctx.guild.roles, name=role_name)
                if role and role.position >= bot_role.position:
                    lower_roles.append(
                        f"⚠️ **{role_name}** is above or equal to bot role")

            if lower_roles:
                embed.add_field(
                    name="⚠️ Hierarchy Issue",
                    value="\n".join(lower_roles) +
                    "\n\n**The bot's role must be higher than all invitation roles!**",
                    inline=False)

    if not missing_roles and existing_roles:
        embed.add_field(name="✅ Status",
                        value="All roles are configured correctly! 🌸",
                        inline=False)

    embed.set_footer(
        text="Make sure all roles exist and the bot has proper permissions! 💫")
    await ctx.send(embed=embed)


@bot.command()
async def details(ctx, member: discord.Member | None = None):
    target = member if member else ctx.author
    user_id = str(target.id)

    if user_id not in invite_data or "members" not in invite_data[user_id]:
        embed = discord.Embed(
            title=f"📋 {target.display_name}'s Invited Members",
            description=f"{target.mention} hasn't invited anyone yet.",
            color=PINK)
        await ctx.send(embed=embed)
        return

    members_invited = invite_data[user_id]["members"]

    if not members_invited:
        embed = discord.Embed(
            title=f"📋 {target.display_name}'s Invited Members",
            description=f"{target.mention} hasn't invited anyone yet.",
            color=PINK)
        await ctx.send(embed=embed)
        return

    embed = discord.Embed(
        title=f"📋 {target.display_name}'s Invited Members",
        description=f"List of members invited by {target.mention}",
        color=PINK)

    total = invite_data[user_id]["total"]
    left = invite_data[user_id]["left"]
    fake = invite_data[user_id]["fake"]
    valid = total - left - fake

    embed.add_field(
        name="📊 Summary",
        value=
        f"**Total:** {total} | **Valid:** {valid} | **Left:** {left} | **Fake:** {fake}",
        inline=False)

    members_list = []
    for member_id, member_info in list(members_invited.items())[:10]:
        username = member_info.get("username", "Unknown User")
        joined_at = member_info.get("joined_at", "Unknown Date")
        try:
            join_date = datetime.fromisoformat(joined_at)
            date_str = join_date.strftime("%d/%m/%Y %H:%M")
        except:
            date_str = "Unknown Date"

        members_list.append(f"• **{username}** - Joined: {date_str}")

    if members_list:
        embed.add_field(
            name=
            f"👥 Invited Members ({len(members_invited)} total, showing {min(10, len(members_list))})",
            value="\n".join(members_list),
            inline=False)

    embed.set_thumbnail(url=target.display_avatar.url)
    embed.set_footer(text="Keep inviting to grow your network! 💖")

    await ctx.send(embed=embed)


@bot.command()
async def help(ctx):
    embed = discord.Embed(title="✨ Bot Commands Help",
                          description="Here are all the available commands! 💖",
                          color=PINK)

    embed.add_field(
        name="👥 User Commands",
        value=("`m!invites` — View your invitation statistics\n"
               "`m!details [@user]` — See who you or another member invited\n"
               "`m!leaderboard` — See the top inviters\n"
               "`m!help` — Show this help message"),
        inline=False)

    embed.add_field(
        name="⚙️ Admin Commands",
        value=("`m!sync` — Sync all invitation roles\n"
               "`m!checkroles` — Check role configuration\n"
               "`m!set #channel` — Set milestone announcement channel\n"
               "`m!unset` — Remove announcement channel\n"
               "`m!setjoin #channel` — Set welcome channel\n"
               "`m!unsetjoin` — Remove welcome channel"),
        inline=False)

    embed.add_field(
        name="💫 Slash Commands",
        value=("`/invites` — View invitation stats\n"
               "`/details` — See who you or another member invited\n"
               "`/leaderboard` — See the leaderboard\n"
               "`/sync_roles` — Sync roles (Admin)\n"
               "`/checkroles` — Check configuration (Admin)\n"
               "`/setchannel` — Set announcement channel (Admin)\n"
               "`/unsetchannel` — Remove announcement channel (Admin)"),
        inline=False)

    embed.set_footer(
        text="Invite friends to earn roles and climb the leaderboard! 🌸")
    await ctx.send(embed=embed)


@bot.tree.command(name="invites",
                  description="View invitation statistics for a member")
async def slash_invites(interaction: discord.Interaction,
                        member: discord.Member | None = None):
    target = member if member else interaction.user
    user_id = str(target.id)

    if user_id not in invite_data:
        data = {"total": 0, "left": 0, "fake": 0}
    else:
        data = invite_data[user_id]

    total = data["total"]
    left = data["left"]
    fake = data["fake"]
    valid = total - left - fake

    embed = discord.Embed(
        title=f"✨ {target.display_name}'s Invitations",
        description=f"Here are the invitation statistics for {target.mention}",
        color=PINK)
    embed.add_field(name="💫 Total Invites", value=f"**{total}**", inline=True)
    embed.add_field(name="👋 Left Server", value=f"**{left}**", inline=True)
    embed.add_field(name="⚠️ Fake Invites", value=f"**{fake}**", inline=True)
    embed.add_field(name="🌟 Valid Invites", value=f"**{valid}**", inline=False)
    embed.set_thumbnail(url=target.display_avatar.url)
    embed.set_footer(text="Keep inviting to unlock new roles! 💖")

    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="leaderboard",
                  description="View the top inviters in this server")
async def slash_leaderboard(interaction: discord.Interaction):
    if not interaction.guild:
        await interaction.response.send_message(
            "❌ This command can only be used in a server!")
        return

    user_scores = sorted([(u, d["total"] - d["left"] - d["fake"])
                          for u, d in invite_data.items()],
                         key=lambda x: x[1],
                         reverse=True)

    embed = discord.Embed(title="🏆 Invitation Leaderboard",
                          description="Top inviters in this server! 💖",
                          color=ROSE)

    medals = ["🥇", "🥈", "🥉"]
    leaderboard_text = ""

    for i, (user_id, count) in enumerate(user_scores[:10], start=1):
        member = interaction.guild.get_member(int(user_id))
        if member:
            medal = medals[i - 1] if i <= 3 else f"**{i}.**"
            leaderboard_text += f"{medal} {member.display_name} — **{count}** valid invites\n"

    if leaderboard_text:
        embed.add_field(name="✨ Top Inviters",
                        value=leaderboard_text,
                        inline=False)
    else:
        embed.add_field(name="✨ Top Inviters",
                        value="No invitation data yet!",
                        inline=False)

    embed.set_footer(text="Invite more friends to climb the leaderboard! 🌸")
    await interaction.response.send_message(embed=embed)


@bot.tree.command(
    name="details",
    description="View the list of members invited by you or another member")
async def slash_details(interaction: discord.Interaction,
                        member: discord.Member | None = None):
    target = member if member else interaction.user
    user_id = str(target.id)

    if user_id not in invite_data or "members" not in invite_data[user_id]:
        embed = discord.Embed(
            title=f"📋 {target.display_name}'s Invited Members",
            description=f"{target.mention} hasn't invited anyone yet.",
            color=PINK)
        await interaction.response.send_message(embed=embed)
        return

    members_invited = invite_data[user_id]["members"]

    if not members_invited:
        embed = discord.Embed(
            title=f"📋 {target.display_name}'s Invited Members",
            description=f"{target.mention} hasn't invited anyone yet.",
            color=PINK)
        await interaction.response.send_message(embed=embed)
        return

    embed = discord.Embed(
        title=f"📋 {target.display_name}'s Invited Members",
        description=f"List of members invited by {target.mention}",
        color=PINK)

    total = invite_data[user_id]["total"]
    left = invite_data[user_id]["left"]
    fake = invite_data[user_id]["fake"]
    valid = total - left - fake

    embed.add_field(
        name="📊 Summary",
        value=
        f"**Total:** {total} | **Valid:** {valid} | **Left:** {left} | **Fake:** {fake}",
        inline=False)

    members_list = []
    for member_id, member_info in list(members_invited.items())[:10]:
        username = member_info.get("username", "Unknown User")
        joined_at = member_info.get("joined_at", "Unknown Date")
        try:
            join_date = datetime.fromisoformat(joined_at)
            date_str = join_date.strftime("%d/%m/%Y %H:%M")
        except:
            date_str = "Unknown Date"

        members_list.append(f"• **{username}** - Joined: {date_str}")

    if members_list:
        embed.add_field(
            name=
            f"👥 Invited Members ({len(members_invited)} total, showing {min(10, len(members_list))})",
            value="\n".join(members_list),
            inline=False)

    embed.set_thumbnail(url=target.display_avatar.url)
    embed.set_footer(text="Keep inviting to grow your network! 💖")

    await interaction.response.send_message(embed=embed)


@bot.tree.command(
    name="sync_roles",
    description="Sync all invitation roles for members (Admin only)")
@app_commands.default_permissions(administrator=True)
async def sync_roles(interaction: discord.Interaction):
    if not interaction.guild:
        await interaction.response.send_message(
            "❌ This command can only be used in a server!")
        return

    await interaction.response.defer()

    synced_count = 0
    for user_id, data in invite_data.items():
        member = interaction.guild.get_member(int(user_id))
        if member:
            await assign_invite_roles(member, interaction.guild)
            synced_count += 1

    embed = discord.Embed(
        title="✅ Sync Complete!",
        description=
        f"Successfully synced roles for **{synced_count}** members!",
        color=PINK)
    embed.set_footer(text="All roles are now up to date! 💖")
    await interaction.followup.send(embed=embed)


@bot.tree.command(
    name="setchannel",
    description="Set the channel for milestone announcements (Admin only)")
@app_commands.default_permissions(administrator=True)
async def setchannel(interaction: discord.Interaction,
                     channel: discord.TextChannel):
    if not interaction.guild:
        await interaction.response.send_message(
            "❌ This command can only be used in a server!")
        return

    announce_data[str(interaction.guild.id)] = channel.id
    with open(ANNOUNCE_FILE, "w") as f:
        json.dump(announce_data, f, indent=4)

    embed = discord.Embed(
        title="✅ Announcement Channel Set!",
        description=
        f"Milestone announcements will now be sent to {channel.mention}",
        color=PINK)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="unsetchannel",
                  description="Remove the announcement channel (Admin only)")
@app_commands.default_permissions(administrator=True)
async def unsetchannel(interaction: discord.Interaction):
    if not interaction.guild:
        await interaction.response.send_message(
            "❌ This command can only be used in a server!")
        return

    if str(interaction.guild.id) in announce_data:
        del announce_data[str(interaction.guild.id)]
        with open(ANNOUNCE_FILE, "w") as f:
            json.dump(announce_data, f, indent=4)

        embed = discord.Embed(
            title="✅ Announcement Channel Removed",
            description="Milestone announcements have been disabled.",
            color=PINK)
        await interaction.response.send_message(embed=embed)
    else:
        embed = discord.Embed(
            title="❌ No Channel Set",
            description="There was no announcement channel configured.",
            color=LIGHT_PINK)
        await interaction.response.send_message(embed=embed)


@bot.tree.command(
    name="checkroles",
    description=
    "Check if all invitation roles are configured properly (Admin only)")
@app_commands.default_permissions(administrator=True)
async def slash_checkroles(interaction: discord.Interaction):
    if not interaction.guild:
        await interaction.response.send_message(
            "❌ This command can only be used in a server!")
        return

    embed = discord.Embed(title="🔍 Role Configuration Diagnostic",
                          description="Checking role setup and permissions...",
                          color=ROSE)

    missing_roles = []
    existing_roles = []

    for threshold, role_name in REWARD_ROLES.items():
        role = discord.utils.get(interaction.guild.roles, name=role_name)
        if role:
            existing_roles.append(
                f"✅ **{role_name}** (at {threshold} invites)")
        else:
            missing_roles.append(f"❌ **{role_name}** (at {threshold} invites)")

    if existing_roles:
        embed.add_field(name="💖 Found Roles",
                        value="\n".join(existing_roles),
                        inline=False)

    if missing_roles:
        embed.add_field(
            name="⚠️ Missing Roles",
            value="\n".join(missing_roles) +
            "\n\n**You need to create these roles on your Discord server!**",
            inline=False)

    bot_member = interaction.guild.get_member(
        bot.user.id) if bot.user else None
    if bot_member:
        bot_role = bot_member.top_role
        can_manage = interaction.guild.me.guild_permissions.manage_roles

        embed.add_field(
            name="🤖 Bot Permissions",
            value=f"✅ Manage Roles: {'Yes' if can_manage else '❌ No'}\n"
            f"📊 Highest Role: {bot_role.mention}",
            inline=False)

        if can_manage:
            lower_roles = []
            for threshold, role_name in REWARD_ROLES.items():
                role = discord.utils.get(interaction.guild.roles,
                                         name=role_name)
                if role and role.position >= bot_role.position:
                    lower_roles.append(
                        f"⚠️ **{role_name}** is above or equal to bot role")

            if lower_roles:
                embed.add_field(
                    name="⚠️ Hierarchy Issue",
                    value="\n".join(lower_roles) +
                    "\n\n**The bot's role must be higher than all invitation roles!**",
                    inline=False)

    if not missing_roles and existing_roles:
        embed.add_field(name="✅ Status",
                        value="All roles are configured correctly! 🌸",
                        inline=False)

    embed.set_footer(
        text="Make sure all roles exist and the bot has proper permissions! 💫")
    await interaction.response.send_message(embed=embed)


token = os.getenv("DISCORD_TOKEN")
if not token:
    print("❌ ERROR: DISCORD_TOKEN is not set in environment variables!")
    print("Please add your Discord bot token to the Secrets.")
    exit(1)

if not token.strip():
    print("❌ ERROR: DISCORD_TOKEN is empty!")
    print("Please add a valid Discord bot token to the Secrets.")
    exit(1)

print("✅ Discord token found, starting bot...")
keep_alive()
bot.run(token)