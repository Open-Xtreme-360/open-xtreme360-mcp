# SPDX-License-Identifier: GPL-3.0-or-later
"""Talks to the server as an assistant does, with a small FTP server in the console's place."""
import base64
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
        self.files = {"/Hdd1/Xtreme360/library.json": json.dumps({"games": GAMES}).encode(), "/Hdd1/Xtreme360/shot.tga": b"old"}


class Session(socketserver.StreamRequestHandler):
    def say(self, line):
        self.wfile.write(line.encode() + b"\r\n")

    def handle(self):
        console, user, data = self.server, "", None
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
                    self.say("150 Here" if found is not None else "550 None")
                    out.sendall(found or b"")
                data.server_close()
                if found is not None:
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
                status = {"version": "0.0.3", "covers": [{"address": one.removeprefix("https://"), "state": "works"} for one in console.covers]}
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

    def call(self, name, **arguments):
        result = self.ask({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}})[0]["result"]
        return result["content"][0], result.get("isError", False)

    def test_protocol(self):
        start = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}
        replies = self.ask(start, {"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                           "nonsense", {"jsonrpc": "2.0", "id": 3, "method": "other"}, [])
        self.assertEqual(replies[0]["result"]["protocolVersion"], "2024-11-05")
        self.assertEqual(len(replies[1]["result"]["tools"]), 5)
        self.assertEqual([one["error"]["code"] for one in replies[2:]], [-32700, -32601, -32600])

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
        self.assertEqual(len(post(listing)[1]["result"]["tools"]), 5)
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
