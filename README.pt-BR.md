# Xtreme360 MCP

[English](README.md) · [Xtreme360](https://github.com/Open-Xtreme-360/open-xtreme360) · [Site](https://open-xtreme-360.github.io/open-xtreme360/assistants/)

Converse com o seu Xbox 360 por um assistente de IA, como o Claude. Ele vê seus jogos, abre um deles, diz as temperaturas e
mostra o que está na TV.

![Ajustes, Rede e FTP, com os assistentes de IA permitidos](docs/allow.pt-BR.png)

Só precisa de Linux e do Python 3.10 ou mais novo.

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
2. **No computador**, com Linux, instale como serviço:

   ```bash
   git clone https://github.com/Open-Xtreme-360/open-xtreme360-mcp
   cd open-xtreme360-mcp
   sudo ./install.sh
   ```

   Escreva o endereço e a senha do console no arquivo, e reinicie:

   ```bash
   sudo nano /etc/xtreme360/mcp.conf
   sudo systemctl restart xtreme-mcp
   ```

3. **No assistente:** adicione o endereço dele, no Claude Code, Codex ou OpenCode:

   ```bash
   claude mcp add --scope user --transport http xtreme360 http://127.0.0.1:8370/mcp
   codex mcp add xtreme360 --url http://127.0.0.1:8370/mcp
   opencode mcp add xtreme360 --global --url http://127.0.0.1:8370/mcp
   ```

   Sem o serviço, o próprio assistente pode abrir o MCP:
   `claude mcp add xtreme360 -e XTREME360_ADDRESS=192.168.0.10 -e XTREME360_PASSWORD=12345678 -- python3 /caminho/para/xtreme360_mcp.py`

Depois, pergunte: "Quais jogos eu tenho no Xbox?"

## O serviço

| | |
|---|---|
| Ver como está | `systemctl status xtreme-mcp` |
| Ver o que ele diz | `journalctl -fu xtreme-mcp` |
| Versão mais nova | `git pull`, depois `sudo ./install.sh` |
| Remover | `sudo ./install.sh --remove` |

Ele é só deste computador, então o firewall não precisa de nada. Para outro da casa, no `mcp.conf`: `listen = 0.0.0.0` e um `token`, que
você cria com `openssl rand -hex 24`. Depois, libere a porta para a sua rede:

```bash
sudo ufw allow from 192.168.0.0/24 to any port 8370 proto tcp comment 'Xtreme360 MCP'
claude mcp add --transport http xtreme360 http://192.168.0.5:8370/mcp --header "Authorization: Bearer o-token"
```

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
