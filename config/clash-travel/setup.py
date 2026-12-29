"""Register a private local Travel profile in Clash Verge Rev on macOS."""
import argparse
import getpass
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import time
import fcntl
import sys
import tempfile
from urllib.parse import parse_qsl, unquote, urlsplit
import warnings

DNS = "192.168.31.2"
RELATIVE = "Library/Application Support/io.github.clash-verge-rev.clash-verge-rev"
REPO = Path(__file__).resolve().parents[2]
LAN = "TAILSCALE-LAN"
LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"


def domain(value):
    value = value.lower().removesuffix(".")
    if len(value) > 253 or not re.fullmatch(LABEL + r"(?:\." + LABEL + ")+", value):
        raise ValueError
    if value.split(".")[-1].isdigit():
        raise ValueError
    return value


def trojan(uri):
    if re.search(r"[\s\x00-\x1f\x7f]|%(?![0-9a-fA-F]{2})", uri):
        raise ValueError
    parts = urlsplit(uri)
    if (parts.scheme != "trojan" or not parts.username or parts.password is not None
            or parts.netloc.count("@") != 1 or not parts.hostname
            or parts.path not in ("", "/") or parts.port == 0 or parts.netloc.endswith(":")):
        raise ValueError
    password = unquote(parts.username, errors="strict")
    if not password.isprintable():
        raise ValueError
    try:
        server = str(ipaddress.ip_address(parts.hostname))
    except ValueError:
        server = domain(parts.hostname)
    options = {}
    for k, v in parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True, errors="strict"):
        k = k.lower()
        if k in options:
            raise ValueError
        options[k] = v
    if options.pop("type", "tcp") != "tcp" or options.pop("security", "tls") != "tls":
        raise ValueError
    if options.pop("headertype", "none") != "none":
        raise ValueError
    node = {"name": "Trojan", "type": "trojan", "server": server,
            "port": parts.port or 443, "password": password}
    for key in ("sni", "peer"):
        if key in options:
            if "sni" in node:
                raise ValueError
            node["sni"] = domain(options.pop(key))
    if "fp" in options:
        fp = options.pop("fp")
        if not re.fullmatch("[a-z0-9_-]+", fp):
            raise ValueError
        node["client-fingerprint"] = fp
    alpn = options.pop("alpn", "h2,http/1.1").split(",")
    if not all(re.fullmatch(r"[a-zA-Z0-9./_-]+", item) for item in alpn):
        raise ValueError
    node["alpn"] = alpn
    for key, dest, default in [("udp", "udp", "true"), ("allowinsecure", "skip-cert-verify", "false")]:
        value = options.pop(key, default).lower()
        if value not in ("true", "false", "0", "1"):
            raise ValueError
        node[dest] = value in ("true", "1")
    if options:
        raise ValueError
    return node


def build(node, suffix):
    suffix = domain(suffix.strip().removeprefix("*."))
    host = re.sub("[^a-z0-9-]+", "-", socket.gethostname().split(".")[0].lower())
    device = (host[:57].strip("-") or "travel") + "-clash"
    subnet = str(ipaddress.ip_network(DNS + "/24", strict=False))
    return {
        "mode": "rule", "mixed-port": 7897, "allow-lan": False, "log-level": "info",
        "proxies": [node, {"name": LAN, "type": "tailscale", "hostname": device,
                           "state-dir": "./travel-tailnet", "accept-routes": True,
                           "udp": True, "ip-version": "ipv4-prefer"}],
        "dns": {"enable": True, "enhanced-mode": "fake-ip",
                "fake-ip-filter": ["*.lan", "*.local", "*.arpa", "+." + suffix],
                "nameserver-policy": {"+." + suffix: f"udp://{DNS}:53#{LAN}"}},
        "rules": [f"DOMAIN-SUFFIX,{suffix},{LAN}", f"IP-CIDR,{subnet},{LAN},no-resolve",
                  f"IP-CIDR,100.64.0.0/10,{LAN},no-resolve",
                  f"IP-CIDR6,fd7a:115c:a1e0::/48,{LAN},no-resolve",
                  "IP-CIDR,10.0.0.0/8,DIRECT,no-resolve", "IP-CIDR,172.16.0.0/12,DIRECT,no-resolve",
                  "IP-CIDR,192.168.0.0/16,DIRECT,no-resolve", "GEOIP,CN,DIRECT", "MATCH,Trojan"],
    }


