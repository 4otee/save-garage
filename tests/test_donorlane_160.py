# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0, donorlane-160: savegarage.dev's relay can run its jobs on a donor lane with several slots before its one
console, and GET /relay/status then also says {"donor": {"active", "slots", "running", "until"}}.

Only the reading of that status changes (relayworker.RelayCrypto.status): a donor lane that is active with a slot free
counts as idle, whatever "crypt" says of the console ("queued", "busy", "down"; never over "off"), and a relay without
"donor" is read exactly as before. Routing is not changed: GarlicSaves still goes first for every account, the backup
service only steps in through the usual failover (a failure, a 429, no answer, the 15 s queued hedge while the relay
says it is idle), Priority accounts keep their path, and with the backup setting off nothing goes to the relay.

These tests hold that: the status cases; the same queued job with an older relay (no hedge, GarlicSaves does it) and
with a donor relay (the usual hedge at HEDGE_AFTER, not sooner, and the backup wins); a 429 with the free queue closed
(a donor relay with a free slot takes the job through the usual hedge, no free wait); a Priority account and the
setting off. The relay is a fake on 127.0.0.1 (its status read by the real RelayCrypto.status through curl), GarlicSaves
is faked in Garlic._curl's place, and every wait of the race is scaled down."""
import http.server
import json
import math
import shutil
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import test_garlicdone_1591 as gd  # noqa: E402  (imports app with the test data folder)
import test_freewait_1594 as fw  # noqa: E402
import garlic  # noqa: E402
import relayworker  # noqa: E402

TOKEN = 'c' * 64
K = fw.K
DONOR = {'active': True, 'slots': 20, 'running': 3, 'until': None}


class Status(http.server.BaseHTTPRequestHandler):
    """GET /relay/status: answers `body` (a dict, sent as JSON) and counts the asks."""
    protocol_version = 'HTTP/1.1'
    body = {'crypt': 'idle'}
    asked = 0

    def log_message(self, *a):
        pass

    def do_GET(self):
        type(self).asked += 1
        out = json.dumps(type(self).body).encode() if self.path == '/relay/status' else b'{}'
        self.send_response(200 if self.path == '/relay/status' else 404)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)


@unittest.skipUnless(shutil.which('curl'), 'curl is not installed')
class Served(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Status)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.crypt_url = 'http://127.0.0.1:%d/relay/crypt' % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        Status.body, Status.asked = {'crypt': 'idle'}, 0

    def serve(self, body):
        Status.body = body


class StatusReading(Served):
    def state(self, body):
        self.serve(body)
        return relayworker.RelayCrypto(url=self.crypt_url, token=TOKEN, version='1.60.0').status()

    def test_an_older_relay_reads_as_before(self):
        for v in relayworker.STATES:
            self.assertEqual(self.state({'crypt': v}), v)
        self.assertEqual(self.state({'crypt': 'resting'}), 'unknown')
        self.assertEqual(self.state({}), 'unknown')

    def test_a_free_donor_slot_is_idle(self):
        for v in ('idle', 'queued', 'busy', 'down'):
            self.assertEqual(self.state({'crypt': v, 'donor': DONOR}), 'idle', v)
        self.assertEqual(self.state({'crypt': 'queued', 'donor': dict(DONOR, until='2099-01-01T00:00:00Z')}), 'idle')
        self.assertEqual(self.state({'crypt': 'queued', 'donor': dict(DONOR, slots=2, running=1)}), 'idle')

    def test_switched_off_stays_off(self):
        self.assertEqual(self.state({'crypt': 'off', 'donor': DONOR}), 'off')

    def test_a_lane_with_no_room_or_not_active_says_nothing(self):
        for donor in (dict(DONOR, running=20), dict(DONOR, running=25), dict(DONOR, active=False),
                      dict(DONOR, until='2001-01-01T00:00:00Z'), dict(DONOR, slots=None), {'active': True},
                      {'active': 'yes', 'slots': 20, 'running': 0}, dict(DONOR, running=-1), dict(DONOR, slots=True),
                      None, [], 'on'):
            for v in ('queued', 'busy', 'down', 'idle', 'off'):
                self.assertEqual(self.state({'crypt': v, 'donor': donor}), v, (v, donor))
        self.assertEqual(self.state({'donor': DONOR}), 'unknown')        # no "crypt": as before

    def test_no_token_asks_nothing(self):
        self.serve({'crypt': 'queued', 'donor': DONOR})
        self.assertEqual(relayworker.RelayCrypto(url=self.crypt_url, token='', version='1.60.0').status(), 'unknown')
        self.assertEqual(Status.asked, 0)

    def test_parse_donor(self):
        now = 1_800_000_000
        self.assertEqual(relayworker.parse_donor(DONOR, now), DONOR)
        self.assertFalse(relayworker.parse_donor(dict(DONOR, until='2027-01-15T07:59:59+00:00'), now)['active'])
        self.assertTrue(relayworker.parse_donor(dict(DONOR, until='2027-01-15T10:00:00+01:00'), now)['active'])
        self.assertTrue(relayworker.parse_donor(dict(DONOR, until='soon'), now)['active'])     # unreadable: left alone
        self.assertIsNone(relayworker.parse_donor({'slots': 20}, now))
        self.assertFalse(relayworker.donor_free(None))
        self.assertTrue(relayworker.donor_free(relayworker.parse_donor(DONOR, now)))


