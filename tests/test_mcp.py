# SPDX-License-Identifier: GPL-3.0-or-later
"""Talks to the server as an assistant does, with a small FTP server in the console's place."""
import base64
import hashlib
import http.client
import json
import os
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
import zlib
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent / "xtreme360_mcp.py"
GAMES = [
    {"name": "Açaí Run", "path": "hdd:/Games/Açaí Run/default.xex", "play_minutes": 62},
    {"name": "uCity", "path": "hdd:/Roms/GBC/uCity.gbc", "system": "Game Boy Color"},
    {"name": "Gone", "path": "usb0:/Games/Gone/default.xex", "away": True},
]
PHOTO = struct.pack("<12xHHBB", 2, 1, 24, 0x20) + bytes([1, 2, 3, 4, 5, 6])


class Console(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Session)
        self.allowed, self.opened, self.covers = True, [], ["https://example.com/old/"]
        self.asked, self.downloads = [], None  # as the launcher's 0.0.5 has none to tell
        self.files = {"/Hdd1/Xtreme360/library.json": json.dumps({"games": GAMES}).encode(), "/Hdd1/Xtreme360/shot.tga": b"old"}


class Session(socketserver.StreamRequestHandler):
    def say(self, line):
        self.wfile.write(line.encode() + b"\r\n")

    def handle(self):
        console, user, data, start = self.server, "", None, 0
        self.say("220 Xtreme360")
        for line in self.rfile:
            command, _, rest = line.decode().strip().partition(" ")
            if command == "USER":
                user = rest
                self.say("331 Password")
            elif command == "PASS":
                self.say("230 In" if (user, rest) == ("xtreme", "secret") else "530 No")
            elif command == "TYPE":
                self.say("200 OK")
            elif command in ("PASV", "EPSV"):
                data = socketserver.TCPServer(("127.0.0.1", 0), None)
                port = data.server_address[1]
                self.say(f"227 (127,0,0,1,{port >> 8},{port & 255})" if command == "PASV" else f"229 (|||{port}|)")
            elif command == "RETR":
                with data.socket.accept()[0] as out:
                    found = console.files.get(rest)
                    found, start = found and found[start:], 0
                    self.say("150 Here" if found is not None else "550 None")
                    out.sendall(found or b"")
                data.server_close()
                if found is not None:
                    self.say("226 Done")
            elif command == "REST":
                start = int(rest)
                self.say("350 Go on")
            elif command == "SIZE":
                self.say(f"213 {len(console.files[rest])}" if rest in console.files else "550 None")
            elif command == "MLSD":
                inside = {}
                for path, what in console.files.items():
                    if path.startswith(rest.rstrip("/") + "/"):
                        name, _, more = path[len(rest.rstrip("/")) + 1:].partition("/")
                        inside[name] = "type=dir;size=0" if more else f"type=file;size={len(what)}"
                with data.socket.accept()[0] as out:
                    self.say("150 Here" if inside else "550 None")
                    out.sendall("".join(f"{facts};modify=20270101000000; {name}\r\n" for name, facts in inside.items()).encode())
                data.server_close()
                if inside:
                    self.say("226 Done")
            elif command == "DELE":
                self.say("250 Gone" if console.files.pop(rest, None) is not None else "550 None")
            elif command == "SITE" and console.allowed:
                if rest == "PHOTO":
                    console.files["/Hdd1/Xtreme360/shot.tga"] = PHOTO
                elif rest.startswith("OPEN "):
                    console.opened.append(rest[5:])
                elif rest.startswith("COVERS "):
                    new, _, old = rest[7:].partition(" ")
                    console.covers = [one for one in console.covers if one.removeprefix("https://") != old] + [new]
                elif rest == "RESTART":
                    console.asked.append(rest)
                elif rest.startswith("ASK "):
                    asked = rest[4:]
                    console.asked.append(asked)
                    answers = {"DOWNLOADS": console.downloads, "FIND city": {"total": 1, "games": [{"id": "12345678", "name": "uCity"}]},
                               "SETTINGS": {"settings": {"language": "en"}, "servers": [{"address": "192.168.0.5:8360/", "state": "works"}]}}
                    refused = {"error": "The launcher didn't accept it."} if "wrong" in asked else {"ok": True}
                    self.say("200 " + json.dumps(answers.get(asked, refused)) if console.downloads is not None else "502 No")
                    continue
                status = {"version": "0.0.3", "covers": [{"address": one.removeprefix("https://"), "state": "works"} for one in console.covers]}
                if console.downloads is not None:
                    status["asks"] = True
                self.say("200 " + json.dumps(status) if rest == "STATUS" else "200 OK")
            else:
                self.say("502 No")


