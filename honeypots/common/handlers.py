"""Restricted handlers. Only fixed categories leave this module."""
import re


async def http(s):
    line = await s.read(b"\r\n\r\n", 4096)
    first, *headers = line[:-4].split(b"\r\n")
    match = re.fullmatch(rb"(GET|HEAD) (/[!-~]*) HTTP/1\.[01]", first)
    valid = match and all(re.fullmatch(rb"[A-Za-z0-9-]+:[\t -~]*", h)
                          and h.lower().split(b":")[0] not in (b"content-length", b"transfer-encoding")
                          for h in headers)
    if match:
        path = match[2].split(b"?")[0]
        s.protocol.update(method=match[1].decode(), path=path.decode() if path in (b"/", b"/health") else "other")
    else:
        s.protocol["method"] = "other"
    status = b"200 OK" if valid else b"400 Bad Request"
    body = b"Ready\n" if valid else b""
    reply = b"HTTP/1.1 " + status + b"\r\nConnection: close\r\nContent-Length: %d\r\n\r\n" % len(body)
    await s.send(reply + (b"" if first.startswith(b"HEAD ") else body), status[:3].decode())
    if not valid:
        s.fail("invalid")


async def ssh(s):
    await s.send(b"SSH-2.0-Spectre\r\n", "banner")
    line = await s.read(b"\r\n", 255)
    s.protocol["length"] = len(line)
    if re.fullmatch(rb"SSH-2\.0-[!-~]+(?: [ -~]*)?\r\n", line):
        s.protocol["version"] = "2.0"
    else:
        s.fail("invalid")


FTP = {b"NOOP": (b"200 OK\r\n", "200-ftp"), b"SYST": (b"215 UNIX\r\n", "215"),
       b"QUIT": (b"221 Bye\r\n", "221")}


async def ftp(s):
    await s.send(b"220 Ready\r\n", "220")
    for _ in range(16):
        cmd = (await s.read(b"\r\n", 256))[:-2].upper()
        name = cmd.decode() if cmd in FTP else "other"
        s.protocol[name] = s.protocol.get(name, 0)+1
        if cmd not in FTP:
            s.fail("invalid")
            await s.send(b"502 Unsupported\r\n", "502")
            return
        await s.send(*FTP[cmd])
        if cmd == b"QUIT":
            s.reason = "quit"
            return
    s.fail("limit")


async def tcp(s):
    for _ in range(16):
        await s.read(b"\n", 1024)
        await s.send(b"ACK\n", "ack")
    s.reason = "limit"


HANDLERS = dict(http=http, ssh=ssh, ftp=ftp, tcp=tcp)