def prompt():
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            uri = getpass.getpass("Trojan 链接（隐藏输入）: ").strip()
            node = trojan(uri)
        except ValueError:
            raise RuntimeError("Trojan 链接无效或含不支持的参数。请检查 TCP/TLS、密码编码和端口。") from None
        suffix = getpass.getpass("家庭域名后缀（隐藏输入）: ")
        try:
            config = build(node, suffix)
        except ValueError:
            raise RuntimeError("家庭域名后缀无效，请填写域名而非网址。") from None
    if config["proxies"][0]["skip-cert-verify"]:
        print("警告：链接明确关闭了 TLS 证书校验。请检查服务端证书和 SNI。", file=sys.stderr)
    return config


def parse_index(raw):
    # Reject duplicate keys and multiple documents before modifying an index.
    ruby = """
      s = STDIN.read
      tree = YAML.parse_stream(s)
      abort unless tree.children.size == 1
      def validate(node)
        if node.mapping?
          keys = node.children.each_slice(2).map { |k, _| k.value }
          abort unless keys.uniq.size == keys.size
        end
        (node.children || []).each { |child| validate(child) }
      end
      validate(tree)
      puts JSON.generate(YAML.safe_load(s))
    """
    result = subprocess.run(['/usr/bin/ruby', '-ryaml', '-rjson', '-e', ruby],
                            input=raw, capture_output=True, timeout=15)
    if result.returncode:
        raise RuntimeError("Cannot safely parse profiles.yaml. No profiles changed.")
    data = json.loads(result.stdout)
    if not isinstance(data, dict) or 'items' not in data:
        raise RuntimeError("Unsupported Clash Verge profile index.")
    if data['items'] is None:
        data['items'] = []
    items = data['items']
    if not isinstance(items, list) or not all(isinstance(x, dict) and
            isinstance(x.get('uid'), str) and isinstance(x.get('file'), str)
            for x in items) or len({x['uid'] for x in items}) != len(items):
        raise RuntimeError("Invalid profile entries in profiles.yaml.")
    return data


def extend_index(raw, index, additions):
    expected = {**index, "items": index["items"] + additions}
    if raw is None:
        raw = ("current: " + json.dumps(index['current']) + "\nitems: []\n").encode()
    # Keep existing text, comments and unrecognized fields verbatim.
    text = raw.decode("utf-8")
    match = re.search(r'(?m)^items:[ \t]*(?:\[\]|null|~)?[ \t]*(?:#.*)?$', text)
    if not match:
        raise RuntimeError("Unsupported items layout. Leave profiles.yaml unchanged.")
    tail = text[match.end():]
    if index["items"]:
        first = re.search(r'(?m)^( *)- ', tail)
        if not first:
            raise RuntimeError("Unsupported profile list format.")
        indent = first[1]
        # Insert after all existing items, before the next top-level key.
        boundary = re.search(r'(?m)^(?!- )[A-Za-z_.]', tail)
        cut = match.end() + (boundary.start() if boundary else len(tail))
        prefix, rest = text[:cut], text[cut:]
    else:
        indent = "  "
        prefix = re.sub(r'^items:[ \t]*(?:\[\]|null|~)?', 'items: ', match[0])
        prefix = text[:match.start()] + prefix.rstrip() + "\n"
        rest = tail.lstrip("\n")
    rows = ''.join(indent + '- ' + json.dumps(x) + '\n' for x in additions)
    updated = (prefix.rstrip('\n') + '\n' + rows + rest).encode()
    if parse_index(updated) != expected:
        raise RuntimeError("Index round-trip failed. No profiles changed.")
    return updated


def ensure_closed():
    proc = subprocess.run(['pgrep', '-u', str(os.getuid()), '-x', 'clash-verge'],
                          capture_output=True)
    if proc.returncode != 1:
        raise RuntimeError("Quit Clash Verge from the menu bar and retry. Cannot confirm it is closed.")


