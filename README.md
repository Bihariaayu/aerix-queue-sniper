# Aerix Quea — Multi-User Queue Joiner Discord Bot

A multi-user Discord Bot & Gateway Sniper built specifically for Minecraft Tier Testing waitlists/queues (Sword PvP, SMP PvP, Diamond SMP, etc.).

Anyone can invite the bot and link their account to auto-join queues!

---

## User Guide & Documentation Layout

All bot documentation matches the unified Aerix terminal specification:

```text
AERIX QUEUE · ᴜsᴇʀ ɢᴜɪᴅᴇ
┌── sʏsᴛᴇᴍ ᴅᴏᴄᴜᴍᴇɴᴛᴀᴛɪᴏɴ ────────────────────┐
│ AERIX QUEUE AUTOMATION PLATFORM             │
└─────────────────────────────────────────────┘

ᴍᴇᴛʜᴏᴅ 1 · ɴᴇᴛᴡᴏʀᴋ ᴛᴀʙ (ʀᴇᴄᴏᴍᴍᴇɴᴅᴇᴅ · 100% ʀᴇʟɪᴀʙʟᴇ)
1. Press Ctrl + Shift + I (or Cmd + Option + I) to open Developer Tools.
2. Click the Network tab at the top.
3. In the filter box, type /api or messages.
4. Click any channel in Discord (or press Ctrl + R to refresh).
5. Click on any request (e.g. messages, science, @me).
6. Under Headers → Request Headers, copy the Authorization value.

ᴍᴇᴛʜᴏᴅ 2 · ᴄᴏɴsᴏʟᴇ ʀᴜɴᴛɪᴍᴇ
1. Open the Console tab in Developer Tools.
2. Paste and execute:
window.webpackChunkdiscord_app.push([[Symbol()],{},e=>{for(let c in e.c){let x=e.c[c]?.exports;if(x?.default?.getToken){console.log(x.default.getToken());return;}if(x?.getToken){console.log(x.getToken());return;}}}]);

ᴄᴏᴍᴍᴀɴᴅ ʀᴇғᴇʀᴇɴᴄᴇ
◈ /link · q?link ──────── Associate account credentials
◈ /unlink · q?unlink ──── Remove associated credentials
◈ /auto · q?auto ──────── Toggle auto-pilot queue execution
◈ /start · q?start [all] ─ Initialize queue execution
◈ /status · q?status ──── Inspect active session & queues
◈ /stop · q?stop [all] ── Terminate active session
◈ /select · q?select ──── Select target server waitlists
◈ /ign · q?ign <name> ── Update Minecraft in-game name
◈ /panel · q?panel ────── Deploy interactive control panel
◈ /queues · q?queues ──── List all monitored waitlists
◈ /invites · q?invites ── Server invites & join links
◈ q?setchannel [#ch] ─── (Admin) Restrict commands to channel
◈ q?clearchannel ─────── (Admin) Remove channel restriction
◈ /help · q?help ──────── Display documentation

sᴇᴄᴜʀɪᴛʏ ᴀʀᴄʜɪᴛᴇᴄᴛᴜʀᴇ
Account credentials are transmitted exclusively via private Discord modals and retained securely on the local daemon for automated dispatch.
AERIX QUEUE INFRASTRUCTURE · REFERENCE MANUAL
```

---

## Key Features

- **Terminal Console Aesthetic**: Designed with clean ASCII box-drawing borders, small-caps headers, and zero unicode emojis.
- **In-Embed Action Buttons**:
  - Row 0: `[ START ]`, `[ PAUSE ]`, `[ TARGETS ]`, `[ GUIDE ]`
  - Row 1: `[ TELEMETRY ]`, `[ REGISTER ]`, `[ TERMINATE ]`