class DonorRelay(relayworker.RelayCrypto):
    """The real RelayCrypto, its status read from the fake relay; its encrypt a stand-in that writes B_IMAGE after
    `delay` seconds (on the donor lane) and counts its tries."""

    def __init__(self, url, delay=0.05):
        super().__init__(url=url, token=TOKEN, version='1.60.0')
        self.delay, self.calls, self.t0 = delay, [], time.monotonic()

    def encrypt(self, ws, account, out, on_status=None, *, busy_tries=None, stop=None):
        self.calls.append(time.monotonic() - self.t0)
        if on_status:
            on_status("sent to Save Garage's backup service")
        if stop is not None and stop.wait(self.delay):
            raise garlic.Cancelled()
        Path(out).write_bytes(gd.B_IMAGE)
        return out


class Race(Served, gd.Folder):
    def setUp(self):
        Served.setUp(self)
        gd.Folder.setUp(self)
        self.events, self.seen = [], []
        p = patch.object(garlic, 'RATE_WINDOW', 0.3)
        p.start()
        self.addCleanup(p.stop)

    def router(self, g, backup, priority=lambda: False, allowed=None, stats=None):
        r = garlic.FailoverGarlic(g, backup, allowed=allowed,
                                  notify=lambda op, phase, e: self.events.append((phase, e, time.monotonic())),
                                  garlic_up=lambda: None, priority=priority, garlic_stats=stats)
        for name in fw.SCALED:
            setattr(r, name, getattr(garlic.FailoverGarlic, name) / K)
        r.TICK = 0.002
        return r

    def garlic(self, gs, wait=5.0):
        g = gd.fast(gs)
        g.SAVE_JOB_TIMEOUT = 5
        g.queue_wait = wait
        return g

    def run_encrypt(self, r):
        self.t0 = time.monotonic()
        out = self.dir / 'out.img'
        return Path(r.encrypt(str(self.ws), 'aa' * 8, str(out), on_status=self.notes.append,
                              on_progress=self.seen.append)).read_bytes()

    def phases(self):
        return [p for p, e, t in self.events]

    # ---- the same job queued at GarlicSaves: an older relay that says "queued", and a donor relay with a free slot
    def queued(self, body, priority=lambda: False):
        self.serve(body)
        gs = gd.FakeGarlicSaves(lambda t: 'queued' if t < 0.6 else 'done')
        backup = DonorRelay(self.crypt_url)
        out = self.run_encrypt(self.router(self.garlic(gs), backup, priority=priority))
        return out, gs, backup

    def test_an_older_relay_with_its_console_busy_gets_no_hedge(self):
        out, gs, backup = self.queued({'crypt': 'queued'})
        self.assertEqual(out, gd.IMAGE)                                  # GarlicSaves did it, as before
        self.assertEqual(backup.calls, [])
        self.assertEqual(gs.posts, 1)
        self.assertGreater(Status.asked, 0)                              # its status was read, and said no

    def test_a_donor_relay_with_a_free_slot_gets_the_usual_hedge(self):
        out, gs, backup = self.queued({'crypt': 'queued', 'donor': DONOR})
        self.assertEqual(out, gd.B_IMAGE)                                # the backup won the race
        self.assertEqual(len(backup.calls), 1)
        self.assertEqual(gs.posts, 1)                                    # GarlicSaves went first, as before
        start = next(t for p, e, t in self.events if p == 'start')
        self.assertGreaterEqual(start - self.t0, garlic.FailoverGarlic.HEDGE_AFTER / K)     # not sooner than before
        reason = next(e for p, e, t in self.events if p == 'start')
        self.assertIsInstance(reason, garlic.QueueBusy)
        self.assertIn('still queued after', str(reason))

    def test_a_full_donor_lane_is_read_as_the_console(self):
        out, gs, backup = self.queued({'crypt': 'queued', 'donor': dict(DONOR, running=20)})
        self.assertEqual(out, gd.IMAGE)
        self.assertEqual(backup.calls, [])

    def test_a_free_account_still_goes_to_garlicsaves_first(self):
        self.serve({'crypt': 'idle', 'donor': DONOR})
        gs = gd.FakeGarlicSaves(lambda t: 'done')
        backup = DonorRelay(self.crypt_url)
        self.assertEqual(self.run_encrypt(self.router(self.garlic(gs), backup)), gd.IMAGE)
        self.assertEqual(backup.calls, [])
        self.assertEqual(gs.posts, 1)
        self.assertNotIn('start', self.phases())

    # ---- Priority: unchanged
    def test_a_priority_account_keeps_its_path(self):
        self.serve({'crypt': 'idle', 'donor': DONOR})
        gs = fw.FreeQueue(opens=0)
        g = self.garlic(gs)
        g.set_queue_busy(True)                                           # a free account's next job would go backup first
        backup = DonorRelay(self.crypt_url)
        self.assertEqual(self.run_encrypt(self.router(g, backup, priority=lambda: True, stats=gs.stats)), fw.IMAGE)
        self.assertEqual(backup.calls, [])
        self.assertEqual(len(gs.posts), 1)
        self.assertNotIn('wait', self.phases())

    # ---- the setting off: nothing to the relay, not even its status
    def test_the_setting_off_sends_nothing_to_the_relay(self):
        self.serve({'crypt': 'idle', 'donor': DONOR})
        gs = fw.FreeQueue(opens=math.inf, answer=503)
        backup = DonorRelay(self.crypt_url)
        r = self.router(self.garlic(gs, wait=0), backup, allowed=lambda: False, stats=gs.stats)
        with self.assertRaises(garlic.Unavailable):
            self.run_encrypt(r)
        self.assertEqual(backup.calls, [])
        self.assertEqual(Status.asked, 0)
        self.assertEqual(self.events, [])

    # ---- the free queue closed, GarlicSaves answering 429: the usual hedge takes a free donor slot, no free wait
    def test_a_429_with_the_free_queue_closed_and_a_free_donor_slot(self):
        self.serve({'crypt': 'busy', 'donor': DONOR})
        gs = fw.FreeQueue(opens=math.inf, answer=429, retry=1)
        backup = DonorRelay(self.crypt_url)
        out = self.run_encrypt(self.router(self.garlic(gs), backup, stats=gs.stats))
        self.assertEqual(out, gd.B_IMAGE)
        self.assertEqual(len(backup.calls), 1)
        self.assertGreaterEqual(len(gs.posts), 1)                        # GarlicSaves asked first
        self.assertNotIn('wait', self.phases())
        self.assertLess(time.monotonic() - self.t0, 1.0)

    def test_the_same_with_an_older_busy_relay_waits_as_before(self):
        self.serve({'crypt': 'busy'})
        gs = fw.FreeQueue(opens=1.0, answer=429, retry=1)
        backup = fw.BusyBackup()
        backup.status = lambda: relayworker.RelayCrypto(url=self.crypt_url, token=TOKEN).status()
        self.assertEqual(self.run_encrypt(self.router(self.garlic(gs), backup, stats=gs.stats)), fw.IMAGE)
        self.assertIn('wait', self.phases())                             # the 1.59.4 free wait, unchanged


