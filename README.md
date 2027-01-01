# Xtreme360 MCP

[Português](README.pt-BR.md) · [Xtreme360](https://github.com/Open-Xtreme-360/open-xtreme360) · [Website](https://open-xtreme-360.github.io/open-xtreme360/assistants/)

Talk to your Xbox 360 through an AI assistant, such as Claude. It sees your games, opens one, tells the temperatures and
shows what's on the TV.

![Settings, Network and FTP, with AI assistants allowed](docs/allow.png)

One file, and nothing to install but Python 3.10 or later.

## What you can ask

| You say | It uses |
|---|---|
| "What did I play the most?" | `list_games` |
| "Is the console hot?" | `console_status` |
| "What's on the screen?" | `screenshot` |
| "Open uCity" | `open_game` |
| "Use this address for covers" | `add_covers_address` |

## Setting it up

1. **On the console:** in **Settings > Network and FTP**, turn on **FTP**, then **AI assistants (MCP)**. The address and the
   password show there.
2. **On the computer:** download [`xtreme360_mcp.py`](https://raw.githubusercontent.com/Open-Xtreme-360/open-xtreme360-mcp/main/xtreme360_mcp.py).
3. **In the assistant:** add it, with what the console shows.

   Claude Code:

   ```bash
   claude mcp add xtreme360 -e XTREME360_ADDRESS=192.168.0.10 -e XTREME360_PASSWORD=12345678 -- python3 /path/to/xtreme360_mcp.py
   ```

   Claude Desktop and others, in their configuration file:

   ```json
   {
     "mcpServers": {
       "xtreme360": {
         "command": "python3",
         "args": ["/path/to/xtreme360_mcp.py"],
         "env": { "XTREME360_ADDRESS": "192.168.0.10", "XTREME360_PASSWORD": "12345678" }
       }
     }
   }
   ```

Then ask: "What games do I have on the Xbox?"

## Good to know

- It works while the launcher is open, not during a game.
- The assistant gets your list of games, and the picture you ask for, with whatever is on the screen.
- It can't delete or copy anything. What it changes is the game that's open and the covers' addresses.
- The password isn't encrypted: use it at home, and don't open FTP to the internet.

| It says | What to do |
|---|---|
| The console didn't answer | Close the game, or turn on FTP. The console's address may have changed |
| The console refused the password | Copy it again from **Settings > Network and FTP** |
| Allow AI assistants | Turn them on in the same place |

Tests: `python3 tests/test_mcp.py`. GPL-3.0 or later. An independent project, not affiliated with the console's maker. Trademarks belong to their owners. [Terms and privacy](https://open-xtreme-360.github.io/open-xtreme360/legal/)
