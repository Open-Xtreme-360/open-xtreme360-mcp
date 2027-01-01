# Xtreme360 MCP

[English](README.md) · [Xtreme360](https://github.com/Open-Xtreme-360/open-xtreme360) · [Site](https://open-xtreme-360.github.io/open-xtreme360/assistants/)

Converse com o seu Xbox 360 por um assistente de IA, como o Claude. Ele vê seus jogos, abre um deles, diz as temperaturas e
mostra o que está na TV.

![Ajustes, Rede e FTP, com os assistentes de IA permitidos](docs/allow.pt-BR.png)

Um arquivo só, e você só precisa do Python 3.10 ou mais novo.

## O que dá para pedir

| Você diz | Ele usa |
|---|---|
| "O que eu mais joguei?" | `list_games` |
| "O console está quente?" | `console_status` |
| "O que está na tela?" | `screenshot` |
| "Abre o uCity" | `open_game` |
| "Use este endereço para as capas" | `add_covers_address` |

## Como configurar

1. **No console:** em **Ajustes > Rede e FTP**, ligue o **FTP** e depois **Assistentes de IA (MCP)**. O endereço e a senha
   aparecem ali.
2. **No computador:** baixe o [`xtreme360_mcp.py`](https://raw.githubusercontent.com/Open-Xtreme-360/open-xtreme360-mcp/main/xtreme360_mcp.py).
3. **No assistente:** adicione, com o que o console mostra.

   Claude Code:

   ```bash
   claude mcp add xtreme360 -e XTREME360_ADDRESS=192.168.0.10 -e XTREME360_PASSWORD=12345678 -- python3 /caminho/para/xtreme360_mcp.py
   ```

   Claude Desktop e outros, no arquivo de configuração:

   ```json
   {
     "mcpServers": {
       "xtreme360": {
         "command": "python3",
         "args": ["/caminho/para/xtreme360_mcp.py"],
         "env": { "XTREME360_ADDRESS": "192.168.0.10", "XTREME360_PASSWORD": "12345678" }
       }
     }
   }
   ```

Depois, pergunte: "Quais jogos eu tenho no Xbox?"

## Bom saber

- Funciona com o launcher aberto, não durante um jogo.
- O assistente recebe a sua lista de jogos e a foto que você pedir, com tudo o que estiver na tela.
- Ele não apaga nem copia nada. O que ele muda é o jogo aberto e os endereços das capas.
- A senha não é cifrada: use em casa, e não abra o FTP para a internet.

| Ele diz | O que fazer |
|---|---|
| The console didn't answer | Feche o jogo, ou ligue o FTP. O endereço do console pode ter mudado |
| The console refused the password | Copie de novo em **Ajustes > Rede e FTP** |
| Allow AI assistants | Ligue no mesmo lugar |

Testes: `python3 tests/test_mcp.py`. GPL-3.0 ou mais nova. Projeto independente, sem vínculo com a fabricante do console. As marcas são dos seus donos. [Termos e privacidade](https://open-xtreme-360.github.io/open-xtreme360/legal/)
