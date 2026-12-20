"""A fixed, finite set of lab checks. No user-supplied destinations."""
import asyncio
import socket
import json


async def exchange(name, port, data, expected):
    async with asyncio.timeout(7):
        reader, writer = await asyncio.open_connection(name, port)
        try:
            writer.write(data)
            await writer.drain()
            writer.write_eof()
            response = await reader.read()
            if response != expected:
                raise RuntimeError(name)
            return [name, len(data), len(response)]
        finally:
            writer.close()


async def check():
    header = b"HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: 6\r\n\r\n"
    rows = await asyncio.gather(
        exchange("http", 8080, b"GET /health HTTP/1.0\r\n\r\n", header+b"Ready\n"),
        exchange("http", 8080, b"HEAD / HTTP/1.0\r\n\r\n", header),
        exchange("ssh", 2222, b"SSH-2.0-Lab\r\n", b"SSH-2.0-Spectre\r\n"),
        exchange("ftp", 2121, b"NOOP\r\nSYST\r\nQUIT\r\n", b"220 Ready\r\n200 OK\r\n215 UNIX\r\n221 Bye\r\n"),
        exchange("tcp", 9000, b"one\ntwo\n", b"ACK\nACK\n"))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        sent = udp.sendto(b"lab", ("udp", 9001))
        rows.append(["udp", sent, 0])
    print(json.dumps(rows))


if __name__ == "__main__":
    asyncio.run(check())
