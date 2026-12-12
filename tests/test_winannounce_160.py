"""GitHub #333 (Windows app 1.59.5): pairing never worked because the PS5's Data Transfer search (UDP 1006 broadcast)
never reached the Windows app, with sharing on, a Private network, the firewall rules in place and VMware's adapters
off, while a send from WSL on the same PC worked.

A Mac's send-back has always answered the console unasked (dt_source.advertise, DT_CONSOLE_IP), because on Wi-Fi the
search often doesn't arrive; on Windows that was off. Now, on Windows only (app.DT_ANNOUNCE_AFTER):

- the pairing and the send-back listen for the search as before, and when none has come from the selected console
  DT_ANNOUNCE_AFTER seconds after they start, they announce themselves to it (dt_pair options announceAfter, dt_source
  DT_ANNOUNCE_AFTER), from the route toward it;
- a console whose search arrives first is answered as before and nothing is announced; a search that arrives after the
  pairing started announcing stops it; a search from another address changes nothing and gets no answer;
- the answers go only to the console picked from the discovery answers (console_answer, 1.60.0), the one in STATE;
- Windows reports an ICMP "port unreachable" (the console's answer to an announcement on a port it isn't searching
  from) as ConnectionResetError on the socket's next send or receive: the pairing, the send-back's discovery server and
  the announcing carry on past it;
- a Mac, a phone and Linux are unchanged.

A simulated PS5 on 127.0.0.1 (tests/test_mobile_engine.py's): nothing goes to the network."""
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / 'vendor'), str(ROOT / 'engine' / 'workers'), str(ROOT / 'engine'), str(HERE)]
import test_mobile_engine as tm     # noqa: E402  (the simulated PS5, the fake key service, job_pair/job_upload runners)

APP = (ROOT / 'engine' / 'app.py').read_text('utf-8')
SEARCH = b'SRCH * HTTP/1.1\ndevice-discovery-protocol-version:00030010\n'


def opts(free, **more):
    return dict({'ps5Ip': '127.0.0.1', 'hostId': tm.HOST_ID.hex(), 'systemVersion': '0A4F0000',
                 'oracleHost': '127.0.0.1', 'oraclePort': 1, 'prefixPath': os.devnull, 'duration': 30,
                 'discoveryPort': free[0], 'commandPort': free[1]}, **more)


def later(delay, fn):
    """fn in delay seconds, once the pairing listens."""
    threading.Timer(delay, fn).start()


def drain(sock, wait=0.2):
    sock.settimeout(wait)
    try:
        while True:
            sock.recvfrom(4096)
    except OSError:
        pass


class Settings(unittest.TestCase):
    def after_for(self, os_name, announce):
        """DT_ANNOUNCE_AFTER's own line from app.py, for a system and DT_ANNOUNCE."""
        line = re.search(r'^DT_ANNOUNCE_AFTER = (.+)$', APP, re.M).group(1)
        return eval(line, {'os': SimpleNamespace(name=os_name), 'DT_ANNOUNCE': announce})

    def test_windows_only(self):
        self.assertEqual(self.after_for('nt', False), 10)
        self.assertEqual(self.after_for('posix', False), 0)        # Linux, and a Mac's pairing: unchanged
        self.assertEqual(self.after_for('nt', True), 0)            # announcing from the start already (other ports)
        self.assertEqual(self.after_for('posix', True), 0)         # a Mac's send-back, a phone: as before

    def test_this_computer(self):
        got = tm.engine_values({}, 'app.DT_ANNOUNCE_AFTER')
        self.assertEqual(got, 10 if os.name == 'nt' and sys.platform != 'darwin' else 0)