def prepare(index, config):
    files, entries, options = {}, [], {}
    script = b'function main(config, profileName) { return config; }\n'
    empty = b'prepend: []\nappend: []\ndelete: []\n'
    def add(uid, kind, content):
        filename = uid + ('.js' if kind == 'script' else '.yaml')
        files[filename] = content
        entries.append(dict(uid=uid, type=kind, name=None, file=filename, updated=int(time.time())))
    if not index['items']:
        add("Merge", "merge", b'profile:\n  store-selected: true\n')
        add("Script", "script", script)
    for kind, content in [('merge', b'{}\n'), ('script', script), ('rules', empty),
                          ('proxies', empty), ('groups', empty)]:
        uid = kind[0] + secrets.token_hex(6)
        options[kind] = uid
        add(uid, kind, content)
    add("L" + secrets.token_hex(6), "local", (json.dumps(config, indent=2) + '\n').encode())
    entries[-1].update(name='Travel', desc='Trojan + Tailscale', selected=[], option=options)
    if ({i['uid'] for i in index['items']} & {i['uid'] for i in entries} or
            {i['file'] for i in index['items']} & files.keys()):
        raise RuntimeError("Profile identifier collision. No changes made.")
    return entries, files


def write_file(path, content, replace=False):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
            if replace:
                os.replace(temp, path)
            else:
                os.link(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def initialize(app, action):
    profiles, path = app / 'profiles', app / 'profiles.yaml'
    for target in (app, profiles, path):
        resolved = target.resolve()
        if target.is_symlink() or REPO in resolved.parents or any(
                (d / '.git').exists() for d in (resolved, *resolved.parents)):
            raise RuntimeError("Refusing symlink or Git working tree destination.")
        correct_type = target.is_file() if target == path else target.is_dir()
        if target.exists() and (target.stat().st_uid != os.getuid() or not correct_type):
            raise RuntimeError("Unexpected Clash Verge file ownership or type.")
    raw = path.read_bytes() if path.exists() else None
    index = parse_index(raw) if raw is not None else {'current': None, 'items': []}
    for item in index['items']:
        if str(item.get('name')).strip().casefold() == 'travel':
            name = item['file']
            if (item.get('type') != 'local' or Path(name).name != name or
                    (profiles / name).is_symlink() or not (profiles / name).is_file()):
                raise RuntimeError("Travel name conflict or missing profile. Existing entries preserved.")
            print("keep    ~/" + RELATIVE + "/profiles/ (Travel)")
            return
    if not index['items'] and profiles.exists() and any(profiles.iterdir()):
        raise RuntimeError("Unindexed profiles found. Restore the original profiles.yaml before setup.")
    if action == "check":
        print("create  ~/" + RELATIVE + "/profiles/ (Travel, two hidden inputs)")
        print("update  profiles.yaml (backup first)" if raw is not None else "create  profiles.yaml")
        return
    if action != "init" or not sys.stdin.isatty():
        raise RuntimeError("First registration requires interactive setup.")
    ensure_closed()
    entries, files = prepare(index, prompt())
    if raw is None:
        index['current'] = entries[-1]['uid']
    updated = extend_index(raw, index, entries)
    profiles.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(app / '.dotfiles-travel.lock', os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'ab') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        def unchanged():
            ensure_closed()
            if path.is_symlink() or (path.read_bytes() if path.exists() else None) != raw:
                raise RuntimeError("Clash Verge index changed during setup. Retry.")
        unchanged()
        if raw is not None:
            backup = app / ('profiles.yaml.' + time.strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(4) + '.bak')
            write_file(backup, raw)
            print("backup  " + backup.name)
        created = []
        try:
            for name, data in files.items():
                write_file(profiles / name, data)
                created.append(profiles / name)
            unchanged()
            write_file(path, updated, replace=raw is not None)
        except (Exception, KeyboardInterrupt):
            if path.exists() and path.read_bytes() == updated:
                raise  # Publication completed just before interruption.
            for new in created:
                new.unlink(missing_ok=True)
            raise
    print("Registered Travel. Open Clash Verge and select Travel in Profiles.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    for action in ("check", "init", "reuse"):
        actions.add_argument("--" + action, dest="action", action="store_const", const=action)
    try:
        initialize(Path.home() / RELATIVE, parser.parse_args().action)
    except RuntimeError as exc:
        sys.exit(str(exc))
    except (EOFError, KeyboardInterrupt, OSError, subprocess.SubprocessError, getpass.GetPassWarning):
        sys.exit("Clash setup interrupted or private input/output unavailable.")
