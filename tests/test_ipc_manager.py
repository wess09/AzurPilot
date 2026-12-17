"""Cross-process IPC without invoking a game or emulator."""
import multiprocessing as mp
import os
import queue
import unittest
from multiprocessing import AuthenticationError
from multiprocessing.managers import SyncManager

from module.runtime.ipc_manager import RuntimeIPC
from module.runtime.process_manager import _WorkerMessageQueue
from module.runtime.worker_events import ExitEvent, TaskEvent, WorkerResult


def _emit(log, preview, program, event):
    log.put(TaskEvent('run', 'synthetic'))
    preview.put_nowait({'runId': 'run', 'image': 'preview'})
    program.put_nowait({'runId': 'run', 'state': {'task': 'synthetic'}})
    if not event.wait(10):
        raise RuntimeError('missing update event')
    log.put(ExitEvent('run', WorkerResult.UPDATE))


def _publish_then_block(output, received):
    output.put('ready')
    # 可靠 put 在进程退出前已经完成；第二个 put 由于队列满而在服务端等待。
    output.put('queued')
    received.set()
    output.put('only unblocked when first item is consumed', timeout=1)


@unittest.skipUnless(os.name == 'nt', 'Windows uses the in-process broker')
class RuntimeIPCTests(unittest.TestCase):
    def keep_alive(self, target, *args):
        proc = mp.get_context('spawn').Process(target=target, args=args)
        proc.start()
        self.addCleanup(self.stop, proc)
        return proc

    @staticmethod
    def stop(proc):
        if proc.is_alive():
            proc.kill()
        proc.join(5)

    def test_spawn_queue_and_update_event_then_clean_reinitialization(self):
        for _ in range(2):
            manager = RuntimeIPC()
            try:
                log = _WorkerMessageQueue(manager.Queue())
                preview = manager.Queue(maxsize=2)
                program = manager.Queue(maxsize=2)
                update = manager.Event()
                proc = self.keep_alive(_emit, log, preview, program, update)
                self.assertEqual(TaskEvent('run', 'synthetic'), log.get(timeout=10))
                self.assertEqual({'runId': 'run', 'image': 'preview'}, preview.get(timeout=3))
                self.assertEqual({'runId': 'run', 'state': {'task': 'synthetic'}}, program.get(timeout=3))
                update.set()
                proc.join(10)
                self.assertEqual(0, proc.exitcode)
                self.assertEqual(ExitEvent('run', WorkerResult.UPDATE), log.get_nowait())
                with self.assertRaises(queue.Empty):
                    log.get_nowait()
            finally:
                manager.shutdown()
            self.assertFalse(manager._acceptor.is_alive())
            self.assertFalse(manager._handlers)
            manager.shutdown()

    def test_terminated_writer_does_not_poison_broker(self):
        manager = RuntimeIPC()
        self.addCleanup(manager.shutdown)
        old = manager.Queue(maxsize=1)
        received = mp.get_context('spawn').Event()
        proc = self.keep_alive(_publish_then_block, old, received)
        self.assertEqual('ready', old.get(timeout=10))
        self.assertTrue(received.wait(5))
        proc.kill()
        proc.join(5)
        self.assertFalse(proc.is_alive())
        self.assertEqual('queued', old.get(timeout=2))
        new = manager.Queue()
        new.put({'runId': 'new-run'})
        self.assertEqual({'runId': 'new-run'}, new.get(timeout=2))

    def test_transport_remains_local_and_authenticated(self):
        manager = RuntimeIPC()
        self.addCleanup(manager.shutdown)
        self.assertTrue(manager._address.startswith('\\\\.\\pipe\\'))
        client = SyncManager(address=manager._address, authkey=os.urandom(32))
        with self.assertRaises(AuthenticationError):
            client.connect()
        self.assertFalse(manager.Event().is_set())