class McpTest(unittest.TestCase):
    def setUp(self):
        self.console = Console()
        threading.Thread(target=self.console.serve_forever, daemon=True).start()
        self.password = "secret"

    def tearDown(self):
        self.console.shutdown()
        self.console.server_close()

    def ask(self, *messages, address=None):
        env = {**os.environ, "XTREME360_ADDRESS": address or "ftp://127.0.0.1:%d/" % self.console.server_address[1],
               "XTREME360_USER": "xtreme", "XTREME360_PASSWORD": self.password}
        lines = "".join((one if isinstance(one, str) else json.dumps(one)) + "\n" for one in messages)
        run = subprocess.run([sys.executable, str(SERVER)], input=lines.encode(), capture_output=True, env=env, timeout=40, check=True)
        self.assertEqual(run.stderr, b"")
        return [json.loads(line) for line in run.stdout.decode().splitlines()]

    def call(self, name, /, **arguments):
        result = self.ask({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}})[0]["result"]
        return result["content"][0], result.get("isError", False)

    def test_protocol(self):
        start = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}
        replies = self.ask(start, {"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                           "nonsense", {"jsonrpc": "2.0", "id": 3, "method": "other"}, [])
        self.assertEqual(replies[0]["result"]["protocolVersion"], "2024-11-05")
        self.assertEqual(len(replies[1]["result"]["tools"]), 20)
        self.assertEqual([one["error"]["code"] for one in replies[2:]], [-32700, -32601, -32600])

    def test_prompts(self):
        listed, got, none = self.ask({"jsonrpc": "2.0", "id": 1, "method": "prompts/list"}, {"jsonrpc": "2.0", "id": 2, "method": "prompts/get", "params": {"name": "recommend_games"}},
                                     {"jsonrpc": "2.0", "id": 3, "method": "prompts/get", "params": {"name": "other"}})
        self.assertEqual([one["name"] for one in listed["result"]["prompts"]], ["recommend_games", "find_problem"])
        self.assertIn("list_games", got["result"]["messages"][0]["content"]["text"])
        self.assertIn("error", none)

    def service(self, *lines):
        """As the Linux service runs it. Gives its address, and what ends it."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = Path(folder.name) / "mcp.conf"
        config.write_text("\n".join(("# the console", "address = 127.0.0.1:%d" % self.console.server_address[1], "password = secret", "port = 0", *lines)), "utf-8")
        run = subprocess.Popen([sys.executable, str(SERVER), "--http", "--config", str(config)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.addCleanup(lambda: (run.kill(), run.communicate()))
        return run

    def test_service(self):
        run = self.service("token = abc")
        host = urllib.parse.urlsplit(run.stdout.readline().decode().split()[-1]).netloc

        def post(message, path="/mcp", method="POST", **headers):
            connection = http.client.HTTPConnection(host, timeout=20)
            body = message if isinstance(message, bytes) else json.dumps(message).encode()
            connection.request(method, path, body, {"Authorization": "Bearer abc", "Content-Type": "application/json", **headers})
            answer = connection.getresponse()
            data = answer.read()
            connection.close()
            return answer.status, json.loads(data) if data else None

        listing = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        self.assertEqual(len(post(listing)[1]["result"]["tools"]), 20)
        status, reply = post({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_games", "arguments": {}}})
        self.assertIn("Açaí Run", reply["result"]["content"][0]["text"])
        self.assertEqual(post({"jsonrpc": "2.0", "method": "notifications/initialized"}), (202, None))
        self.assertEqual(post(b"nonsense")[1]["error"]["code"], -32700)
        self.assertEqual(post(listing, Authorization="Bearer abd")[0], 401)
        self.assertEqual(post(listing, Origin="https://example.com")[0], 403)
        self.assertEqual(post(listing, Origin="http://localhost:3000")[0], 200)
        self.assertEqual((post(listing, path="/other")[0], post(b"", method="GET")[0]), (404, 405))

    def test_service_needs_a_token_for_others(self):
        run = self.service("listen = 0.0.0.0")
        self.assertIn(b"token", run.communicate(timeout=20)[1])
        self.assertNotEqual(run.returncode, 0)

    def test_games(self):
        content, _ = self.call("list_games")
        listed = json.loads(content["text"])
        self.assertEqual([one["name"] for one in listed["games"]], ["Açaí Run", "uCity"])
        self.assertEqual(listed["games"][0]["minutes_played"], 62)
        content, _ = self.call("list_games", search="boy")
        self.assertEqual(json.loads(content["text"])["total"], 1)

    def test_open(self):
        _, failed = self.call("open_game", path=GAMES[0]["path"])
        self.assertFalse(failed)
        for path in ("hdd:/Games/Other/default.xex", GAMES[2]["path"], None):
            self.assertTrue(self.call("open_game", path=path)[1])
        self.assertEqual(self.console.opened, [GAMES[0]["path"]])

    def test_status_and_photo(self):
        self.assertEqual(json.loads(self.call("console_status")[0]["text"])["version"], "0.0.3")
        picture = base64.b64decode(self.call("screenshot")[0]["data"])
        at = picture.index(b"IDAT")
        size = struct.unpack(">I", picture[at - 4:at])[0]
        self.assertEqual(zlib.decompress(picture[at + 4:at + 4 + size]), bytes([0, 3, 2, 1, 6, 5, 4]))
        self.assertNotIn("/Hdd1/Xtreme360/shot.tga", self.console.files)

    def test_covers(self):
        content, failed = self.call("add_covers_address", address="https://example.com/{id}.png", instead_of="https://example.com/old/")
        self.assertFalse(failed)
        self.assertEqual(json.loads(content["text"])["covers"], [{"address": "example.com/{id}.png", "state": "works"}])
        for address, old in (("example.com", ""), ("https://example.com/a b", ""), ("https://example.com/a\r\nDELE x", ""), ("https://example.com/", "https://example.com/other/")):
            self.assertTrue(self.call("add_covers_address", address=address, instead_of=old)[1])
        self.assertEqual(self.console.covers, ["https://example.com/{id}.png"])

    def told(self, name, /, **arguments):
        content, failed = self.call(name, **arguments)
        return None if failed else content["text"]

    def test_downloads(self):
        server = "http://me:secret@192.168.0.5:8360/"
        folder = "/Hdd1/Xtreme360/downloads/" + hashlib.sha256(f"{server}\n12345678".encode()).hexdigest()[:16]
        queue = {"downloads": [{"server": server, "id": "12345678", "name": "uCity", "size": 20, "paused": False}]}
        self.console.files.update({"/Hdd1/Xtreme360/downloads/queue.json": json.dumps(queue).encode(), folder + "/Games/uCity/a": b"12345", folder + "/b": b"678"})
        told = self.told("downloads")
        self.assertEqual(json.loads(told)["downloads"], [{"id": "12345678", "name": "uCity", "total": 20, "paused": False, "done": 8}])
        self.assertNotIn("secret", told)
        for name, arguments in (("find_on_server", {}), ("manage_download", {"id": "12345678", "action": "start"}), ("restart_or_turn_off", {"action": "turn_off"})):
            content, failed = self.call(name, **arguments)
            self.assertTrue(failed and "0.0.6" in content["text"])
        self.console.downloads = [{"id": "12345678", "state": "running"}]
        self.assertEqual(json.loads(self.told("downloads"))["downloads"], self.console.downloads)
        self.assertEqual(json.loads(self.told("find_on_server", search="city"))["games"][0]["id"], "12345678")
        self.assertIsNotNone(self.told("manage_download", id="12345678", action="pause"))
        for game, action in (("12345678", "delete"), ("", "start"), ("1\r\nDELE x", "start")):
            self.assertIsNone(self.told("manage_download", id=game, action=action))
        for action in ("restart_launcher", "restart_console", "turn_off"):
            self.assertIsNotNone(self.told("restart_or_turn_off", action=action))
        self.assertIsNone(self.told("restart_or_turn_off", action="format"))
        self.assertEqual(self.console.asked[-4:], ["DOWNLOAD PAUSE 12345678", "RESTART", "POWER RESTART", "POWER OFF"])

    def test_control(self):
        self.assertIsNone(self.told("settings"))
        self.console.downloads = []
        self.assertEqual(json.loads(self.told("settings"))["settings"], {"language": "en"})
        told = self.told("manage_address", kind="game_server", action="add", address="me:secret@192.168.0.5:8360")
        self.assertEqual(json.loads(told), {"servers": [{"address": "192.168.0.5:8360/", "state": "works"}]})
        self.console.asked.clear()
        for name, arguments in (("change_setting", {"name": "games.layout", "value": "list"}), ("change_setting", {"name": "theme.corner_radius", "value": 0}), ("change_setting", {"name": "time_zone", "value": None}),
                                ("use_theme", {"name": "Terminal"}), ("use_theme", {"name": "Mine", "accent": "#123456"}), ("manage_plugin", {"id": "notepad", "action": "turn_on"}), ("set_favorite", {"path": GAMES[0]["path"]}), ("press_buttons", {"buttons": ["down", "a"]})):
            self.assertFalse(self.call(name, **arguments)[1], name)
        self.assertEqual(self.console.asked, ['SET games.layout "list"', "SET theme.corner_radius 0", "SET time_zone null", "THEME USE Terminal", "SETTINGS", 'THEME {"name": "Mine", "accent": "#123456"}', "THEME KEEP Mine", "SETTINGS",
                                              "PLUGIN ON notepad", "FAVORITE ON " + GAMES[0]["path"], "PRESS 2 1000"])
        for name, arguments in (("change_setting", {"name": "wrong", "value": 1}), ("change_setting", {"name": "a b", "value": 1}), ("change_setting", {"name": "a", "value": {}}), ("use_theme", {"name": "x", "accent": "red"}), ("use_theme", {}),
                                ("manage_address", {"kind": "other", "action": "add", "address": "x"}), ("manage_plugin", {"id": "x", "action": "other"}), ("press_buttons", {"buttons": ["guide"]}),
                                ("press_buttons", {"buttons": ["a"] * 21}), ("press_buttons", {})):
            self.assertIsNone(self.told(name, **arguments))
        self.assertEqual(self.console.asked[11:], ["SET wrong 1"])

    def test_files(self):
        self.assertIsNone(self.told("recent_events"))
        self.console.files.update({"/Hdd1/Xtreme360/events.txt": "one\ntwo ã\nTwo more\n".encode(), "/Hdd1/Xtreme360/Settings.json": b"{}", "/Usb0/ftp.json": b"{}",
                                   "/Hdd1/long.log": b"a" * 40000 + b"end", "/Hdd1/game.bin": b"\0\1"})
        self.assertEqual(self.told("recent_events", search="TWO"), "two ã\nTwo more")
        self.assertEqual(self.told("recent_events", lines=1), "Two more")
        listed = json.loads(self.told("list_folder", path="/Hdd1/"))
        self.assertEqual(listed["entries"], [{"name": "Xtreme360", "folder": True}, {"name": "game.bin", "bytes": 2}, {"name": "long.log", "bytes": 40003}])
        self.assertEqual(json.loads(self.told("list_folder"))["total"], 2)
        said = self.told("read_text", path="Hdd1/long.log")
        self.assertTrue(said.startswith("(only the end") and said.endswith("aend") and len(said) < 33000)
        for path in ("/Hdd1/Xtreme360/Settings.json", "/Usb0/ftp.json", "/Hdd1/game.bin", "/Hdd1/none.txt", "/Hdd1/a/../long.log", None):
            self.assertIsNone(self.told("read_text", path=path))

    def test_problems(self):
        self.console.allowed = False
        content, failed = self.call("console_status")
        self.assertTrue(failed and "Allow AI assistants" in content["text"])
        self.password = "wrong"
        content, failed = self.call("list_games")
        self.assertTrue(failed and "password" in content["text"])
        content = self.ask({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_games"}}, address="127.0.0.1:1")[0]
        self.assertIn("didn't answer", content["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
