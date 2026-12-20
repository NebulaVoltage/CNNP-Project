import asyncio
import json
import pytest

from honeypots.common.service import Service
from telemetry.events import Buffer, sizes, validate_event


def service(kind="udp"):
    s = Service(kind, kind)
    s.address = ["127.0.0.1", 9001 if kind == "udp" else 8080]
    return s


def test_buffer_and_schema():
    s = service()
    s.queue = Buffer(2)
    for _ in range(3):
        s.datagram_received(b"hello", ("127.0.0.1", 4000))
    q = s.queue
    assert q.dropped == 1 and q.age() >= 0
    assert len({e["event_id"] for _,e in q.items}) == 2
    e = q.items[0][1]
    validate_event(e, "udp", "udp")
    for key, size in sizes(e).items():
        data = q.group(e["event_id"], key)
        assert len(data) == size and json.loads(data) == e["groups"][key]
    for bad in (dict(bytes_received=-1), dict(protocol_valid=1), dict(label=True),
                dict(groups=e["groups"] | {"protocol":{"raw":"x"}}), dict(service_type="tcp")):
        with pytest.raises(ValueError):
            validate_event(e | bad, "udp", "udp")
    q.ack()
    q.ack()
    assert not q.ready.is_set()


def test_udp_limit():
    s = service()
    for _ in range(34):
        s.datagram_received(bytes(1025), ("127.0.0.1", 4000))
    assert s.queue.dropped == 2 and s.stats["invalid"] == 34
    assert s.stats["service_rx"] == 34*1025 and not s.stats["service_tx"]


@pytest.mark.parametrize("kind,request_data,error", [
    ("http", b"BAD\r\n\r\n", "invalid"),
    ("http", b"x"*4096, "limit"),
    ("http", b"GET /private?secret HTTP/1.0\r\n\r\n", None),
    ("ssh", b"BAD\r\n", "invalid"),
    ("ftp", b"UNKNOWN secret\r\n", "invalid"),
    ("tcp", b"x"*1024, "limit"),
    ("tcp", b"", "timeout")])
def test_socket(kind, request_data, error):
    async def run():
        s = service(kind)
        async with await asyncio.start_server(s.accept, "127.0.0.1", 0) as server:
            r,w = await asyncio.open_connection(*server.sockets[0].getsockname())
            w.write(request_data)
            await w.drain()
            reply = await asyncio.wait_for(r.read(), 6)
            w.close()
            await asyncio.wait_for(s.queue.ready.wait(), 1)
            event = s.queue.items[0][1]
            assert event["error_category"] == error
            assert event["bytes_received"] == len(request_data)
            assert event["bytes_transmitted"] == len(reply)
            assert "secret" not in str(event)
            if kind == "ftp":
                assert b"502" in reply
    asyncio.run(run())