class KeysUnchanged(unittest.TestCase):
    """Transfer keys read no relay status: GarlicSaves first as before, the relay as its hedge, and nothing to the relay
    with the setting off, whatever the relay's donor lane says."""

    def setUp(self):
        self.g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        self.local = type('L', (), {'SERVICE': 'the Save Garage relay', 'calls': 0,
                                    'status': lambda s: 'idle', 'donor': DONOR})()
        self.local.derive = self.local_derive
        self.lines = []

    def local_derive(self, *a, **k):
        self.local.calls += 1
        return b'L' * 40

    def relay(self, gderive, allowed=None):
        self.g.derive = gderive
        r = garlic.OracleRelay(self.g, log=self.lines.append, local=self.local, local_allowed=allowed)
        self.addCleanup(r.sock.close)
        r.KEY_HEDGE_AFTER = 0.2
        return r

    def test_garlicsaves_in_time_is_used_and_the_relay_is_not_asked(self):
        r = self.relay(lambda *a, **k: b'G' * 40)
        with patch.object(garlic, 'still_waiting', lambda c: True):
            self.assertEqual(r._keys(None, b'\0' * 32, garlic.Derivations().start()), b'G' * 40)
        self.assertEqual(self.local.calls, 0)

    def test_the_setting_off_asks_garlicsaves_alone(self):
        def fails(*a, **k):
            raise garlic.NetworkError('network: none')
        r = self.relay(fails, allowed=lambda: False)
        with patch.object(garlic, 'still_waiting', lambda c: True), self.assertRaises(garlic.NetworkError):
            r._keys(None, b'\0' * 32, garlic.Derivations().start())
        self.assertEqual(self.local.calls, 0)

    def test_garlicsaves_failing_asks_the_relay_as_before(self):
        def fails(*a, **k):
            raise garlic.NetworkError('network: none')
        r = self.relay(fails)
        with patch.object(garlic, 'still_waiting', lambda c: True):
            self.assertEqual(r._keys(None, b'\0' * 32, garlic.Derivations().start()), b'L' * 40)
        self.assertEqual(self.local.calls, 1)


if __name__ == '__main__':
    unittest.main()