- **Multi-User Account Linking**: Any user can link their Discord token and Minecraft IGN securely via Discord Modals.
- **Server Membership Verification & Official Invites (16 Queues Monitored Across 2 Networks)**:
  - Automatically verifies whether a linked user account has joined each monitored queue server.
  - If a user hasn't joined a target server, the bot alerts them with a customized warning and official 1-click invite buttons:
    - **MCTiers Network (9 Queues)**:
      - **Pot PvP**: `https://discord.gg/diamondpot` (Guild: `1317974023384334426`, `#waitlist-as-au` `1317974027922309133`)
      - **Mace PvP**: `https://discord.gg/mctiers` (Guild: `1187058381849112606`, `#as-au-waitlist` `1306853800547581963`)
      - **Sword PvP**: `https://discord.gg/swordtiers` (Guild: `1317975081976332338`, `#waitlist-as-au` `1317975085470187623`)
      - **SMP PvP**: `https://discord.gg/smptiers` (Guild: `1224245679749206050`, `#waitlist-as-au` `1224245683335462969`)
      - **UHC**: `https://discord.gg/XEJCMPJnNE` (Guild: `1316948661384646767`, `#waitlist-as-au` `1316948663095791623`)
      - **CPvP**: `https://discord.gg/cpvp` (Guild: `898743810207653919`, `#waitlist-as-au` `966229930708971580`)
      - **NPot**: `https://discord.gg/jf5xt84yXS` (Guild: `1317971630886227998`, `#waitlist-as-au` `1317971632484126791`)
      - **Axe & Shield**: `https://discord.gg/gcFsS69jbJ` (Guild: `1317974470132240424`, `#waitlist-as-au` `1317974473617707094`)
      - **Spear PvP**: `https://discord.gg/spearpvp` (Guild: `1561452195860185320`, `#waitlist-as-au` `1561455837698990110`)
    - **PvPTiers Network (7 Queues)**:
      - **Sword PvP**: `https://discord.gg/tiers` (Guild: `513709294844117013`, `#waitlist-as-oc` `984399701904347197`)
      - **SMP PvP**: `https://discord.gg/smppvp` (Guild: `981948043903533176`, `#waitlist-as-oc` `1059958212687839382`)
      - **Diamond SMP**: `https://discord.gg/diasmp` (Guild: `1257127206790889552`, `#as-au-waitlist` `1306861190030299136`)
      - **Mace PvP**: `https://discord.gg/macepvp` (Guild: `1345939343448997908`, `#waitlist-as-oc` `1395704405977862144`)
      - **Axe & Shield**: `https://discord.gg/axe` (Guild: `896903597709754398`, `#waitlist-as-oc` `1060546468580184114`)
      - **NPot**: `https://discord.gg/neth` (Guild: `875309328607899658`, `#waitlist-as-oc` `1005941425793400863`)
      - **CPvP**: `https://discord.gg/crystaltl` (Guild: `1333178700883034269`, `#waitlist-as-oc` `1333182374271254568`)
- **Prefix `q?` & Slash Commands**: Full support for both `q?` prefix commands and native Discord `/` slash commands.
- **Dedicated Command Channel Restriction**: Server administrators can designate a specific channel using `q?setchannel` or `/setchannel` where bot commands will work.
- **Sub-50ms Gateway Button Sniper**: Directly hooks into Discord Gateway WebSocket with pre-warmed HTTP keep-alive connection pooling.
- **Parallel Multi-Account Sniping**: When a queue opens, all registered accounts snipe simultaneously within milliseconds.
- **Session-Aware (Auto-Stop & Auto-Start)**:
  - Once a user enters the queue, it **stops clicking** for that user (no repeated clicking).
  - When the queue closes and opens again, it **instantly re-arms and snipes** for everyone!
- **Auto-Modal Submission**: Automatically fills in each user's specific Minecraft In-Game Name (`minecraft_ign`) if the queue bot asks for it.
- **Instant DM Alerts**: Sends a private Discord DM to each user the moment their account enters a queue.
- **Interactive Control Panel**: Run `q?panel` or `/panel` to post a button panel in your server for easy 1-click account linking!

---

## Discord Bot Commands

### Default Prefix: `q?` (also supports `/` slash commands)