class Jobs(tm.Jobs):
    """job_pair and job_upload hand the tools the wait on Windows, and the console in STATE (console_answer's)."""

    def test_job_pair_on_windows_announces_after_a_wait(self):
        got = self.pair_options(DT_PORTS={'command': 1004, 'data': 1005, 'discovery': 1006}, DT_ANNOUNCE=False,
                                DT_ANNOUNCE_AFTER=10, MAC=False)
        self.assertEqual(got['announceAfter'], 10)
        self.assertNotIn('announce', got)
        self.assertEqual(got['ps5Ip'], tm.CONSOLE['host'])

    def test_job_pair_announcing_from_the_start_is_unchanged(self):
        got = self.pair_options(DT_PORTS={'command': 41004, 'data': 41005, 'discovery': 41006}, DT_ANNOUNCE=True,
                                DT_ANNOUNCE_AFTER=0, MAC=False)
        self.assertTrue(got['announce'])
        self.assertNotIn('announceAfter', got)

    def test_job_pair_elsewhere_is_unchanged(self):
        for mac in (False, True):
            got = self.pair_options(DT_PORTS={'command': 1004, 'data': 1005, 'discovery': 1006}, DT_ANNOUNCE=mac,
                                    DT_ANNOUNCE_AFTER=0, MAC=mac)
            self.assertFalse({'announce', 'announceAfter'} & set(got))

    def test_job_upload_on_windows(self):
        env = self.upload_env(DT_PORTS={'command': 1004, 'data': 1005, 'discovery': 1006}, DT_ANNOUNCE=False,
                              DT_ANNOUNCE_AFTER=10, DT_ADVERTISE='')
        self.assertEqual((env['DT_CONSOLE_IP'], env['DT_ANNOUNCE_AFTER']), (tm.CONSOLE['host'], '10'))

    def test_job_upload_elsewhere_is_unchanged(self):
        env = self.upload_env(DT_PORTS={'command': 1004, 'data': 1005, 'discovery': 1006}, DT_ANNOUNCE=True,
                              DT_ANNOUNCE_AFTER=0, DT_ADVERTISE='')
        self.assertEqual(env['DT_CONSOLE_IP'], tm.CONSOLE['host'])          # a Mac: at once, as always
        self.assertNotIn('DT_ANNOUNCE_AFTER', env)
        env = self.upload_env(DT_PORTS={'command': 1004, 'data': 1005, 'discovery': 1006}, DT_ANNOUNCE=False,
                              DT_ANNOUNCE_AFTER=0, DT_ADVERTISE='')
        self.assertFalse({'DT_CONSOLE_IP', 'DT_ANNOUNCE_AFTER'} & set(env))  # Linux

    def test_only_a_console_answer_becomes_the_console(self):
        """The address announced to is STATE's console, which only _select_console sets, from console_answer."""
        import app
        self.assertEqual(len(re.findall(r"STATE\['console'\] = ", APP)), 1)
        with patch.dict(app.STATE, {'console': dict(tm.CONSOLE)}):
            for bad in ({'host': 'not-an-ip', 'hostId': 'AABBCCDDEEFF', 'firmware': '0A4F0000'},
                        {'host': '192.0.2.9', 'hostId': '../../evil00', 'firmware': '0A4F0000'}):
                with self.assertRaises(app.Fail):
                    app._select_console(bad)
                self.assertEqual(app.STATE['console'], tm.CONSOLE)


# the test_mobile_engine tests Jobs inherits run there already
for _name in [n for n in vars(tm.Jobs) if n.startswith('test_')]:
    setattr(Jobs, _name, None)


