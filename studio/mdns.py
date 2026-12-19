# A tiny mDNS responder: answers "thymos.local" with this PC's current address, so the phone keeps one
# address (http://thymos.local:7860) while DHCP or a different Wi-Fi changes the IP. Standard library only.
# It answers only A (IPv4) questions for its own name and announces itself when an address appears.
import socket, struct, threading, time

GROUP, PORT, TTL = "224.0.0.251", 5353, 120

def local_ips():
    """Every IPv4 of this PC except loopback (re-read periodically: networks come and go)."""
    ips = set()
    try:
        for ai in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(ai[4][0])
    except OSError:
        pass
    try:                                          # the default route's address, in case the hostname lookup is stale
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
            so.connect(("10.255.255.255", 1)); ips.add(so.getsockname()[0])
    except OSError:
        pass
    return {ip for ip in ips if not ip.startswith(("127.", "169.254.", "0."))}

def ip_for(peer):
    """Our address on the interface that reaches `peer` (the phone gets the IP of its own network)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
            so.connect((peer, PORT)); return so.getsockname()[0]
    except OSError:
        return None

def read_name(buf, off):
    """DNS name at `off` (follows compression pointers); returns (lowercase name, offset after it)."""
    labels, end, jumps = [], None, 0
    while True:
        n = buf[off]
        if n & 0xC0 == 0xC0:
            if end is None: end = off + 2
            off = ((n & 0x3F) << 8) | buf[off + 1]; jumps += 1
            if jumps > 20: raise ValueError("loop")
            continue
        off += 1
        if n == 0: break
        labels.append(buf[off:off + n].decode("utf-8", "replace")); off += n
    return ".".join(labels).lower(), (end if end is not None else off)

def encode_name(name):
    return b"".join(bytes([len(p)]) + p for p in (l.encode() for l in name.split("."))) + b"\0"

class Responder:
    def __init__(self, name="thymos", log=print):
        self.name = name.lower().removesuffix(".local") + ".local"
        self.log, self.joined, self.sock = log, set(), None

    def start(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)   # Windows' own mDNS service shares port 5353
        s.bind(("", PORT))
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        self.sock = s
        self.refresh()
        threading.Thread(target=self._serve, daemon=True).start()
        threading.Thread(target=self._watch, daemon=True).start()
        return self

    def refresh(self):
        """Join the mDNS group on every new address and announce the name there."""
        for ip in local_ips() - self.joined:
            try:
                self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                                     socket.inet_aton(GROUP) + socket.inet_aton(ip))
            except OSError as e:
                if getattr(e, "winerror", None) != 10048 and e.errno not in (98, 48): continue   # 10048/98: already joined
            self.joined.add(ip)
            self.log(f"mDNS: {self.name} -> {ip}")
            threading.Thread(target=self._announce, args=(ip,), daemon=True).start()

    def _announce(self, ip):
        for _ in range(2):                            # RFC 6762: unsolicited answer, repeated after a second
            self._send(self._answer(ip), (GROUP, PORT), ip); time.sleep(1)

    def _watch(self):
        while True:
            time.sleep(10)
            try:
                self.joined &= local_ips()            # a network that comes back is joined and announced again
                self.refresh()
            except Exception as e: self.log("mDNS:", e)

    def _answer(self, ip, qid=0, question=b""):
        rr = encode_name(self.name) + struct.pack(">HHIH", 1, 0x8001, TTL, 4) + socket.inet_aton(ip)  # A, IN + cache-flush
        return struct.pack(">HHHHHH", qid, 0x8400, 1 if question else 0, 1, 0, 0) + question + rr

    def _send(self, pkt, addr, ip):
        try:
            self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
            self.sock.sendto(pkt, addr)
        except OSError:
            pass

    def _serve(self):
        while True:
            try:
                buf, (src, sport) = self.sock.recvfrom(9000)
                self._handle(buf, src, sport)
            except Exception:
                continue

    def _handle(self, buf, src, sport):
        if len(buf) < 12: return
        qid, flags, qd = struct.unpack(">HHH", buf[:6])
        if flags & 0x8000: return                    # a response, not a question
        off = 12
        for _ in range(qd):
            start = off
            name, off = read_name(buf, off)
            qtype, qclass = struct.unpack(">HH", buf[off:off + 4]); off += 4
            if name != self.name or qtype not in (1, 255): continue    # A or ANY
            ip = ip_for(src)
            if not ip: return
            if sport != PORT:                        # legacy one-shot query (e.g. dig -p 5353): reply directly, echo the question
                q = encode_name(self.name) + struct.pack(">HH", qtype, qclass & 0x7FFF)
                self._send(self._answer(ip, qid, q), (src, sport), ip)
            elif qclass & 0x8000:                    # "QU": the asker wants a unicast reply
                self._send(self._answer(ip), (src, PORT), ip)
            else:
                self._send(self._answer(ip), (GROUP, PORT), ip)
            return

def start(name="thymos", log=print):
    try:
        return Responder(name, log).start()
    except OSError as e:
        log(f"mDNS: не удалось открыть порт {PORT}: {e}"); return None

if __name__ == "__main__":                          # manual test: python mdns.py, then resolve thymos.local from another device
    start(); print("Ctrl+C — выход")
    while True: time.sleep(3600)