| Command | Type | Description |
| :--- | :--- | :--- |
| `q?help` / `/help` | General | Show the complete user guide and command reference. |
| `q?start` / `/start` | General | Start or resume queue auto-joining for your account (or all accounts for Admin). |
| `q?stop` / `/stop` | General | Stop or pause queue auto-joining for your account (or all accounts for Admin). |
| `q?auto` / `/auto` | General | Toggle auto-pilot execution on/off with one command. |
| `q?select` / `/select` | General | Choose which server queues to join (`all`, `mctiers`, `pvptiers`, or individual queues: `spear`, `pot`, `mace`, `sword`, `smp`, `uhc`, `cpvp`, `npot`, `axe`, `pvp_sword`, `pvp_smp`, `diamond`, `pvp_mace`, `pvp_axe`, `pvp_npot`, `pvp_cpvp`) or interactive dropdown menu. |
| `q?panel` / `/panel` | General | Post interactive embed panel with buttons (`[ START ]`, `[ PAUSE ]`, `[ TARGETS ]`, `[ GUIDE ]`, etc.). |
| `q?link` / `/link` | General | Open a private modal to securely link your Discord Token & Minecraft IGN. |
| `q?status` / `/status` | General | View your linked account, IGN, and real-time state of all monitored queues. |
| `q?ign <new_ign>` / `/ign` | General | Update your Minecraft IGN anytime directly from Discord. |
| `q?unlink` / `/unlink` | General | Unlink your account from the auto-joiner. |
| `q?queues` / `/queues` | General | View all monitored tier testing queue channels. |
| `q?invites` / `/invites` | General | View official server invites & join links for all monitored queues. |
| `q?setchannel [#ch]` / `/setchannel` | Admin | Set the dedicated channel where bot commands work. |
| `q?clearchannel` / `/clearchannel` | Admin | Clear channel restriction so commands can be used in any channel. |
| `q?users` | Owner | View total linked users and sniped stats. |
| `q?addqueue` | Owner | Add a new server queue to monitor (`q?addqueue <guild_id> <channel_id> <name>`). |
| `q?removequeue` | Owner | Remove a queue channel from monitoring. |

---

## Open Source Setup & Deployment Guide

### 1. Prerequisites
- Linux, macOS, or Windows
- Python 3.10 or higher
- Git

### 2. Create Your Discord Bot
1. Navigate to the Discord Developer Portal at `https://discord.com/developers/applications`
2. Click **New Application** and enter a name (e.g. `Aerix Quea`).
3. Under the **Bot** tab:
   - Click **Reset Token** to copy your **Bot Token**.
   - Under **Privileged Gateway Intents**, enable:
     - **Message Content Intent**
     - **Server Members Intent**
4. Under the **OAuth2 -> URL Generator** tab:
   - Select Scopes: `bot`, `applications.commands`
   - Select Bot Permissions: `Send Messages`, `Embed Links`, `Read Message History`, `Use Slash Commands`, `Attach Files`
5. Open the generated URL in your browser to invite the bot to your Discord server.

### 3. Installation
Clone the repository and install the dependencies:
```bash
git clone https://github.com/Bihariaayu/aerix-queue-sniper.git
cd aerix-queue-sniper
pip install -r requirements.txt
```

### 4. Configuration
Create your local configuration by copying the example template:
```bash
cp config.example.json config.json
```
Edit `config.json` and insert your credentials:
- `bot_token`: Your Discord Bot Token from Step 2.
- `client_id`: Your Discord Application Client ID.
- `owner_id`: Your Discord User ID.
- `prefix`: Default prefix (default: `q?`).

All 16 tier queues (9 MCTiers + 7 PvPTiers) are pre-configured in `config.example.json`.

### 5. Running the Bot
Launch the bot directly:
```bash
python3 main.py
```
Or use the startup script:
```bash
chmod +x run.sh
./run.sh
```

### 6. Linux 24/7 Background Service (systemd)
To keep the sniper running continuously on a Linux server or VPS:
```bash
sudo tee /etc/systemd/system/quea-joiner-bot.service > /dev/null << 'EOF'
[Unit]
Description=Aerix Queue Joiner Discord Bot
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/root/quea-joiner-bot
ExecStart=/usr/bin/python3 -u /root/quea-joiner-bot/main.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable quea-joiner-bot.service
sudo systemctl start quea-joiner-bot.service
```

Check service status anytime:
```bash
sudo systemctl status quea-joiner-bot.service
tail -f bot.log
```

---

## Security & Architecture

- **Zero-Exposure Credential Storage**: Account tokens provided by users through ephemeral Discord modals are kept locally in `users.json` on your host and never broadcasted to chat or third parties.
- **Git Protection**: `.gitignore` strictly excludes `config.json`, `users.json`, and all `.log` files so private tokens are never committed or pushed to GitHub.
- **Always Keep Secrets Safe**: Never share or commit your live `config.json` or `users.json`.
