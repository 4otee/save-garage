import socket, sys, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor"))
from poc import dt_pair


class MultiNicPairingTests(unittest.TestCase):
    def test_recv_discovery_uses_pktinfo_destination_ip(self):
        pktinfo = b"\x02\x00\x00\x00" + socket.inet_aton("192.168.1.20") + socket.inet_aton("192.168.1.20")
        sock = mock.MagicMock()
        sock.recvmsg.return_value = (b"SRCH * HTTP/1.1", [(socket.IPPROTO_IP, socket.IP_PKTINFO, pktinfo)], 0, ("192.168.1.50", 1006))
        pkt, addr, reply_ip = dt_pair._recv_discovery(sock, "10.0.0.5", None)
        self.assertEqual(pkt, b"SRCH * HTTP/1.1")
        self.assertEqual(addr, ("192.168.1.50", 1006))
        self.assertEqual(reply_ip, "192.168.1.20")

    def test_recv_discovery_respects_pinned_bind_ip(self):
        pktinfo = b"\x02\x00\x00\x00" + socket.inet_aton("192.168.1.20") + socket.inet_aton("192.168.1.20")
        sock = mock.MagicMock()
        sock.recvmsg.return_value = (b"SRCH * HTTP/1.1", [(socket.IPPROTO_IP, socket.IP_PKTINFO, pktinfo)], 0, ("192.168.1.50", 1006))
        _, _, reply_ip = dt_pair._recv_discovery(sock, "10.0.0.5", "10.0.0.5")
        self.assertEqual(reply_ip, "10.0.0.5")


if __name__ == "__main__":
    unittest.main()
