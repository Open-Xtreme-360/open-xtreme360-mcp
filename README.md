# Xtreme360 MCP

[Português](README.pt-BR.md) · [Xtreme360](https://github.com/Open-Xtreme-360/open-xtreme360) · [Website](https://open-xtreme-360.github.io/open-xtreme360/assistants/)

Talk to your Xbox 360 through an AI assistant, such as Claude. It sees your games and opens one, follows the downloads,
finds out what went wrong, and shows what's on the TV.

![Settings, Network and FTP, with AI assistants allowed](docs/allow.png)

It only needs Linux and Python 3.10 or later.

## What you can ask

| You say | It uses |
|---|---|
| "What did I play the most?" | `list_games` |
| "Is the console hot?" | `console_status` |
| "What's on the screen?" | `screenshot` |
| "Open uCity" | `open_game` |
| "How much of the download is done?" | `downloads` |
| "Why did it close?" | `recent_events` |
| "What's on the hard drive?", "Read that log" | `list_folder`, `read_text` |
| "Use this address for covers" | `add_covers_address` |
| "Open the launcher again" | `restart_or_turn_off` |
| **From Xtreme360 0.0.6 on** |  |
| "Download uCity from my server", "Pause it" | `find_on_server`, `manage_download` |
| "Add this game server", "Take out those covers" | `manage_address` |
| "Show the games as a list", "Change the language" | `settings`, `change_setting` |
| "Make me a theme like an old terminal" | `use_theme`, `remove_theme` |
| "Turn the notepad on", "Update the plug-ins" | `manage_plugin` |
| "Mark uCity as a favorite" | `set_favorite` |
| "Restart the console", "Turn it off" | `restart_or_turn_off` |
| Anything else the controller does | `press_buttons` |

Two requests come ready: `recommend_games`, from what you have and play, and `find_problem`. In Claude Code, type `/` and the name.

## Setting it up

1. **On the console:** in **Settings > Network and FTP**, turn on **FTP**, then **AI assistants (MCP)**. The address and the
   password show there.
2. **On the computer**, with Linux, install it as a service:

   ```bash
   git clone https://github.com/Open-Xtreme-360/open-xtreme360-mcp
   cd open-xtreme360-mcp
   sudo ./install.sh
   ```

   Write the console's address and password in the file, and restart it:

   ```bash
   sudo nano /etc/xtreme360/mcp.conf
   sudo systemctl restart xtreme-mcp
   ```

3. **In the assistant:** add its address, in Claude Code, Codex or OpenCode:

   ```bash
   claude mcp add --scope user --transport http xtreme360 http://127.0.0.1:8370/mcp
   codex mcp add xtreme360 --url http://127.0.0.1:8370/mcp
   opencode mcp add xtreme360 --global --url http://127.0.0.1:8370/mcp
   ```

   Without the service, the assistant can start it by itself:
   `claude mcp add xtreme360 -e XTREME360_ADDRESS=192.168.0.10 -e XTREME360_PASSWORD=12345678 -- python3 /path/to/xtreme360_mcp.py`

Then ask: "What games do I have on the Xbox?"

## The service

| | |
|---|---|
| How it's doing | `systemctl status xtreme-mcp` |
| What it says | `journalctl -fu xtreme-mcp` |
| Newer version | `git pull`, then `sudo ./install.sh` |
| Take it out | `sudo ./install.sh --remove` |

It's only for this computer, so the firewall needs nothing. For another one at home, in `mcp.conf`: `listen = 0.0.0.0` and a `token`, which
you make with `openssl rand -hex 24`. Then open the port to your network:

```bash
sudo ufw allow from 192.168.0.0/24 to any port 8370 proto tcp comment 'Xtreme360 MCP'
claude mcp add --transport http xtreme360 http://192.168.0.5:8370/mcp --header "Authorization: Bearer the-token"
```

## Good to know

- It works while the launcher is open, not during a game.
- The assistant gets your list of games, and the picture you ask for, with whatever is on the screen.
- It can't read the launcher's files with your passwords, nor turn off FTP. With the buttons it reaches all the screens, also to delete:
  let your assistant ask you before it uses `press_buttons`.
- The password isn't encrypted: use it at home, and don't open FTP to the internet.

| It says | What to do |
|---|---|
| The console didn't answer | Close the game, or turn on FTP. The console's address may have changed |
| The console refused the password | Copy it again from **Settings > Network and FTP** |
| Allow AI assistants | Turn them on in the same place |

Tests: `python3 tests/test_mcp.py`. GPL-3.0 or later. An independent project, not affiliated with the console's maker. Trademarks belong to their owners. [Terms and privacy](https://open-xtreme-360.github.io/open-xtreme360/legal/)
