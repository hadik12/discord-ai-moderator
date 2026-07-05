import asyncio
from collections import defaultdict
from datetime import date

import discord
from discord import app_commands
from discord.ext import commands

import config
import moderator

CATEGORY_COLORS = {
    "spam": 0xE67E22, "toxicity": 0xE74C3C, "advertising": 0x9B59B6, "nsfw": 0xC0392B,
}


class Stats:
    def __init__(self):
        self.day = date.today()
        self.counts = defaultdict(int)

    def bump(self, key: str):
        if date.today() != self.day:
            self.day, self.counts = date.today(), defaultdict(int)
        self.counts[key] += 1


class ReviewView(discord.ui.View):
    def __init__(self, message: discord.Message, stats: Stats):
        super().__init__(timeout=None)
        self.message = message
        self.stats = stats

    @discord.ui.button(label="Approve", style=discord.ButtonStyle.success)
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stats.bump("approved_by_mod")
        await self._finish(interaction, f"✅ Approved by {interaction.user.mention} — message kept.")

    @discord.ui.button(label="Remove", style=discord.ButtonStyle.danger)
    async def remove(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            await self.message.delete()
        except discord.HTTPException:
            pass
        self.stats.bump("removed_by_mod")
        await self._finish(interaction, f"🗑️ Removed by {interaction.user.mention}.")

    async def _finish(self, interaction: discord.Interaction, note: str):
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(content=note, view=self)


class ModeratorBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)
        self.mod = moderator.RotatingClient(config.api_keys())
        self.stats = Stats()

    async def setup_hook(self):
        await self.tree.sync()

    async def on_ready(self):
        print(f"Logged in as {self.user} — moderating with {self.mod.key_count} key(s).")

    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.content:
            return
        self.stats.bump("checked")
        if moderator.prefilter_allow(message.content):
            self.stats.bump("allowed")
            return
        try:
            result = await asyncio.to_thread(self.mod.classify, message.content)
        except moderator.QuotaExhaustedError:
            return
        action = moderator.decide(result)
        preview = message.content.replace("\n", " ")[:60]
        print(f"[{action}] {message.author} — {result.category} {result.confidence:.2f} | {preview}")
        if action == "auto_remove":
            await self._auto_remove(message, result)
        elif action == "manual_review":
            await self._flag_for_review(message, result)
        else:
            self.stats.bump("allowed")

    async def _auto_remove(self, message: discord.Message, result):
        self.stats.bump("auto_removed")
        try:
            await message.delete()
        except discord.HTTPException:
            pass
        try:
            await message.author.send(
                f"Your message in **{message.guild.name}** was removed by automatic moderation "
                f"(**{result.category}**). {result.reason}\nIf you think this was a mistake, "
                f"contact a moderator.")
        except discord.HTTPException:
            pass

    async def _flag_for_review(self, message: discord.Message, result):
        self.stats.bump("flagged_for_review")
        embed = discord.Embed(
            title=f"⚠️ Needs review — possible {result.category}",
            description=message.content[:1000],
            color=CATEGORY_COLORS.get(result.category, 0x95A5A6))
        embed.add_field(name="Author", value=message.author.mention)
        embed.add_field(name="Confidence", value=f"{result.confidence:.2f}")
        embed.add_field(name="Channel", value=message.channel.mention)
        embed.add_field(name="Why", value=result.reason, inline=False)
        target = self.get_channel(config.MOD_LOG_CHANNEL_ID) if config.MOD_LOG_CHANNEL_ID else message.channel
        await target.send(embed=embed, view=ReviewView(message, self.stats))


bot = ModeratorBot()


@bot.tree.command(name="moderation-stats", description="Show today's moderation statistics")
async def moderation_stats(interaction: discord.Interaction):
    c = bot.stats.counts
    embed = discord.Embed(title="🛡️ Moderation stats — today", color=0x3498DB)
    embed.add_field(name="Messages checked", value=c["checked"])
    embed.add_field(name="Auto-removed", value=c["auto_removed"])
    embed.add_field(name="Flagged for review", value=c["flagged_for_review"])
    embed.add_field(name="Approved by mods", value=c["approved_by_mod"])
    embed.add_field(name="Removed by mods", value=c["removed_by_mod"])
    embed.add_field(name="Allowed", value=c["allowed"])
    await interaction.response.send_message(embed=embed, ephemeral=True)


def main():
    if not config.DISCORD_TOKEN:
        raise SystemExit("DISCORD_BOT_TOKEN is not set in .env")
    bot.run(config.DISCORD_TOKEN)


if __name__ == "__main__":
    main()
