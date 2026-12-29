"""Offline coverage of the generated global extension and the rollback path."""
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import embedded
import travel


class EmbeddedTests(unittest.TestCase):
    def setUp(self):
        cfg = json.loads(Path(__file__).with_name('example.json').read_text())
        self.enterContext(patch.object(travel, 'profile', return_value=cfg))

    def test_profile_refresh_and_rollback(self):
        suffix = 'example.ts.net'
        base = {'tun': {'route-exclude-address': ['10.0.0.0/8']},
                'rules': ['MATCH,DIRECT']}
        old = travel.configure(base, 'utun0', suffix)
        current = embedded.overlay(old, suffix)
        self.assertEqual(current, embedded.overlay(current, suffix))
        self.assertEqual(current['tun'], base['tun'])
        self.assertEqual(current['proxies'][-1]['type'], 'tailscale')
        self.assertEqual(current['dns']['nameserver-policy']['+.' + suffix],
                         'tailscale://TAILSCALE-LAN')
        self.assertEqual(travel.configure(current, 'utun0', suffix), old)
        original = 'function main(config) {return config;}'
        script = travel.extension(original, 'utun0', suffix)
        script = travel.extension(script, '', suffix, 'embedded.js')
        self.assertEqual(script.count(travel.BEGIN), 1)
        js = script + '\nconsole.log(JSON.stringify(main(' + json.dumps(base) + ')))'
        self.assertEqual(json.loads(subprocess.check_output(['node', '-e', js])), current)
        restored = travel.extension(script, 'utun0', suffix)
        self.assertNotIn('travel-tailnet', restored)
