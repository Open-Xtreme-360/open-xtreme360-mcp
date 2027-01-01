#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""An MCP server for Xtreme360: lets an AI assistant see an Xbox 360's games and open them, through the launcher's FTP.

The assistant starts it and talks through its input and output. With --http it's a service instead, which assistants
connect to at http://127.0.0.1:8370/mcp.

The console's address, user name and password come from XTREME360_ADDRESS, XTREME360_USER and XTREME360_PASSWORD, or from
a file, with --config.
"""
import argparse
import base64
import ftplib
import hmac
import http.server
import ipaddress
import io
import json
import os
import struct
import sys
import threading
import time
import urllib.parse
import zlib
from pathlib import Path

VERSION = "0.2.0"
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
TIMEOUT = 15
FOLDERS = ("/Hdd1/Xtreme360", "/OnBoardMU/Xtreme360")
LIBRARY_BYTES_MAX = PHOTO_BYTES_MAX = 8 * 1024 * 1024
PHOTO_SECONDS = COVERS_SECONDS = 15
GAMES_MAX = 200
MESSAGE_BYTES_MAX = 1024 * 1024
SETTINGS = {
    "address": os.environ.get("XTREME360_ADDRESS", ""),
    "user": os.environ.get("XTREME360_USER", "xtreme"),
    "password": os.environ.get("XTREME360_PASSWORD", ""),
    "listen": "127.0.0.1",
    "port": "8370",
    "token": "",
}

TOOLS = [
    {
        "name": "list_games",
        "description": "Lists the games and apps on the Xbox 360, with their paths, systems and play times.",
        "inputSchema": {"type": "object", "properties": {"search": {"type": "string", "description": "Part of a name or system. Omit for all."}}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "console_status",
        "description": "Tells the Xbox 360's temperatures in Celsius, memory in use, clock, controllers, launcher version and covers' addresses.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "screenshot",
        "description": "Takes a picture of what the launcher shows on the TV.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "open_game",
        "description": "Opens a game on the TV. Only when the user asks for it: the launcher closes, and nothing else here works until they leave the game.",
        "inputSchema": {"type": "object", "properties": {"path": {"type": "string", "description": "Its path, from list_games."}}, "required": ["path"]},
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
    },
    {
        "name": "add_covers_address",
        "description": "Adds an address the launcher looks for the games' covers in, and tells how each one does. console_status lists those there are. Only an address the user gave or agreed to.",
        "inputSchema": {"type": "object", "properties": {
            "address": {"type": "string", "description": "A folder on the web, or where each image is, such as https://example.com/{id}.png, with {system} and {name} for other consoles' games."},
            "instead_of": {"type": "string", "description": "One from console_status that it takes the place of. Omit to keep them all."}}, "required": ["address"]},
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
    },
]


class Problem(Exception):
    """Something to tell the assistant, in plain words."""


class Console:
    """One connection to the launcher."""

    def __init__(self):
        address = SETTINGS["address"]
        if not address:
            raise Problem("Set the console's address and password, as shown in Settings, Network and FTP, on it: in /etc/xtreme360/mcp.conf, for the service, or in XTREME360_ADDRESS and XTREME360_PASSWORD.")
        host, _, port = address.removeprefix("ftp://").rstrip("/").partition(":")
        self.ftp = ftplib.FTP(timeout=TIMEOUT, encoding="utf-8")
        try:
            self.ftp.connect(host, int(port or 21))
        except (OSError, EOFError, ftplib.Error):
            raise Problem("The console didn't answer. It may be off or in a game, or FTP is off in Settings, Network and FTP.") from None
        try:
            self.ftp.login(SETTINGS["user"], SETTINGS["password"])
        except ftplib.error_perm:
            self.ftp.close()
            raise Problem("The console refused the user name or the password.") from None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.ftp.close()

    def site(self, command):
        try:
            return self.ftp.sendcmd("SITE " + command)[4:]
        except ftplib.error_perm:
            raise Problem("Allow AI assistants in Settings, Network and FTP, on the console.") from None

    def read(self, path, limit):
        """The file's bytes, or None if there's none."""
        data = io.BytesIO()

        def add(block):
            if data.tell() + len(block) > limit:
                raise Problem("The console sent a file that's too big.")
            data.write(block)

        try:
            self.ftp.retrbinary("RETR " + path, add)
        except ftplib.error_perm:
            return None
        return data.getvalue()

    def library(self):
        """The launcher's folder and its games."""
        for folder in FOLDERS:
            text = self.read(folder + "/library.json", LIBRARY_BYTES_MAX)
            if text is not None:
                try:
                    games = json.loads(text)["games"]
                    return folder, [game for game in games if isinstance(game, dict) and not game.get("away")]
                except (ValueError, KeyError, TypeError):
                    raise Problem("The console's list of games can't be read.") from None
        raise Problem("The console has no list of games yet.")


