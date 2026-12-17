"""One virtual pointer per gesture. Coordinates are checked by the caller."""

import os
import socket
import struct
import time
from contextlib import contextmanager


def packet(obj, op, *args):
    data = b"".join(
        arg if isinstance(arg, bytes) else struct.pack("=I", arg & 0xFFFFFFFF) for arg in args
    )
    return struct.pack("=II", obj, ((len(data) + 8) << 16) | op) + data


def read(sock, length):
    data = sock.recv(length, socket.MSG_WAITALL)
    if len(data) != length:
        raise ValueError("Wayland connection closed.")
    return data


def sync(sock, callback):
    sock.sendall(packet(1, 0, callback))
    while True:
        obj, code = struct.unpack("=II", read(sock, 8))
        size, op = code >> 16, code & 65535
        if size < 8 or size % 4:
            raise ValueError("Unexpected Wayland event.")
        event = read(sock, size - 8) if size > 8 else b""
        if obj == callback:
            return
        if obj == 1 and op == 0:
            raise ValueError("Wayland rejected this gesture.")
        if obj == 2 and op == 0:
            name, length = struct.unpack_from("=II", event)
            yield name, event[8 : 8 + length]


@contextmanager
def pointer():
    # Wayland core display=1, registry=2, manager=4, virtual pointer=5.
    name = b"zwlr_virtual_pointer_manager_v1\0"
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(1)
        sock.connect(os.path.join(os.environ["XDG_RUNTIME_DIR"], os.environ["WAYLAND_DISPLAY"]))
        sock.sendall(packet(1, 1, 2))
        interfaces = {interface: n for n, interface in sync(sock, 3)}
        if name not in interfaces:
            raise ValueError("The compositor has no virtual pointer.")
        sock.sendall(
            packet(2, 0, interfaces[name], len(name), name.ljust((len(name) + 3) & ~3, b"\0"), 1, 4)
            + packet(4, 0, 0, 5)
        )
        list(sync(sock, 6))

        def button(down):
            now = int(time.monotonic() * 1000)
            sock.sendall(packet(5, 2, now, 272, int(down)) + packet(5, 4))

        try:
            yield button
        finally:
            sock.sendall(packet(5, 8))
            list(sync(sock, 7))
