"""One synchronous issuer. The child and pipes are exclusively owned by this client."""
import os
import subprocess
import threading
import time

from envelope import UPLOAD_DRAW, require, request, unpack_response
from sg_pipe import receive, send


class Client:
    def __init__(self, command, env, log):
        self.lock = threading.Lock()
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=log, env=env, bufsize=0, close_fds=True)
        self.tx = self.process.stdin.fileno()
        self.rx = self.process.stdout.fileno()
        os.set_blocking(self.tx, False)
        os.set_blocking(self.rx, False)
        self.seq = 1
        self.session = self.pending = None
        self.last_epoch = self.last_id = self.caps = 0
        self.textures = {}
        self.dead = False

    def _accept(self, name, args, data):
        # Even a well-formed success must be possible in this conversation.
        if name == "open":
            require(not self.session and data[1] > self.last_epoch, "stale open")
            self.session = data[:2]
            self.last_epoch, self.caps = data[1:]
            self.last_id = 0
            return
        require(self.session == args[:2], "foreign success")
        if name in ("read", "cancel"):
            require(self.pending == args, "no matching submission")
            self.pending = None
            return
        require(not self.pending, "success while busy")
        if name == "close":
            self.session = None
            self.textures.clear()
            return
        key = args[2]
        if name == "create":
            require(key == self.last_id+1 and len(self.textures) < 2, "unexpected create")
            self.textures[key] = 0
            self.last_id = key
        elif name == "release":
            require(key in self.textures, "unexpected release")
            del self.textures[key]
        elif name in ("submit", "upload_draw"):
            require(self.textures.get(key) == args[3], "stale submission")
            self.textures[key] = data[0]
            self.pending = (*args[:3], data[0])

    def call(self, name, *args):
        with self.lock:
            require(not self.dead, "closed channel")
            require(name == "open" or self.session, "open required")
            require(name != "cancel" or self.caps & 8, "cancel disabled")
            require(name != "upload_draw" or self.caps & UPLOAD_DRAW, "upload_draw disabled")
            packet = request(name, self.seq, args)
            try:
                deadline = time.monotonic()+15
                send(self.tx, packet, deadline)
                _, body = receive(self.rx, self.seq, deadline, name)
                status, result = unpack_response(name, args, body)
                if not status:
                    self._accept(name, args, result)
                self.seq += 1
                if status in (21,25,26,28,29,30,49,50):
                    self._stop()
                return status, result
            except BaseException:
                # The host might already have mutated state. Never retransmit.
                self._stop()
                raise

    def _stop(self):
        self.dead = True
        self.process.stdin.close()
        self.process.stdout.close()
        try:
            return self.process.wait(timeout=13)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=3)
            raise

    def stop(self):
        with self.lock:
            return self._stop()
