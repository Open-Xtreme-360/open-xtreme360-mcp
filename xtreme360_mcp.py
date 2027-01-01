#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""An MCP server for Xtreme360: lets an AI assistant see an Xbox 360's games and open them, through the launcher's FTP.

The console's address, user name and password come from XTREME360_ADDRESS, XTREME360_USER and XTREME360_PASSWORD.
"""
import base64
import ftplib
import io
import json
import os
import struct
import sys
import time
import zlib

VERSION = "0.1.0"
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
TIMEOUT = 15
FOLDERS = ("/Hdd1/Xtreme360", "/OnBoardMU/Xtreme360")
LIBRARY_BYTES_MAX = PHOTO_BYTES_MAX = 8 * 1024 * 1024
PHOTO_SECONDS = 15
GAMES_MAX = 200

TOOLS = [
    {
        "name": "list_games",
        "description": "Lists the games and apps on the Xbox 360, with their paths, systems and play times.",
        "inputSchema": {"type": "object", "properties": {"search": {"type": "string", "description": "Part of a name or system. Omit for all."}}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "console_status",
        "description": "Tells the Xbox 360's temperatures in Celsius, memory in use, clock, controllers and launcher version.",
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
]


class Problem(Exception):
    """Something to tell the assistant, in plain words."""


class Console:
    """One connection to the launcher."""

    def __init__(self):
        address = os.environ.get("XTREME360_ADDRESS", "")
        if not address:
            raise Problem("Set XTREME360_ADDRESS, XTREME360_USER and XTREME360_PASSWORD, as shown in Settings, Network and FTP, on the console.")
        host, _, port = address.removeprefix("ftp://").rstrip("/").partition(":")
        self.ftp = ftplib.FTP(timeout=TIMEOUT, encoding="utf-8")
        try:
            self.ftp.connect(host, int(port or 21))
        except (OSError, EOFError, ftplib.Error):
            raise Problem("The console didn't answer. It may be off or in a game, or FTP is off in Settings, Network and FTP.") from None
        try:
            self.ftp.login(os.environ.get("XTREME360_USER", "xtreme"), os.environ.get("XTREME360_PASSWORD", ""))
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


RUN = {"list_games": list_games, "console_status": console_status, "screenshot": screenshot, "open_game": open_game}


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


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            reply = answer(json.loads(line))
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if reply:
            print(json.dumps(reply, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