def list_games(console, arguments):
    wanted = str(arguments.get("search", "")).casefold()
    _, games = console.library()
    found = []
    for game in games:
        one = {
            "name": game.get("name", ""),
            "path": game.get("path", ""),
            "system": game.get("system") or ("Xbox" if game.get("kind") == "classic" else "Xbox 360"),
            "minutes_played": game.get("play_minutes", 0),
        }
        if wanted in one["name"].casefold() or wanted in one["system"].casefold():
            found.append(one)
    return text({"total": len(found), "games": found[:GAMES_MAX]})


def console_status(console, _):
    return text(json.loads(console.site("STATUS") or "{}"))


def open_game(console, arguments):
    path = arguments.get("path")
    _, games = console.library()
    game = next((one for one in games if one.get("path") == path), None)
    if not game or "\r" in path or "\n" in path:
        raise Problem("There's no game with this path. Take it from list_games.")
    console.site("OPEN " + path)
    return text({"opening": game.get("name", "")})


def bare(address):
    """As the launcher shows it."""
    return address.removeprefix("https://").removeprefix("http://")


def add_covers_address(console, arguments):
    address, old = str(arguments.get("address") or ""), bare(str(arguments.get("instead_of") or ""))
    if not address.startswith(("http://", "https://")) or any(character.isspace() for character in address + old):
        raise Problem("The address has to start with https:// or http://, with no spaces.")
    covers = lambda: json.loads(console.site("STATUS") or "{}").get("covers", [])
    if old and old not in [one["address"] for one in covers()]:
        raise Problem("There's no such address to take the place of. Take it from console_status.")
    console.site(f"COVERS {address} {old}".rstrip())
    for _ in range(COVERS_SECONDS):
        time.sleep(1)
        now = covers()
        if any(one["address"].rstrip("/") == bare(address).rstrip("/") and one["state"] != "trying" for one in now):
            break
    return text({"covers": now})


def screenshot(console, _):
    folder, _ = console.library()
    file = folder + "/shot.tga"
    try:
        console.ftp.delete(file)  # an older one
    except ftplib.error_perm:
        pass
    console.site("PHOTO")
    for _ in range(PHOTO_SECONDS * 2):
        time.sleep(0.5)
        picture = console.read(file, PHOTO_BYTES_MAX)
        if picture:
            console.ftp.delete(file)
            return [{"type": "image", "data": base64.b64encode(png(picture)).decode(), "mimeType": "image/png"}]
    raise Problem("The console didn't take the picture.")


def png(tga):
    """A PNG from the launcher's picture, which is 24 bits a pixel, blue first, from the top."""
    width, height, bits = struct.unpack_from("<HHB", tga, 12)
    if bits != 24 or len(tga) != 18 + width * height * 3:
        raise Problem("The console's picture can't be read.")
    pixels = bytearray(tga[18:])
    pixels[0::3], pixels[2::3] = pixels[2::3], pixels[0::3]
    rows = b"".join(b"\0" + pixels[at : at + width * 3] for at in range(0, len(pixels), width * 3))

    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", header) + part(b"IDAT", zlib.compress(rows, 6)) + part(b"IEND", b"")


def text(value):
    return [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}]


RUN = {"list_games": list_games, "console_status": console_status, "screenshot": screenshot, "open_game": open_game, "add_covers_address": add_covers_address}


def call(params):
    run = RUN.get(params.get("name"))
    if not run:
        return {"content": [{"type": "text", "text": "There's no such tool."}], "isError": True}
    try:
        with Console() as console:
            return {"content": run(console, params.get("arguments") or {})}
    except Problem as problem:
        message = str(problem)
    except (OSError, EOFError, ValueError, ftplib.Error) as error:
        message = f"The connection to the console failed: {error}"
    return {"content": [{"type": "text", "text": message}], "isError": True}


