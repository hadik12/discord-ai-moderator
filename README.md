# discord ai content moderator

a discord bot that reads messages, classifies them with gemini, and moderates in two tiers - confident violations get removed automatically, borderline ones go to a human with approve/remove buttons instead of an auto-ban, that human-in-the-loop tier is the point, it keeps the ai's mistakes from turning into wrongful bans

## the problem

manual moderation can't keep up with a busy server, and keyword filters are both easy to bypass ("f r e e n i t r o") and full of false positives (flagging "this game is sick"), a pure-ai auto-ban bot just swaps one problem for another because the model is occasionally wrong and an automatic ban on a false positive is a great way to lose members

## what it does

- each message is classified by gemini into normal / spam / toxicity / advertising / nsfw with a confidence and a short reason
- two-tier action on that confidence
  - high (>= 0.85) removes the message and dms the author why
  - medium (0.5-0.85) does not delete, it posts to a mod channel with approve / remove buttons so a human decides
  - normal / low is left alone
- a fast local pre-filter lets trivial messages ("gg", "thanks") skip the model entirely
- key rotation, give it several free gemini keys and it moves to the next when one hits its daily cap, so a live bot keeps moderating
- `/moderation-stats` reports the day's counts

## result

verified live end to end in a real discord server, blatant spam and abuse got auto-removed with a dm, and a borderline insult ("you're kinda dumb lol", confidence 0.70) got routed to a human with buttons instead of an auto-punish, which is the whole safeguard
<img width="1469" height="875" alt="screen1" src="https://github.com/user-attachments/assets/5b10db6f-ad74-415d-91e6-3c30d6f4fb86" />
<img width="1058" height="516" alt="screen2" src="https://github.com/user-attachments/assets/9a1645b9-4230-4701-b129-7ca74755e033" />

  
## setup

1. make a bot at the discord developer portal and enable the message content intent
2. invite it with manage messages + send messages
3. configure the env and run

```
pip install -r requirements.txt
cp .env.example .env
#  DISCORD_BOT_TOKEN=...            your bot token
#  GEMINI_API_KEYS=key1,key2,...    one or more free keys from https://ai.google.dev
#  MOD_LOG_CHANNEL_ID=...           optional, channel for the review queue
python bot.py
```

with the bot running, post a normal message (nothing happens), an obvious spam/ad or clear insult (deleted + dm), and a borderline message (stays, appears in the mod channel with buttons)

## files

```
bot.py         discord wiring, on_message, two-tier actions, buttons, /moderation-stats
moderator.py   the brain, key-rotating gemini client, classification, decision logic
config.py      env config, keys, token, thresholds
```
