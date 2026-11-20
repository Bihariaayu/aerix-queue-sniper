# ⚡ Aerix Queue Sniper

> **High-speed, sub-50ms automated queue joiner for Minecraft Tier Testing.**  
> Built for competitive players across **MCTiers** and **PvPTiers** networks.

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![discord.py](https://img.shields.io/badge/discord.py-2.7%2B-purple.svg)](https://github.com/Rapptz/discord.py)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Status](https://img.shields.io/badge/Status-Active-brightgreen.svg)]()

---

## ✨ Features

- ⚡ **Sub-50ms Sniper**: Directly hooks into the Discord Gateway WebSocket with pre-warmed HTTP connection pooling for lightning-fast button clicks.
- 👑 **VIP / Priority Queue Routing**: Admins can set priority levels for accounts. High-priority VIP operators are dispatched first at `t = 0.0ms` over socket #1 of the keep-alive pool to secure top 3 / #1 queue spots!
- 👥 **Multi-Account Sniping**: Multiple users can link their accounts to auto-join queues simultaneously.
- 🎯 **16 Pre-Configured Queues**: Out-of-the-box support for 9 MCTiers and 7 PvPTiers waitlists.
- 📝 **Auto Minecraft IGN Entry**: Automatically enters each user's specific Minecraft In-Game Name when queue modals pop up.
- 🛑 **Smart Session Tracking**: Stops clicking once you are in the queue, and automatically re-arms when the queue reopens.
- 🔔 **Instant DM Alerts**: Sends you a private Discord DM the exact millisecond your account joins a queue.
- 🎛️ **Interactive Control Panel**: Deployable Discord embed with buttons for starting, pausing, selecting queues, and linking.
- 🔗 **Server Join Checks**: Alerts users if they haven't joined a required tier Discord server with 1-click official invite buttons.
- ⌨️ **Slash & Prefix Commands**: Full support for both native Discord `/` slash commands and `q?` prefix commands.

---

## 🎯 Supported Queues (16 Total)

### 🏆 MCTiers Network (9 Queues)
| Gamemode | Guild ID | Channel Name | Invite Link |
| :--- | :--- | :--- | :--- |
| 🧪 **Pot PvP** | `1317974023384334426` | `#waitlist-as-au` | [Join Server](https://discord.gg/diamondpot) |
| 🔨 **Mace PvP** | `1187058381849112606` | `#as-au-waitlist` | [Join Server](https://discord.gg/mctiers) |
| ⚔️ **Sword PvP** | `1317975081976332338` | `#waitlist-as-au` | [Join Server](https://discord.gg/swordtiers) |
| 🌲 **SMP PvP** | `1224245679749206050` | `#waitlist-as-au` | [Join Server](https://discord.gg/smptiers) |
| 🍎 **UHC** | `1316948661384646767` | `#waitlist-as-au` | [Join Server](https://discord.gg/XEJCMPJnNE) |
| 🔮 **CPvP (Crystal)** | `898743810207653919` | `#waitlist-as-au` | [Join Server](https://discord.gg/cpvp) |
| 🍯 **NPot (Netherite)** | `1317971630886227998` | `#waitlist-as-au` | [Join Server](https://discord.gg/jf5xt84yXS) |
| 🪓 **Axe & Shield** | `1317974470132240424` | `#waitlist-as-au` | [Join Server](https://discord.gg/gcFsS69jbJ) |
| 🔱 **Spear PvP** | `1561452195860185320` | `#waitlist-as-au` | [Join Server](https://discord.gg/spearpvp) |

### 🥇 PvPTiers Network (7 Queues)
| Gamemode | Guild ID | Channel Name | Invite Link |
| :--- | :--- | :--- | :--- |
| ⚔️ **Sword PvP** | `513709294844117013` | `#waitlist-as-oc` | [Join Server](https://discord.gg/tiers) |
| 🌲 **SMP PvP** | `981948043903533176` | `#waitlist-as-oc` | [Join Server](https://discord.gg/smppvp) |
| 💎 **Diamond SMP** | `1257127206790889552` | `#as-au-waitlist` | [Join Server](https://discord.gg/diasmp) |
| 🔨 **Mace PvP** | `1345939343448997908` | `#waitlist-as-oc` | [Join Server](https://discord.gg/macepvp) |
| 🪓 **Axe & Shield** | `896903597709754398` | `#waitlist-as-oc` | [Join Server](https://discord.gg/axe) |
| 🍯 **NPot (Netherite)** | `875309328607899658` | `#waitlist-as-oc` | [Join Server](https://discord.gg/neth) |
| 🔮 **CPvP (Crystal)** | `1333178700883034269` | `#waitlist-as-oc` | [Join Server](https://discord.gg/crystaltl) |

---

## 🚀 Quick Start Guide

### 1️⃣ Clone & Install
```bash
# Clone the repository
git clone https://github.com/Bihariaayu/aerix-queue-sniper.git
cd aerix-queue-sniper

# Install required packages
pip install -r requirements.txt
```

### 2️⃣ Create Your Discord Bot
1. Go to the [Discord Developer Portal](https://discord.com/developers/applications) and click **New Application**.
2. Go to the **Bot** tab:
   - Click **Reset Token** and copy your **Bot Token**.
   - Under **Privileged Gateway Intents**, enable:
     - ✅ **Message Content Intent**
     - ✅ **Server Members Intent**
3. Go to **OAuth2 ➔ URL Generator**:
   - Check `bot` and `applications.commands`.
   - Permissions: `Send Messages`, `Embed Links`, `Read Message History`, `Use Slash Commands`.
   - Copy the generated URL and invite the bot to your server!

### 3️⃣ Configure the Bot
Copy the example config:
```bash
cp config.example.json config.json
```
Edit `config.json` with your credentials:
```json
{
  "bot_token": "YOUR_BOT_TOKEN_HERE",
  "client_id": "YOUR_APPLICATION_ID_HERE",
  "prefix": "q?",
  "owner_id": "YOUR_DISCORD_USER_ID_HERE"
}
```

### 4️⃣ Start Sniping!
```bash
python3 main.py
```
Or run with the startup script:
```bash
./run.sh
```

---

## 🔄 Running 24/7 on a Linux Server (systemd)

To keep your sniper running 24/7 even after closing your terminal:

```bash
sudo tee /etc/systemd/system/quea-joiner-bot.service > /dev/null << 'EOF'
[Unit]
Description=Aerix Queue Joiner Discord Bot
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/path/to/aerix-queue-sniper
ExecStart=/usr/bin/python3 -u /path/to/aerix-queue-sniper/main.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable quea-joiner-bot.service
sudo systemctl start quea-joiner-bot.service
```

Check logs anytime:
```bash
tail -f bot.log
```

---

## 🔑 How to Link Your Account

Users can link their account in Discord using `/link` or `q?link`. A private modal opens asking for:
1. **Discord Authorization Token**: Used to click the join queue button on your behalf.
2. **Minecraft IGN**: Your in-game name automatically submitted to queue modals.

> 💡 **How to find your Discord Token**:
> 1. Press `Ctrl + Shift + I` (or `Cmd + Option + I` on Mac) in Discord to open Developer Tools.
> 2. Click the **Network** tab.
> 3. Type `/api` in the filter box.
> 4. Click any channel in Discord.
> 5. Click any request that appears and check **Headers ➔ Request Headers**.
> 6. Copy the `Authorization` header value.

---

## 💬 Command Reference

### Default Prefix: `q?` (also supports native `/` slash commands)

| Command | Category | Description |
| :--- | :--- | :--- |
| `q?help` / `/help` | 📖 General | Display documentation and setup guide. |
| `q?start` / `/start` | ⚡ General | Start auto-joining queues for your account. |
| `q?stop` / `/stop` | ⏸️ General | Pause auto-joining queues for your account. |
| `q?auto` / `/auto` | 🔄 General | Toggle auto-joining on or off with 1 click. |
| `q?select` / `/select` | 🎯 General | Choose specific queues (`all`, `mctiers`, `pvptiers`, or gamemodes). |
| `q?panel` / `/panel` | 🎛️ General | Post an interactive embed control panel with buttons. |
| `q?link` / `/link` | 🔗 General | Open private modal to link your token and Minecraft IGN. |
| `q?status` / `/status` | 📊 General | Check your linked status, IGN, and live state of all 16 queues. |
| `q?ign <name>` / `/ign` | 🎮 General | Update your Minecraft In-Game Name anytime. |
| `q?unlink` / `/unlink` | ❌ General | Disconnect your account from the bot. |
| `q?joinall` / `/joinall` | ⚡ General | 1-Click auto-join all 16 tier testing servers you haven't joined yet. |
| `q?queues` / `/queues` | 📋 General | View all 16 monitored queue channels. |
| `q?invites` / `/invites` | 🌐 General | Get official Discord invite links for all tier servers. |
| `q?setchannel [#ch]` | 🛡️ Admin | Restrict bot commands to a specific channel. |
| `q?clearchannel` | 🛡️ Admin | Allow bot commands in all channels. |
| `q?priority <@user> [level]` / `/priority` | 🛡️ Admin | Configure queue join priority (e.g. `100` = VIP fast-path #1 spot). |
| `q?priority list` | 🛡️ Admin | View live priority leaderboard and dispatch order. |
| `q?priority reset <@user>` | 🛡️ Admin | Reset user back to standard priority (0). |
| `q?users` | 👑 Owner | View total linked accounts and snipe stats. |

---

## 🛡️ Security & Privacy

- 🔒 **100% Private Modals**: User tokens are submitted via private Discord ephemeral modals and never appear in public chat channels.
- 💾 **Local Storage Only**: Account credentials are saved locally in `users.json` on your private server and never sent to any third-party API.
- 🚫 **Git Protected**: `.gitignore` prevents `config.json`, `users.json`, and `bot.log` from ever being pushed to GitHub.

---

## 📜 License

Distributed under the **MIT License**. Feel free to use, modify, and build upon it!
