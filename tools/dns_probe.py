#!/usr/bin/env python3
"""dns_probe.py: interroga un server DNS e stampa le risposte (nome, tipo, A/PTR, TTL).

Utile per diagnosticare cosa risponde il router (es. FritzBox) su nomi mDNS.
Parametri: --server (default 169.254.1.1) --names n1 n2 ... [--count N] [--interval S]
Uso: python3 tools/dns_probe.py --names test.a.b test.a.b.local
     python3 tools/dns_probe.py --names zebra123.qqq.wild --count 10 --interval 6
"""

import argparse
import socket
import struct
import sys
import time


def build_query(name, qtype):
    pkt = b"\x12\x34" + struct.pack(">HHHHH", 0x0100, 1, 0, 0, 0)
    pkt += b"".join(bytes([len(l)]) + l.encode() for l in name.split(".")) + b"\x00"
    return pkt + struct.pack(">HH", qtype, 1)


def dec_name(data, i):
    parts = []
    while True:
        l = data[i]
        if l & 0xC0:
            return parts, i + 2
        i += 1
        if l == 0:
            break
        parts.append(data[i:i + l].decode("latin-1"))
        i += l
    return parts, i


def parse(data):
    flags = struct.unpack(">H", data[2:4])[0]
    an = struct.unpack(">H", data[6:8])[0]
    j = 12
    while data[j] != 0:
        if data[j] & 0xC0:
            j += 2
            break
        j += data[j] + 1
    if not (data[j] & 0xC0):
        j += 1
    j += 4
    out = []
    for _ in range(an):
        nm, j = dec_name(data, j)
        rtype, _, ttl, rdlen = struct.unpack(">HHIH", data[j:j + 10])
        j += 10
        if rtype == 1:
            out.append(f"A={'.'.join(nm)} {socket.inet_ntoa(data[j:j + rdlen])} ttl={ttl}")
        elif rtype == 12:
            rd, _ = dec_name(data, j)
            out.append(f"PTR {'.'.join(rd)} ttl={ttl}")
        else:
            out.append(f"type={rtype} ttl={ttl}")
        j += rdlen
    return flags & 0xF, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="169.254.1.1")
    ap.add_argument("--names", nargs="+", required=True)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--interval", type=float, default=2.0)
    a = ap.parse_args()
    for i in range(a.count):
        for n in a.names:
            for qtype, label in ((1, "A"), (12, "PTR")):
                try:
                    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    s.settimeout(2)
                    s.sendto(build_query(n, qtype), (a.server, 53))
                    data, _ = s.recvfrom(4096)
                    rcode, ans = parse(data)
                    print(f"[{i + 1}/{a.count}] {n} {label}: rcode={rcode} {'; '.join(ans)}")
                except socket.timeout:
                    print(f"[{i + 1}/{a.count}] {n} {label}: timeout")
        if i + 1 < a.count:
            time.sleep(a.interval)
    return 0


if __name__ == "__main__":
    sys.exit(main())