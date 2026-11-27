<div align="center">

# 🛡️ VEGA Impersonation Guard Bot

**A Pyrogram-based Telegram bot that compares registered account fingerprints with group members and alerts administrators about potentially impersonating accounts.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Pyrogram](https://img.shields.io/badge/Framework-Pyrogram-2CA5E0?style=for-the-badge)](https://docs.pyrogram.org/)
[![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Telegram](https://img.shields.io/badge/Platform-Telegram-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://telegram.org/)

**VEGA & Logic** · By [@TopVeGa](https://t.me/TopVeGa)

</div>

## Overview

VEGA Impersonation Guard is a Telegram bot written in Python with Pyrogram. It lets users register an account as an identity reference (a fingerprint), then compares that reference with members in groups where the bot is present and has sufficient access.

The comparison uses profile name, username, bio, and a profile-photo file identifier hash. When a match reaches the configured similarity threshold, the bot sends an alert containing the suspected account, the registered reference account, and the individual and combined similarity scores.

The project is implemented in the single source file `bot.py` and uses SQLite for persistent records.

## Features

### Identity fingerprint registration
- Register an account using its Telegram username or numeric user ID.
- Register an account by forwarding a message from that account when Telegram exposes the sender.
- Store the account's first name, last name, username, bio, profile-photo file identifier hash, and registration timestamp.
- Prevent duplicate fingerprints for the same owner and account.
- View and delete fingerprints registered by the current user.
- Allow the developer to add, list, and remove reference fingerprints for moderation checks.

### Similarity analysis
- Compare display names using normalized text similarity.
- Compare usernames and bios using `SequenceMatcher`.
- Compare the stored profile-photo identifier hash when available.
- Calculate a weighted overall similarity score.
- Configure a per-user alert threshold through the inline menu.
- Display the overall score and the name, username, bio, and photo comparison scores in alerts.

**Important:** Similarity scores are automated indicators, not proof of impersonation. Similar names, shared profile details, changed usernames, and Telegram profile-photo identifiers can produce false positives or missed matches. Review alerts manually before taking action.

### Group scanning
- Automatically record groups where the bot receives messages or is added.
- Load group members into an in-memory cache when possible.
- Track member join and leave events for the cache.
- Scan the current group with the Arabic command `فحص` (available to group administrators).
- Search across registered groups for the current user's saved fingerprint.
- Search across registered groups for another Telegram account supplied by username, ID, or forwarded message.
- Send matching alerts to the fingerprint owner and, when applicable, to the group.
- Require the bot to have suitable group permissions to retrieve member information.

### Group moderation commands

The source includes administrator-checked commands for restricting, unrestricting, muting, unmuting, banning, and unbanning members.

| Command | Description |
|---|---|
| `تقيد` | Restrict a replied-to member or a member identified by username/ID |
| `الغاء تقيد` / `الغاء التقيد` | Remove the restriction |
| `المقيدين` | List members restricted through this bot process |
| `مسح المقيدين` | Attempt to remove restrictions from the listed members |
| `كتم` | Add a member to the bot's muted-message list |
| `الغاء كتم` / `الغاء الكتم` | Remove a member from the muted-message list |
| `المكتومين` | List members muted through this bot process |
| `مسح المكتومين` | Clear the muted list |
| `حظر` | Ban a replied-to member or a member identified by username/ID |
| `الغاء حظر` / `الغاء الحظر` | Unban a member |
| `المحظورين` | List members banned through this bot process |
| `مسح المحظورين` | Attempt to unban the listed members |

The bot checks that the command sender is a group administrator. The bot itself must also have the relevant Telegram administrator permissions for moderation actions.

### Developer panel
- Export the registered bot-user list as a TXT file.
- Import user IDs from a TXT file.
- Broadcast a message to registered users.
- Forward a message to registered users.
- Export and import registered group IDs.
- Broadcast or forward messages to registered groups.
- Enable or disable private-message forwarding to the developer.
- Block and unblock users from using the bot.
- List users blocked from the bot.
- Add, list, and remove reference fingerprints used for impersonation checks.

### User contact
- Forward private messages to the developer when contact forwarding is enabled.
- Allow the developer to reply to a forwarded message to send a response to the originating user.

## Project structure

```text
VEGA-Impersonation-Guard/
├── bot.py       # Pyrogram client, database, menus, fingerprint matching,
│                # group scanning, developer tools, and moderation handlers
└── data.sqlite3 # Created automatically at startup for persistent records
```

## Technology stack

- **Python** — application runtime.
- **Pyrogram** — Telegram client and update handlers.
- **SQLite** — persistent storage for fingerprints, thresholds, alerts, group records, user records, and bot-level bans.
- **python-dotenv** — loads environment variables from a `.env` file.
- **difflib** — text similarity calculations.
- **hashlib** — creates a hash from the Telegram profile-photo file identifier.
- **asyncio** — asynchronous tasks, including group-member cache loading.

## Requirements

- Python 3.10 or newer.
- A Telegram bot token from [@BotFather](https://t.me/BotFather).
- Telegram API ID and API hash from [my.telegram.org](https://my.telegram.org/).
- Pyrogram and python-dotenv.

Install the dependencies:

```bash
pip install pyrogram python-dotenv
```

Optionally install `TgCrypto` for faster cryptographic operations:

```bash
pip install tgcrypto
```

## Configuration

The source loads environment variables through `python-dotenv`.

| Variable | Purpose |
|---|---|
| `API_ID` | Telegram application API ID |
| `API_HASH` | Telegram application API hash |
| `BOT_TOKEN` | Telegram bot token |
| `SIMILARITY_THRESHOLD` | Default overall similarity threshold; defaults to `60` |
| `DATABASE_PATH` | SQLite database path; defaults to `data.sqlite3` |

The developer ID is configured directly in `OWNER_ID` inside `bot.py`. Replace it with the numeric Telegram user ID authorized to access the developer panel.

Example `.env` file:

```env
API_ID=YOUR_API_ID
API_HASH=YOUR_API_HASH
BOT_TOKEN=YOUR_BOT_TOKEN
SIMILARITY_THRESHOLD=60
DATABASE_PATH=data.sqlite3
```

**Credential security:** The supplied source file contains values in the configuration defaults, including a bot token and API hash. Treat any real values in the supplied file as exposed. Revoke the bot token through BotFather, rotate any exposed credentials, and use private environment variables. Do not publish credentials or commit a populated `.env` file.

## Installation and startup

1. Place `bot.py` in a project directory.
2. Install Python and the dependencies listed above.
3. Create a `.env` file with your own Telegram credentials.
4. Update `OWNER_ID` in `bot.py` to the authorized developer's numeric Telegram ID.
5. Start the bot:

   ```bash
   python3 bot.py
   ```

The application initializes the SQLite database automatically and starts the Pyrogram client.

## Database

The SQLite database contains the following tables:

| Table | Purpose |
|---|---|
| `originals` | Registered reference accounts and their profile fingerprints |
| `settings` | Per-owner similarity threshold |
| `alerts` | Detected-match alert history |
| `bot_chats` | Groups recorded by the bot |
| `backup_users` | Users available for developer export and broadcasts |
| `bot_bans` | Users blocked from using the bot |

The database is created at the path configured by `DATABASE_PATH`.

## Important implementation notes

- **Photo comparison:** The code hashes the Telegram profile-photo `file_id`; it does not download and compare the actual image pixels. Telegram may assign different file identifiers to visually identical photos, so this is only a limited signal.
- **In-memory moderation lists:** The restricted, muted, and group-banned member lists are held in Python dictionaries and are not restored from SQLite after a restart. Telegram's actual group permissions or bans may persist independently.
- **Member scanning:** Complete scanning depends on the bot being able to retrieve group members. Add the bot to the relevant groups and grant the permissions required by Telegram.
- **Cache behavior:** Group member caches are in memory and may need to be rebuilt after a restart.
- **Thresholds:** A higher threshold reduces the number of alerts but may miss lookalike accounts; a lower threshold may increase false positives.
- **Developer panel:** Developer callbacks are protected by the configured `OWNER_ID`. Review this value before deployment.
- **Broadcasting:** Use broadcasts only for users and groups that have agreed to receive messages. Telegram rate limits and chat permissions apply.
- **Moderation:** Restrict, mute, ban, and unban actions should be used only by authorized group administrators and in accordance with group rules and Telegram policies.

## Responsible use and privacy

The bot stores Telegram account identifiers and profile information for comparison and moderation purposes. Inform users about the data collected, protect the SQLite database and backups, and retain only information needed for the bot's stated purpose.

Similarity alerts should be treated as leads for human review, not definitive identity judgments. Do not publicly accuse or penalize a person based solely on an automated score.

Use the bot only in groups where its presence and moderation role are authorized. Respect Telegram's terms, user privacy, and applicable laws.

## Credits

**VEGA & Logic**  
Developer: [@TopVeGa](https://t.me/TopVeGa)

Pyrogram and other third-party components remain the property of their respective owners. Review their licenses before redistribution.

---

<!-- ═══════════════════════════════════════════════════════════════════════ -->
<!--                       Copyright | Footer                              -->
<!-- ═══════════════════════════════════════════════════════════════════════ -->
<div align="center">
  <img src="https://capsule-render.vercel.app/api?type=rect&color=0:3B82F6,100:0F172A&height=4&width=40%&section=header" />
  <br><br>
  <p style="color: #9CA3AF; font-size: 14px;">
    <b style="color: #3B82F6;">Brand:</b> VEGA &amp; Logic &nbsp;|&nbsp;
    <b style="color: #3B82F6;">Copyright:</b> © 2015 - 2025
  </p>
  <p style="color: #6B7280; font-size: 12px;">
  </p>
</div>
<br>
<!-- Smooth Gradient Footer Background -->
<img src="https://capsule-render.vercel.app/api?type=waving&color=0:3B82F6,50:1E3A8A,100:0F172A&height=120&section=footer" width="100%" />