class Pairing(unittest.TestCase):
    """dt_pair with announceAfter and a simulated PS5 on 127.0.0.1."""

    def setUp(self):
        from poc import dt_pair
        self.dt_pair = dt_pair
        self.ps5 = tm.ps5_socket()
        self.addCleanup(self.ps5.close)
        self.free = tm.free_ports(2)
        self.status = []
        patcher = patch.object(dt_pair, 'emit', side_effect=lambda kind, **v: self.status.append((kind, v)))
        patcher.start()
        self.addCleanup(patcher.stop)

    def announcers_alive(self):
        return [t for t in threading.enumerate() if t.is_alive() and getattr(t, '_target', None) is self.dt_pair.announce]

    def test_no_search_announces_after_the_wait_and_pairs(self):
        oracle = tm.fake_oracle(tm.KEY, tm.NONCE)
        self.addCleanup(oracle.close)
        seen, errors = {}, []

        def ps5():
            try:
                self.ps5.settimeout(0.6)        # nothing before the wait is over
                try:
                    self.ps5.recvfrom(4096)
                    errors.append('announced before the wait')
                except socket.timeout:
                    pass
                self.ps5.settimeout(20)
                tm.be_the_ps5(self.ps5, tm.KEY, tm.NONCE, tm.PREFIX, tm.HOST_ID, seen)
            except Exception as e:      # noqa: BLE001
                errors.append(repr(e))
        threading.Thread(target=ps5, daemon=True).start()
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / 'pairing.bin'
            t0 = time.monotonic()
            self.dt_pair.pair(opts(self.free, announceAfter=1.5, prefixPath=str(dest),
                                   oraclePort=oracle.getsockname()[1]))
            self.assertEqual(dest.read_bytes(), tm.PREFIX)
        self.assertEqual(errors, [])
        self.assertGreaterEqual(time.monotonic() - t0, 1.5)
        self.assertEqual(seen, {'sender': self.free[0], 'port': self.free[1]})
        said = [v['message'] for k, v in self.status if k == 'status']
        self.assertTrue(any(m.startswith('No search from the PS5 reached this computer in 1.5 s: announcing Save Garage '
                                         'Pairing to the PS5 at 127.0.0.1 from 127.0.0.1') for m in said), said)
        self.assertIn(('paired', {}), self.status)
        self.assertFalse(self.announcers_alive())

    def test_a_search_first_is_answered_as_before_and_nothing_is_announced(self):
        later(0.2, lambda: self.ps5.sendto(SEARCH, ('127.0.0.1', self.free[0])))
        with self.assertRaises(TimeoutError) as caught:
            self.dt_pair.pair(opts(self.free, announceAfter=0.8, duration=3))
        self.assertIn("the PS5's search reached this computer", str(caught.exception))
        self.assertNotIn('announced', str(caught.exception))
        self.ps5.settimeout(1)
        answer, sender = self.ps5.recvfrom(4096)            # the search's answer
        self.assertTrue(answer.startswith(b'HTTP/1.1 200 Ok\n'))
        self.assertEqual(sender[1], self.free[0])
        self.ps5.settimeout(0.5)
        with self.assertRaises(socket.timeout):             # and only that: no announcing after the wait
            self.ps5.recvfrom(4096)
        self.assertFalse([v for k, v in self.status if 'announcing' in v.get('message', '')])

    def test_a_search_after_the_announcing_started_stops_it(self):
        done = threading.Event()

        def ps5():
            self.ps5.settimeout(10)
            self.ps5.recvfrom(4096)                         # an announcement
            self.ps5.sendto(SEARCH, ('127.0.0.1', self.free[0]))
            time.sleep(0.8)
            drain(self.ps5)                                 # the search's answer and what was on its way
            done.set()
        threading.Thread(target=ps5, daemon=True).start()
        alive = []
        pairing = threading.Thread(target=lambda: self.assertRaises(
            TimeoutError, self.dt_pair.pair, opts(self.free, announceAfter=0.3, duration=6)), daemon=True)
        pairing.start()
        self.assertTrue(done.wait(15))
        alive.append(bool(self.announcers_alive()))
        self.ps5.settimeout(2.5)
        with self.assertRaises(socket.timeout):             # no more announcements while the pairing still listens
            self.ps5.recvfrom(4096)
        pairing.join(10)
        self.assertEqual(alive, [False])

    def test_a_search_from_another_address_changes_nothing(self):
        other = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(other.close)
        try:
            other.bind(('127.0.0.2', 0))
        except OSError:
            self.skipTest('no 127.0.0.2 on this system')
        later(0.2, lambda: other.sendto(SEARCH, ('127.0.0.1', self.free[0])))
        with self.assertRaises(TimeoutError) as caught:
            self.dt_pair.pair(opts(self.free, ps5Ip='127.0.0.1', announceAfter=0.5, duration=4))
        self.assertIn('no search from the PS5 reached this computer; Save Garage announced itself to the PS5 at '
                      '127.0.0.1', str(caught.exception))
        other.settimeout(0.3)
        with self.assertRaises(socket.timeout):             # the impostor got no answer
            other.recvfrom(4096)
        self.ps5.settimeout(1)
        self.assertTrue(self.ps5.recvfrom(4096)[0].startswith(b'HTTP/1.1 200 Ok\n'))  # the console was announced to

    def test_announce_after_is_checked(self):
        self.assertIsNone(self.dt_pair.announce_after({}))
        self.assertEqual(self.dt_pair.announce_after({'announceAfter': 10}), 10.0)
        for bad in ('soon', -1, 601):
            with self.assertRaises(ValueError):
                self.dt_pair.announce_after({'announceAfter': bad})

    def test_windows_connection_reset_on_the_search_socket_is_passed_over(self):
        """The first receive on the search socket fails as Windows reports an announcement's "port unreachable"; the
        search behind it is still answered."""
        real = socket.socket
        failed = []

        class WindowsUDP(real):
            def recvfrom(self, *a):
                if self.type == socket.SOCK_DGRAM and not failed:
                    failed.append(1)
                    raise ConnectionResetError(10054, 'An existing connection was forcibly closed by the remote host')
                return super().recvfrom(*a)
        later(0.3, lambda: self.ps5.sendto(SEARCH, ('127.0.0.1', self.free[0])))
        with patch.object(self.dt_pair.socket, 'socket', WindowsUDP), self.assertRaises(TimeoutError) as caught:
            self.dt_pair.pair(opts(self.free, announceAfter=5, duration=2))
        self.assertEqual(failed, [1])
        self.assertIn("the PS5's search reached this computer", str(caught.exception))

    def test_send_past_resets(self):
        for mod in ('dt_pair', 'dt_source'):
            fn = __import__('poc.' + mod, fromlist=['x']).send_past_resets
            sock = Mock()
            sock.sendto.side_effect = [ConnectionResetError(), None]
            fn(sock, b'x', ('127.0.0.1', 1))
            self.assertEqual(sock.sendto.call_count, 2)
            sock = Mock()
            sock.sendto.side_effect = ConnectionResetError()
            fn(sock, b'x', ('127.0.0.1', 1))                # left, never raised
            sock = Mock()
            sock.sendto.side_effect = PermissionError()
            with self.assertRaises(PermissionError):         # anything else as before
                fn(sock, b'x', ('127.0.0.1', 1))


