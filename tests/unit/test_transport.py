import asyncio
import struct
import pytest

from telemetry import protocol as p
from telemetry.server import Server


def test_framing():
    m = p.message("STATUS", "node", 0)
    frame = p.encode(m)
    assert struct.unpack(">I", frame[:4])[0] == len(frame)-4
    assert frame[4:].startswith(b'{"protocol_version":1,')


@pytest.mark.parametrize("change", [dict(protocol_version=2), dict(sequence_number=True),
                                    dict(message_type="BAD"), dict(payload=[]), dict(node_id="")])
def test_invalid(change):
    with pytest.raises(ValueError):
        p.encode(p.message("STATUS", "a", 1) | change)


def test_partial_and_multiple():
    async def run():
        r = asyncio.StreamReader()
        m = p.message("STATUS", "a", 1)
        frame = p.encode(m)
        task = asyncio.create_task(p.receive(r))
        for b in frame[:-1]:
            r.feed_data(bytes([b]))
            await asyncio.sleep(0)
            assert not task.done()
        r.feed_data(frame[-1:] + frame)
        assert await task == await p.receive(r) == (m, len(frame))
    asyncio.run(run())


@pytest.mark.parametrize("data", [struct.pack(">I", p.LIMIT+1), b"\\0"*4, struct.pack(">I", 2)+b"{}"])
def test_reject(data):
    async def run():
        r = asyncio.StreamReader()
        r.feed_data(data)
        with pytest.raises(ValueError):
            await p.receive(r)
    asyncio.run(run())


def test_sessions():
    async def run():
        app = Server()
        async with await asyncio.start_server(app.handle, "127.0.0.1", 0) as listener:
            async def connect(i):
                r, w = await asyncio.open_connection(*listener.sockets[0].getsockname())
                reg = p.message("REGISTER", str(i), 0, service="tcp")
                n = await p.send(w, reg)
                ack, size = await p.receive(r)
                assert ack["message_type"] == "REGISTER_ACK"
                return r, w, n, size, reg

            clients = await asyncio.gather(*(connect(i) for i in range(5)))
            assert len(app.nodes) == 5
            r, w, n, size, reg = clients[0]
            node = app.nodes["0"]
            hb = p.message("HEARTBEAT", "0", 1)
            n += await p.send(w, hb)
            ack, k = await p.receive(r)
            assert ack["message_type"] == "HEARTBEAT_ACK"
            assert node.heartbeat and node.framed_tx == size+k
            assert node.body_rx == n-8 and node.framed_rx == n
            await p.send(w, hb)
            assert (await p.receive(r))[0]["message_type"] == "ERROR"
            clients.append(await connect(0))
            clients.append(await connect(0))
            assert node.reconnects == 2 and len(app.nodes) == 5
            node.expire(node.tick+5, 6)
            assert node.state == "STALE"
            node.expire(node.tick+6, 6)
            assert node.state == "OFFLINE"
            for _, writer, *_ in clients:
                writer.close()
    asyncio.run(run())
