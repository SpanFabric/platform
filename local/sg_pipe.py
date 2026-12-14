"""Private inherited byte streams. Absolute deadlines cover the complete frame."""
import os
import select
import time

from envelope import HEADER, parse_header


def ready(fd, deadline, writing):
    left = deadline - time.monotonic()
    if left <= 0 or not any(select.select([] if writing else [fd],
                                          [fd] if writing else [], [], left)):
        raise TimeoutError("pipe deadline")


def exact(fd, n, deadline, allow_end=False):
    data = bytearray()
    while len(data) < n:
        ready(fd, deadline, False)
        try:
            part = os.read(fd, n-len(data))
        except BlockingIOError:
            continue
        if not part:
            if allow_end and not data:
                return None
            raise EOFError("truncated stream")
        data.extend(part)
    return bytes(data)


def receive(fd, number, deadline, expected=None):
    head = exact(fd, HEADER.size, deadline, expected is None)
    if head is None:
        return None
    name, n = parse_header(head, number, expected)
    return name, exact(fd, n, deadline)


def send(fd, packet, deadline):
    data = memoryview(packet)
    while data:
        ready(fd, deadline, True)
        try:
            n = os.write(fd, data)
        except BlockingIOError:
            continue
        if n <= 0:
            raise BrokenPipeError()
        data = data[n:]
