"""Host the existing authenticated Queue/Event broker inside the WebUI."""

import multiprocessing
import os
import threading
import time
from multiprocessing.connection import Client
from multiprocessing.managers import SyncManager


class _InterruptibleConnection:
    """Let idle proxy threads finish when the owning WebUI closes."""

    def __init__(self, connection, stopping):
        self._connection = connection
        self._stopping = stopping

    def _ready(self):
        while not self._stopping.is_set():
            if self._connection.poll(0.2):
                return
        raise EOFError

    def recv(self):
        self._ready()
        return self._connection.recv()

    def recv_bytes(self, *args):
        self._ready()
        return self._connection.recv_bytes(*args)

    def __getattr__(self, name):
        return getattr(self._connection, name)


class RuntimeIPC:
    """Keep Manager proxy semantics without spawning a separate Python VM.

    Use the stdlib's default local named pipe/Unix socket, multiprocessing
    authkey, and original request handler. Unlike Server.serve_forever(),
    this acceptor doesn't mutate process-wide stdio or install process-wide
    manager state; shutdown explicitly wakes the listener.
    """

    def __init__(self):
        endpoint = SyncManager()
        self._server = endpoint.get_server()
        self._server.stop_event = threading.Event()
        self._address = self._server.address
        self._lock = threading.Lock()
        self._close_lock = threading.Lock()
        self._handlers = set()
        self._closed = False
        self._acceptor = threading.Thread(target=self._accept, name='ap-ipc', daemon=True)
        self._client = SyncManager(address=self._address, authkey=self._server.authkey)
        try:
            self._acceptor.start()
            self._client.connect()
        except BaseException:
            self.shutdown()
            raise

    def _accept(self):
        stopping = self._server.stop_event
        while not stopping.is_set():
            try:
                connection = self._server.listener.accept()
            except (OSError, EOFError):
                if stopping.is_set():
                    break
                # CPython's PipeListener can encounter an early disconnect.
                continue
            if stopping.is_set():
                connection.close()
                break
            thread = threading.Thread(target=self._handle, args=(connection,), daemon=True)
            with self._lock:
                self._handlers.add(thread)
            thread.start()

    def _handle(self, connection):
        try:
            self._server.handle_request(_InterruptibleConnection(connection, self._server.stop_event))
        finally:
            with self._lock:
                self._handlers.discard(threading.current_thread())

    def Queue(self, maxsize=0):
        return self._client.Queue(maxsize=maxsize)

    def Event(self):
        return self._client.Event()

    def shutdown(self):
        with self._close_lock:
            if self._closed:
                return
            self._closed = True
            self._server.stop_event.set()
            try:
                if self._acceptor.is_alive():
                    # Closing the listener alone does not reliably cancel accept()
                    # on Windows. This unauthenticated wake-up is never dispatched.
                    with Client(self._address):
                        pass
                    self._acceptor.join(timeout=3)
            finally:
                self._server.listener.close()
            with self._lock:
                handlers = tuple(self._handlers)
            deadline = time.monotonic() + 3
            for thread in handlers:
                thread.join(max(0, deadline - time.monotonic()))
            if self._acceptor.is_alive() or any(t.is_alive() for t in handlers):
                raise RuntimeError('IPC threads did not stop')


def create_runtime_ipc():
    """Use the in-process broker on Windows; keep the current POSIX backend."""
    if os.name == 'nt':
        return RuntimeIPC()
    return multiprocessing.Manager()
