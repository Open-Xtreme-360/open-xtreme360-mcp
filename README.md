# Xtreme360 MCP

Lets an AI assistant, such as Claude, see the games on your Xbox 360 and open them, through
[Xtreme360](https://github.com/Open-Xtreme-360/open-xtreme360). One file, and nothing to install but Python 3.10 or later.

*Deixa um assistente de IA, como o Claude, ver os jogos do seu Xbox 360 e abrir um deles, pelo Xtreme360. Um arquivo só, e você
só precisa do Python 3.10 ou mais novo.*

| You say / Você diz | It uses / Ele usa |
|---|---|
| "What did I play the most?" / "O que eu mais joguei?" | `list_games` |
| "Is the console hot?" / "O console está quente?" | `console_status` |
| "What's on the screen?" / "O que está na tela?" | `screenshot` |
| "Open uCity" / "Abre o uCity" | `open_game` |
| "Use this address for covers" / "Use este endereço para as capas" | `add_covers_address` |

1. **On the console / No console:** Settings, Network and FTP: turn on FTP, then **AI assistants (MCP)**. / Ajustes, Rede e FTP:
   ligue o FTP e depois **Assistentes de IA (MCP)**.
2. **On the computer / No computador:** save `xtreme360_mcp.py`, and add it to your assistant with the address and password the
   console shows. / Salve `xtreme360_mcp.py` e adicione ao assistente, com o endereço e a senha que o console mostra.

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

It works while the launcher is open, not during a game. The assistant gets the list of games and the picture you ask for;
the picture shows whatever is on the screen. At home, the password isn't encrypted: don't open FTP to the internet.

*Funciona com o launcher aberto, não durante um jogo. O assistente recebe a lista de jogos e a foto que você pedir, com tudo o que
estiver na tela. A senha não é cifrada: não abra o FTP para a internet.*

`python3 tests/test_mcp.py` runs the tests. GPL-3.0 or later.

Not affiliated with Microsoft; Xbox is its trademark. / Sem vínculo com a Microsoft; Xbox é marca dela.