# advertise() runs for the life of the send tool, so each case is a process of its own
ADVERTISE = r'''
import json, os, socket, sys, threading, time
import test_mobile_engine as tm
from poc import dt_source as dt
ps5 = tm.ps5_socket()
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); sock.bind(('127.0.0.1', 0))
searched = %r
if searched:
    dt.LAST_SEARCH[:] = [('127.0.0.1', ps5.getsockname()[1]), time.monotonic()]
t0 = time.monotonic()
th = threading.Thread(target=dt.advertise, args=(sock, '127.0.0.1', %r), daemon=True); th.start()
ps5.settimeout(6)
try:
    data = ps5.recvfrom(4096)[0]
    got = [round(time.monotonic() - t0, 2), data.startswith(b'HTTP/1.1 200 Ok\n') and b'host-name:' in data]
except socket.timeout:
    got = None
print(json.dumps({'got': got, 'alive': th.is_alive()}))
'''


class SendBack(unittest.TestCase):
    def advertise(self, searched, after):
        return tm.run_python({}, 'sys.path.insert(0, %r)\n' % str(HERE) + ADVERTISE % (searched, after), timeout=60)

    def test_no_search_announces_after_the_wait(self):
        out = self.advertise(False, 1.5)
        self.assertIsNotNone(out['got'])
        self.assertGreaterEqual(out['got'][0], 1.5)
        self.assertTrue(out['got'][1])
        self.assertTrue(out['alive'])

    def test_a_search_first_means_no_announcing(self):
        out = self.advertise(True, 1.0)
        self.assertEqual(out, {'got': None, 'alive': False})

    def test_no_wait_is_the_mac_as_before(self):
        out = self.advertise(False, 0)
        self.assertLess(out['got'][0], 1.5 + 1.0)
        self.assertTrue(out['alive'])

    def test_announce_delay(self):
        from poc import dt_source as dt
        for value, want in (('', 0.0), ('10', 10.0), ('x', 0.0), ('-3', 0.0), ('9999', 600.0)):
            with patch.dict(os.environ, {'DT_ANNOUNCE_AFTER': value}):
                self.assertEqual(dt.announce_delay(), want)

    def test_discovery_server_passes_over_a_connection_reset(self):
        """Windows: the search socket's receive fails once with WSAECONNRESET; the server goes on and answers."""
        from poc import dt_source as dt

        class Stop(BaseException):
            pass
        sock = Mock()
        sock.recvfrom.side_effect = [ConnectionResetError(10054, 'reset'), (SEARCH, ('127.0.0.1', 50001)), Stop()]
        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {'DT_CONSOLE_IP': ''}))
            stack.enter_context(patch.object(dt, 'listen_socket', return_value=sock))
            stack.enter_context(patch.object(dt, 'LAST_SEARCH', [None, 0.0]))
            stack.enter_context(patch('sys.stdout', new=__import__('io').StringIO()))
            with self.assertRaises(Stop):
                dt.discovery_server(1006)
        sock.sendto.assert_called_once_with(dt.srch_response(), ('127.0.0.1', 50001))

    def test_discovery_server_starts_advertise_with_the_wait(self):
        from poc import dt_source as dt

        class Stop(BaseException):
            pass
        sock = Mock()
        sock.recvfrom.side_effect = Stop()
        started = []
        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {'DT_CONSOLE_IP': '127.0.0.1', 'DT_ANNOUNCE_AFTER': '10'}))
            stack.enter_context(patch.object(dt, 'listen_socket', return_value=sock))
            stack.enter_context(patch.object(dt, 'advertise', side_effect=lambda *a: started.append(a)))
            stack.enter_context(patch.object(dt, 'ADDRESS_PINNED', True))
            stack.enter_context(patch('sys.stdout', new=__import__('io').StringIO()))
            with self.assertRaises(Stop):
                dt.discovery_server(1006)
            for _ in range(50):
                if started:
                    break
                time.sleep(0.02)
        self.assertEqual(started, [(sock, '127.0.0.1', 10.0)])


if __name__ == '__main__':
    unittest.main()
