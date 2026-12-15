"""Local v1 profile. No transport or graphics decoding here."""
import json
from pathlib import Path
import struct

SPEC = json.loads(Path(__file__).with_name("profile.json").read_bytes())
HEADER = struct.Struct(SPEC["header"])
PREFIX = (SPEC["magic"].encode(), *SPEC["version"])
OPS = SPEC["operations"]
BY_ID = {op[0]: name for name, op in OPS.items()}
IMAGE = tuple(SPEC["image"])
CAPS = sum(SPEC["capabilities"].values())
MIN = SPEC["minimum"]
UPLOAD_DRAW = SPEC["capabilities"]["upload_draw"]
MAX_ID = SPEC["request_id"]["last"]


class ProtocolError(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise ProtocolError(reason)


def validate(name, args):
    if name == "open":
        allowed, required, device = args
        require(len(device) == 16 and any(device), "device UUID")
        require(required & ~allowed == 0 and required & ~CAPS == 0, "mandatory capability")
        require(allowed & MIN == MIN, "missing profile capability")
        return
    require(all(args[:2]), "null session")
    if name != "close":
        require(args[2], "null texture")
    if name == "create":
        require(args[3:] == IMAGE[:2], "texture bounds")
    if name == "submit":
        require(args[4] in SPEC["color"].values(), "unknown command")
    if name == "upload_draw":
        require(args[4:8] == IMAGE and args[8] in (0, 1), "upload layout")
        require(isinstance(args[9], (bytes, bytearray)) and len(args[9]) == 24 and
                isinstance(args[10], (bytes, bytearray)) and len(args[10]) == 16384,
                "upload payload size")
    if name in ("read", "cancel"):
        require(args[3], "zero ticket")


def header(name, number, length, reply):
    require(0 < number <= MAX_ID, "sequence exhausted")
    return HEADER.pack(*PREFIX, int(reply), OPS[name][0], number, length)


def parse_header(data, number, expected=None):
    magic, major, minor, direction, op, seq, length = HEADER.unpack(data)
    require((magic, major, minor) == PREFIX, "incompatible magic or protocol version")
    require(seq == number and seq > 0, "duplicate, gap or exhausted sequence")
    require(direction == int(expected is not None) and op in BY_ID, "direction or mandatory opcode")
    name = BY_ID[op]
    _, request, result, *_ = OPS[name]
    n = struct.calcsize(request)
    lengths = (n,)
    if expected is not None:
        require(name == expected, "mismatched operation")
        lengths = (1+n, 1+n+struct.calcsize(result))
    require(length in lengths and length <= SPEC["max_body"], "invalid body length")
    return name, length


def request(name, number, args):
    validate(name, args)
    body = struct.pack(OPS[name][1], *args)
    return header(name, number, len(body), False) + body


def unpack_request(name, body):
    args = struct.unpack(OPS[name][1], body)
    validate(name, args)
    return args


def check_result(name, args, status, result):
    require(status == 0 or status in OPS[name][5], "unexpected status")
    if status:
        require(not result, "error with payload")
    elif name == "open":
        offered, required, _ = args
        negotiated = result[2]
        legacy = (offered & CAPS) & ~UPLOAD_DRAW
        require(all(result[:2]) and negotiated & ~UPLOAD_DRAW == legacy and
                negotiated & ~offered == 0 and required & ~negotiated == 0,
                "session or negotiated caps")
    elif name in ("submit", "upload_draw"):
        require(result[0] == args[3]+1, "wrong generation")
    elif name == "read":
        require(result[:4] == IMAGE and len(result[4]) == 16384, "packed layout")


def response(name, number, body, args, status, result):
    check_result(name, args, status, result)
    extra = b"" if status else struct.pack(OPS[name][2], *result)
    payload = bytes([status]) + body + extra
    return header(name, number, len(payload), True) + payload


def unpack_response(name, args, body):
    echo = struct.pack(OPS[name][1], *args)
    require(body[1:1+len(echo)] == echo, "response binding")
    status = body[0]
    extra = body[1+len(echo):]
    fmt = OPS[name][2]
    require(len(extra) == (0 if status else struct.calcsize(fmt)), "result size")
    result = () if status else struct.unpack(fmt, extra)
    check_result(name, args, status, result)
    return status, result
