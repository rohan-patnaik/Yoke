"""Opt-in, process-lifetime shortcut on Hyprland's Lua configuration."""

import json
from pathlib import Path
import secrets
import shlex
import socket
import struct
import os

import yoke


def send(name):
    if len(name) != 32 or any(c not in "0123456789abcdef" for c in name):
        raise ValueError("Invalid shortcut identifier.")
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.sendto(b"toggle", "\0yoke-" + name)


class Binding:
    def __init__(self, loop, toggle):
        self.name = secrets.token_hex(16)
        self.handle = "_yoke_" + self.name
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        self.sock.bind("\0yoke-" + self.name)
        self.loop, self.toggle = loop, toggle
        try:
            binds = self.bindings()
            if any(b["modmask"] == 68 and b["key"].upper() == "Y" for b in binds):
                raise ValueError("Super + Ctrl + Y is already in use.")
            path = str(Path(__file__).resolve().with_name("yoke"))
            cmd = json.dumps(shlex.join([path, "--toggle", self.name]), ensure_ascii=False)
            yoke.hypr("eval", f'{self.handle} = hl.bind("SUPER + CTRL + Y", hl.dsp.exec_cmd({cmd}), '
                      f'{{description="{self.handle}"}})')
            if not any(b.get("description") == self.handle for b in self.bindings()):
                raise ValueError("Hyprland could not register Super + Ctrl + Y.")
            loop.add_reader(self.sock, self.receive)
        except BaseException:
            self.close()
            raise

    @staticmethod
    def bindings():
        return json.loads(yoke.hypr("-j", "binds"))

    def receive(self):
        data, attrs, _, _ = self.sock.recvmsg(16, socket.CMSG_SPACE(12))
        for level, kind, payload in attrs:
            if level == socket.SOL_SOCKET and kind == socket.SCM_CREDENTIALS:
                if struct.unpack("3i", payload)[1] == os.getuid() and data == b"toggle":
                    self.toggle()

    def close(self):
        self.loop.remove_reader(self.sock)
        self.sock.close()
        key = self.handle
        yoke.hypr("eval", f"if {key} then {key}:unbind(); {key}=nil end")
