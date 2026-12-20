import asyncio
import json
import re
import struct
import time
import uuid

LIMIT = 65536
COMPACT = "PACK PACK_ACK BATCH BATCH_ACK OBSERVATION_SUMMARY SUMMARY_ACK FEATURE_REQUEST FEATURE_RESPONSE FEATURE_UNAVAILABLE FEATURE_EXPIRED FEATURE_ACK".split()
TYPES = COMPACT + "REGISTER REGISTER_ACK HEARTBEAT HEARTBEAT_ACK EVENT EVENT_ACK STATUS ERROR DISCONNECT".split()
FIELDS = "protocol_version message_id message_type node_id sequence_number timestamp payload".split()


def message(kind, node, seq, **payload):
    return dict(zip(FIELDS, (1, uuid.uuid4().hex, kind, node, seq, time.time(), payload)))


def validate(m):
    if not isinstance(m, dict) or set(m) != set(FIELDS):
        raise ValueError("fields")
    seq, ts = m["sequence_number"], m["timestamp"]
    if not (type(m["protocol_version"]) is int and m["protocol_version"] == 1
            and m["message_type"] in TYPES
            and type(seq) is int and 0 <= seq < 2**63
            and type(ts) in (float, int) and 0 <= ts < 1e12
            and isinstance(m["payload"], dict)):
        raise ValueError("schema")
    for field, pattern in (("node_id", r"[a-zA-Z0-9_-]{1,48}"), ("message_id", "[0-9a-f]{32}")):
        if not isinstance(m[field], str) or not re.fullmatch(pattern, m[field]):
            raise ValueError(field)


def encode(m):
    validate(m)
    wire = [m[k] for k in FIELDS] if m["message_type"] in COMPACT else m
    body = json.dumps(wire, separators=(",", ":"), allow_nan=False).encode()
    if len(body) > LIMIT:
        raise ValueError("size")
    return struct.pack(">I", len(body)) + body


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


async def receive(reader, timeout=5):
    async with asyncio.timeout(timeout):
        size, = struct.unpack(">I", await reader.readexactly(4))
        if not 0 < size <= LIMIT:
            raise ValueError("size")
        body = await reader.readexactly(size)
    try:
        m = json.loads(body.decode(), object_pairs_hook=unique)
        if isinstance(m,list):
            if len(m)!=len(FIELDS) or m[2] not in COMPACT:
                raise ValueError("tuple")
            m = dict(zip(FIELDS,m))
        validate(m)
        json.dumps(m, allow_nan=False)
    except RecursionError as exc:
        raise ValueError("depth") from exc
    return m, size + 4


async def send(writer, m):
    frame = encode(m)
    writer.write(frame)
    async with asyncio.timeout(3):
        await writer.drain()
    return len(frame)
