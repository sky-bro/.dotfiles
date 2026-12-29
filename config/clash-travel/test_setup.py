"""Test only documentation addresses in a disposable home directory."""
import importlib.util
import json
import os
from pathlib import Path
import pty
import select
import struct
import subprocess
import tempfile
import termios
import time
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("travel_setup", Path(__file__).with_name("setup.py"))
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
LINK = "trojan://test%40example%3A%23@203.0.113.10:8443?sni=server.example&alpn=h2%2Chttp%2F1.1#local"
SUFFIX = "home.example"


class Tests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(setup, "ensure_closed"))

    def test_build(self):
        with patch.object(setup.socket, "gethostname", return_value="My Laptop.local"):
            c = setup.build(setup.trojan(LINK), "*.Home.Example.")
        node, lan = c["proxies"]
        self.assertEqual(node["password"], "test@example:#")
        self.assertEqual(node["sni"], "server.example")
        self.assertEqual(node["port"], 8443)
        self.assertFalse(node["skip-cert-verify"])
        self.assertEqual(lan["hostname"], "my-laptop-clash")
        self.assertTrue(lan["accept-routes"])
        self.assertEqual(c["dns"]["nameserver-policy"], {"+.home.example": "udp://192.168.31.2:53#TAILSCALE-LAN"})
        self.assertEqual(c["rules"][1], "IP-CIDR,192.168.31.0/24,TAILSCALE-LAN,no-resolve")
        self.assertEqual(c["rules"][-1], "MATCH,Trojan")
        self.assertEqual(setup.trojan("trojan://demo@server.example")["port"], 443)

    def test_reject(self):
        for link in ["https://invalid", "trojan://server.example", "trojan://demo@host.example:65536",
                     "trojan://demo@host.example?type=ws", "trojan://%00@host.example", LINK + "\n"]:
            with self.assertRaises(ValueError):
                setup.trojan(link)
        for suffix in ["", "example", "https://home.example/", "home.example,DIRECT", "127.0.0.1"]:
            with self.assertRaises(ValueError):
                setup.build(setup.trojan(LINK), suffix)

    def test_private_input_failure(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "profile"
            for values in [[LINK, "https://private.example"], ["invalid-secret"]]:
                with patch.object(setup.sys.stdin, "isatty", return_value=True), \
                     patch.object(setup.getpass, "getpass", side_effect=values), \
                     self.assertRaises(RuntimeError) as failure:
                    setup.initialize(path, "init")
                for value in values:
                    self.assertNotIn(value, str(failure.exception))
                self.assertFalse(path.exists())
            (path.parent / ".git").mkdir()
            with self.assertRaisesRegex(RuntimeError, "Git"):
                setup.initialize(path, "check")

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "profile"
            path.symlink_to(Path(d) / "missing")
            with self.assertRaises(RuntimeError):
                setup.initialize(path, "init")
            path.unlink()
            path.write_text("existing")
            path.chmod(0o644)
            with self.assertRaises(RuntimeError):
                setup.initialize(path, "init")
            self.assertEqual(path.read_text(), "existing")

    def test_preserve_and_repeat(self):
        with tempfile.TemporaryDirectory() as d:
            app = Path(d)
            (app / "profiles").mkdir()
            existing = app / "profiles/demo.yaml"
            existing.write_bytes(b"unchanged")
            path = app / "profiles.yaml"
            raw = b"# existing\ncurrent: Lold\nitems:\n- uid: Lold\n  type: local\n  name: Existing\n  file: demo.yaml\n  option: {extra: 42}\n"
            path.write_bytes(raw)
            with patch.object(setup.sys.stdin, 'isatty', return_value=True), patch.object(
                    setup.getpass, 'getpass', side_effect=[LINK, SUFFIX]) as ask:
                setup.initialize(app, "init")
                after = path.read_bytes()
                self.assertTrue(after.startswith(raw))
                index = setup.parse_index(after)
                self.assertEqual(index["current"], "Lold")
                self.assertEqual(index["items"][0], setup.parse_index(raw)["items"][0])
                self.assertEqual(len(index["items"]), 7)
                travel = index["items"][-1]
                self.assertEqual(set(travel["option"].values()), {i["uid"] for i in index["items"][1:-1]})
                setup.initialize(app, "init")
                self.assertEqual(ask.call_count, 2)
                self.assertEqual(after, path.read_bytes())
            self.assertEqual(existing.read_bytes(), b"unchanged")
            backup, = app.glob("profiles.yaml.*.bak")
            self.assertEqual(backup.read_bytes(), raw)
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)

    def test_refuse_conflict_or_damaged_index(self):
        with tempfile.TemporaryDirectory() as d:
            app = Path(d)
            path = app / "profiles.yaml"
            for raw in [b"items: [", b"items: []\nitems: []", b"items: bad",
                        b"items: [{uid: R1, name: Travel, type: remote, file: existing.yaml}]",
                        b"items: [{uid: L1, name: Travel, type: local, file: missing.yaml}]"]:
                path.write_bytes(raw)
                with self.assertRaises(RuntimeError):
                    setup.initialize(app, "check")
                self.assertEqual(path.read_bytes(), raw)
                self.assertFalse((app / "profiles").exists())

    def test_index_changed_during_write(self):
        with tempfile.TemporaryDirectory() as d:
            app = Path(d)
            path = app / "profiles.yaml"
            path.write_text("current: null\nitems: []\n")
            with patch.object(setup.sys.stdin, "isatty", return_value=True), patch.object(
                    setup, "prompt", return_value={}), patch.object(setup, "ensure_closed",
                    return_value=None) as closed:
                def check():
                    if closed.call_count == 3:
                        path.write_text("updated by app")
                closed.side_effect = check
                with self.assertRaisesRegex(RuntimeError, "index changed"):
                    setup.initialize(app, "init")
            self.assertEqual(path.read_text(), "updated by app")
            self.assertFalse(list((app / "profiles").iterdir()))

    def test_running_app(self):
        with tempfile.TemporaryDirectory() as d:
            app = Path(d) / "app"
            with patch.object(setup.sys.stdin, "isatty", return_value=True), patch.object(
                    setup.ensure_closed, "side_effect", RuntimeError("running")), patch.object(
                    setup, "prompt") as prompt:
                with self.assertRaisesRegex(RuntimeError, "running"):
                    setup.initialize(app, "init")
                prompt.assert_not_called()
                self.assertFalse(app.exists())

    def test_collision(self):
        with tempfile.TemporaryDirectory() as d:
            app = Path(d)
            (app / "profiles").mkdir()
            dest = app / "profiles/demo.yaml"
            dest.write_text("keep")
            raw = "items:\n- uid: Lold\n  file: demo.yaml\n"
            (app / "profiles.yaml").write_text(raw)
            with patch.object(setup.sys.stdin, "isatty", return_value=True), patch.object(
                    setup, "prompt", return_value={}), patch.object(setup, "prepare",
                    return_value=([{"uid":"Lnew","file":"new.yaml"}], {"new.yaml": b"", "demo.yaml": b""})):
                with self.assertRaises(FileExistsError):
                    setup.initialize(app, "init")
            self.assertEqual(dest.read_text(), "keep")
            self.assertFalse((app / "profiles/new.yaml").exists())
            self.assertEqual((app / "profiles.yaml").read_text(), raw)

    @unittest.skipUnless(os.uname().sysname == 'Darwin', 'macOS checklist')
    def test_real_setup(self):
        import fcntl
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            app = home / setup.RELATIVE
            # The test home has no running Clash instance.
            stub = home / 'pgrep'
            stub.write_text('#!/bin/sh\nexit 1\n')
            stub.chmod(0o700)
            cmd = [str(setup.REPO / 'setup.sh'), '--without', 'software', '--without',
                   'configuration', '--with', 'config-clash-travel']
            env = dict(os.environ, HOME=d, PATH=d + ':' + os.environ['PATH'], TERM='xterm-256color', PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, capture_output=True, timeout=30)
            self.assertIn(b'create  ~/', run('--check').stdout)
            self.assertNotEqual(run('--apply', '--non-interactive').returncode, 0)
            self.assertFalse(app.exists())
            pid, fd = pty.fork()
            if not pid:
                fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 110, 0, 0))
                os.execve(cmd[0], cmd + ['--apply'], env)
            output = bytearray()
            def expect(label):
                end = time.monotonic() + 35
                while label.encode() not in output:
                    if time.monotonic() > end:
                        self.fail("Timeout waiting for " + label)
                    if select.select([fd], [], [], 1)[0]:
                        data = os.read(fd, 8192)
                        if not data:
                            self.fail("Unexpected terminal exit before " + label)
                        output.extend(data)
            try:
                for prompt, answer in [('Enter review', ''), ('[y/N]', 'y'),
                                       ('Trojan 链接', LINK), ('家庭域名后缀', SUFFIX)]:
                    expect(prompt)
                    os.write(fd, (answer + '\n').encode())
                expect('Setup complete.')
            finally:
                os.close(fd)
                os.waitpid(pid, 0)
            for private in [LINK, 'test%40', 'server.example', SUFFIX]:
                self.assertNotIn(private.encode(), output)
            index = setup.parse_index((app / "profiles.yaml").read_bytes())
            self.assertEqual(index["current"], index["items"][-1]["uid"])
            self.assertEqual(index["items"][-1]["name"], "Travel")
            self.assertEqual(len(index["items"]), 8)
            for item in index["items"]:
                self.assertTrue((app / "profiles" / item["file"]).exists())
            dest = app / "profiles" / index["items"][-1]["file"]
            self.assertFalse((home / ".config/dotfiles/clash-travel.yaml").exists())
            self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(dest.read_text()), setup.build(setup.trojan(LINK), SUFFIX))
            self.assertIn(b'keep    ~/', run('--apply', '--non-interactive').stdout)
            core = Path('/Applications/Clash Verge.app/Contents/MacOS/verge-mihomo')
            country = Path.home() / 'Library/Application Support/io.github.clash-verge-rev.clash-verge-rev/Country.mmdb'
            if core.exists() and country.exists():
                import shutil
                shutil.copyfile(country, home / 'Country.mmdb')
                subprocess.run([core, '-t', '-d', home, '-f', dest], check=True, timeout=15)


if __name__ == "__main__":
    unittest.main()