def answer(message):
    """What to reply to one message, or None to a notification."""
    if not isinstance(message, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
    if "id" not in message:
        return None
    method, params = message.get("method"), message.get("params") or {}
    reply = {"jsonrpc": "2.0", "id": message["id"]}
    if method == "initialize":
        asked = params.get("protocolVersion")
        reply["result"] = {
            "protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "xtreme360", "version": VERSION},
        }
    elif method == "ping":
        reply["result"] = {}
    elif method == "tools/list":
        reply["result"] = {"tools": TOOLS}
    elif method == "tools/call":
        reply["result"] = call(params)
    else:
        reply["error"] = {"code": -32601, "message": "Method not found"}
    return reply


def read_config(path, known):
    """The settings in a file with a "name = value" in each line."""
    found = {}
    try:
        lines = Path(path).read_text("utf-8-sig").splitlines()
    except (OSError, ValueError) as error:
        sys.exit(f"{path} can't be read: {error}")
    for number, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        name, _, value = (part.strip() for part in line.partition("="))
        if name not in known:
            print(f"{path}, line {number}: there's no setting called {name}", file=sys.stderr, flush=True)
            continue
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        found[name] = value
    return found


def reply_to(data):
    """What to reply to one message as it came, or None."""
    try:
        return answer(json.loads(data))
    except ValueError:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}


class Handler(http.server.BaseHTTPRequestHandler):
    """MCP's Streamable HTTP: each message is a POST, and its reply comes in the answer."""

    protocol_version = "HTTP/1.1"
    timeout = 60
    one_at_a_time = threading.Lock()  # as the console is only one

    def reply(self, status, body=b"", **headers):
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.send_header("Content-Length", str(len(body)))
        try:
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            self.close_connection = True  # the assistant didn't wait for the console

    def refused(self):
        """Why it isn't for whoever asks, or None."""
        # A page open in this computer's browser may send things here too, and it always says where it's from.
        origin = self.headers.get("Origin")
        if origin and urllib.parse.urlsplit(origin).hostname not in ("localhost", "127.0.0.1", "::1"):
            return 403
        given = self.headers.get("Authorization", "").encode("utf-8", "replace")
        if SETTINGS["token"] and not hmac.compare_digest(given, b"Bearer " + SETTINGS["token"].encode()):
            return 401
        return None if self.path.partition("?")[0].rstrip("/") == "/mcp" else 404

    def do_POST(self):
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or int(length) > MESSAGE_BYTES_MAX:
            self.close_connection = True
            return self.reply(413 if length.isdecimal() else 411)
        data = self.rfile.read(int(length))
        if status := self.refused():
            return self.reply(status, **({"WWW_Authenticate": "Bearer"} if status == 401 else {}))
        with self.one_at_a_time:
            reply = reply_to(data)
        if reply is None:
            return self.reply(202)
        self.reply(200, json.dumps(reply, ensure_ascii=False).encode(), Content_Type="application/json")

    def do_GET(self):
        # It never has anything to say first.
        self.reply(self.refused() or 405, Allow="POST")

    def log_message(self, *_):
        pass


def serve():
    listen, port = SETTINGS["listen"], SETTINGS["port"]
    try:
        alone = ipaddress.ip_address(listen).is_loopback
    except ValueError:
        sys.exit("listen is an address, such as 127.0.0.1")
    if not alone and not SETTINGS["token"]:
        sys.exit("with others on the network able to connect, it needs a token")
    if not port.isdecimal() or not 0 <= int(port) < 65536:
        sys.exit("the port is a number")
    try:
        server = http.server.ThreadingHTTPServer((listen, int(port)), Handler)
    except OSError as error:
        sys.exit(f"{listen}:{port} can't be used, perhaps it's already running: {error.strerror}")
    print(f"For assistants / Para os assistentes: http://{listen}:{server.server_address[1]}/mcp", flush=True)
    if not SETTINGS["address"]:
        print("The console's address isn't set yet / Falta o endereço do console", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def main():
    parser = argparse.ArgumentParser(description="Lets an AI assistant see an Xbox 360's games and open them, through Xtreme360.")
    parser.add_argument("--http", action="store_true", help="be a service that assistants connect to, and not one that they start")
    parser.add_argument("--config", help="a file with the settings, as the Linux service has")
    options = parser.parse_args()
    if options.config:
        SETTINGS.update({name: value for name, value in read_config(options.config, SETTINGS).items() if value})
    if options.http:
        return serve()
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    for line in sys.stdin:
        if not line.strip():
            continue
        reply = reply_to(line)
        if reply:
            print(json.dumps(reply, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
