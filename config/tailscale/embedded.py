"""Switch an enrolled node to Clash Verge, or check it."""
import argparse
import datetime
import json
import subprocess
import time
import travel as t


def overlay(config, suffix):
    # Evaluate only the repository overlay, never subscription JavaScript.
    js = t.template_text('embedded.js').replace(
        '"__MAGIC_DNS_SUFFIX__"', json.dumps(suffix))
    result = subprocess.run(['node', '-e', js + """
process.stdout.write(JSON.stringify(main(JSON.parse(require('fs').readFileSync(0,'utf8')))));
"""], input=json.dumps(config), text=True, capture_output=True, timeout=10)
    if result.returncode:
        raise RuntimeError('Invalid overlay or unsupported DNS filter mode.')
    return json.loads(result.stdout)


def verify(api, suffix):
    running = api.request('GET', '/configs')
    if running['mode'] != 'rule' or not running['tun']['enable']:
        raise RuntimeError('Enable TUN and Rule mode.')
    if api.request('GET', '/proxies/' + t.LAN)['type'].lower() != 'tailscale':
        raise RuntimeError('Embedded proxy is not active.')
    if json.loads(t.command(['tailscale', 'status', '--json']))['BackendState'] != 'Stopped':
        raise RuntimeError('Standalone Tailscale is still active.')
    cfg = t.profile()
    for target in cfg['targets']:
        if t.interface_for(target) != t.interface_for('1.1.1.1'):
            raise RuntimeError('Unexpected route for ' + target)
    print('OK embedded Tailscale, standalone stopped, configured subnets on TUN')
    for host, expected in [(cfg['host'], cfg['targets'][0]), (cfg['peer'] + '.' + suffix, cfg['peer_ip'])]:
        for _ in range(4):
            try:
                answer = t.command(['dig', '+time=4', '+tries=1', '+short', host]).split()
                if expected in answer:
                    break
            except (RuntimeError, ValueError):
                pass
            time.sleep(1)
        else:
            raise RuntimeError('DNS failure: ' + host)
        print('OK DNS', host, answer)
    for host in [cfg['host'], 'www.google.com']:
        for proxy in ['', 'http://127.0.0.1:' + str(running['mixed-port'])]:
            code = t.command(['curl', '-sSL', '--max-time', '12', '--noproxy', '',
                              '--proxy', proxy, '-o', '/dev/null', '-w', '%{http_code}',
                              'https://' + host + '/']).strip()
            if code != '200':
                raise RuntimeError(host + ' HTTP ' + code)
            print('OK', host, proxy or 'TUN', code)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--apply', action='store_true')
    group.add_argument('--check', action='store_true')
    args = parser.parse_args()
    source = t.APP_DIR / 'clash-verge.yaml'
    script = t.APP_DIR / 'profiles/Script.js'
    original, previous = source.read_bytes(), script.read_bytes()
    config = t.read_yaml(source)
    api = t.find_controller(config)
    running = api.request('GET', '/configs')
    if args.check:
        suffix = next(r.split(',')[1] for r in config['rules']
                      if r.endswith('.ts.net,' + t.LAN))
        return verify(api, suffix)
    status = json.loads(t.command(['tailscale', 'status', '--json']))
    if status['BackendState'] != 'Running' or not running['tun']['enable'] or running['mode'] != 'rule':
        raise RuntimeError('Start legacy mode, TUN and Rule before migration.')
    _, suffix = t.tailscale_identity(status)
    updated = t.live_settings(overlay(config, suffix), running)
    new = t.extension(previous.decode(), '', suffix, 'embedded.js').encode()
    backup = t.Path.home()/'.local/state/dotfiles-backups'/datetime.datetime.now().strftime('verge-%Y%m%d-%H%M%S')
    backup.mkdir(parents=True, mode=0o700)
    t.write_atomic(backup/'Script.js', previous)
    t.write_atomic(backup/source.name, original)
    print('Backup:', backup, flush=True)
    if source.read_bytes() != original or script.read_bytes() != previous:
        raise RuntimeError('Profile changed during preparation.')
    t.command(['tailscale', 'down'])
    try:
        api.request('PATCH', '/configs', {'tun': {'enable': False}})
        t.write_atomic(script, new)
        t.write_atomic(source, json.dumps(updated, ensure_ascii=False, indent=2).encode())
        api.request('PUT', '/configs?force=true', {'payload': json.dumps(updated)})
        api.request('POST', '/cache/dns/flush')
        time.sleep(2)
        verify(api, suffix)
    except BaseException:
        print('Restoring standalone configuration...', flush=True)
        t.write_atomic(script, previous)
        t.write_atomic(source, original)
        try:
            api.request('PUT', '/configs?force=true', {'payload': json.dumps(t.live_settings(config, running))})
        finally:
            t.command(['tailscale', 'up', '--accept-routes=true', '--accept-dns=true', '--exit-node=', '--timeout=30s'], timeout=35)
            t.restore_routes('tailscale', t.tailscale_identity(json.loads(t.command(['tailscale','status','--json'])))[0])
        raise


if __name__ == '__main__':
    main()
