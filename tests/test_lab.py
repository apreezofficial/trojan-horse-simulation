import hashlib
import json
import queue
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import lab
import server


class GameTests(unittest.TestCase):
    def test_all_winning_lines(self):
        for line in ((0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)):
            for player in ('X', 'O'):
                board = [''] * 9
                for i in line:
                    board[i] = player
                self.assertEqual(lab.outcome(board), player)

    def test_draw_and_incomplete(self):
        self.assertEqual(lab.outcome(list('XOXXOOOXX')), 'Draw')
        self.assertIsNone(lab.outcome([''] * 9))


class TransferTests(unittest.TestCase):
    def test_failure_logged_and_stoppable(self):
        with tempfile.TemporaryDirectory() as folder:
            events = queue.Queue()
            worker = lab.TransferWorker(events, Path(folder))
            def fail(*args, **kwargs):
                worker.stop.set()
                raise OSError('simulated offline')
            with patch.object(lab, 'request', fail):
                worker.run()
            self.assertTrue(any('FAILED' in x and 'simulated offline' in x for x in list(events.queue)))

    def test_low_speed_defers_upload(self):
        with tempfile.TemporaryDirectory() as folder:
            worker = lab.TransferWorker(queue.Queue(), Path(folder), minimum_mbps=float('inf'))
            def probe(*args, **kwargs):
                worker.stop.set()
                return b'X' * 262144
            with patch.object(lab, 'request', side_effect=probe) as mocked:
                worker.run()
                self.assertEqual(mocked.call_count, 1)
            self.assertTrue(any('deferred' in x for x in list(worker.events.queue)))

    def test_real_http_transfer_and_rejection(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            receiver = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
            thread = threading.Thread(target=receiver.serve_forever, daemon=True)
            thread.start()
            try:
                with patch.object(lab, 'SERVER', 'http://127.0.0.1:%d' % receiver.server_port), patch.object(server, 'RECEIVED', root / 'received'):
                    worker = lab.TransferWorker(queue.Queue(), root / 'samples')
                    lab.prepare_samples(worker.directory)
                    thread_worker = threading.Thread(target=worker.sync_once)
                    thread_worker.start()
                    thread_worker.join(4)
                    worker.stop.set()
                    thread_worker.join(4)
                    self.assertFalse(thread_worker.is_alive())
                    for name, content in lab.SAMPLES.items():
                        self.assertEqual((root / 'received' / name).read_bytes(), content)
                    worker.stop.clear()
                    updated = lab.dummy_png((9, 8, 7))
                    (worker.directory / 'dummy-red.png').write_bytes(updated)
                    added = lab.dummy_png((20, 30, 40))
                    (worker.directory / 'dummy-extra.png').write_bytes(added)
                    with patch.object(lab, 'request', wraps=lab.request) as tracked:
                        worker.sync_once()
                        uploads = [call.args[0] for call in tracked.call_args_list if call.args[0].startswith('/upload/')]
                    self.assertEqual(uploads, ['/upload/dummy-extra.png', '/upload/dummy-red.png'])
                    self.assertEqual((root / 'received' / 'dummy-red.png').read_bytes(), updated)
                    self.assertEqual((root / 'received' / 'dummy-extra.png').read_bytes(), added)
                    import urllib.error
                    with self.assertRaises(urllib.error.HTTPError):
                        lab.request('/upload/private.png', b'not a fixture')
            finally:
                receiver.shutdown()
                receiver.server_close()
                thread.join()

    def test_persisted_hashes_changes_and_failed_receipts(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            lab.prepare_samples(directory)
            calls = []
            fail = [False]
            def endpoint(path, data=None, headers=None):
                if path == '/probe':
                    return b'X' * 262144
                calls.append(path)
                if fail[0]:
                    raise OSError('simulated offline upload')
                return json.dumps({'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}).encode()
            def worker():
                return lab.TransferWorker(queue.Queue(), directory)
            with patch.object(lab, 'request', side_effect=endpoint):
                worker().sync_once()
                self.assertEqual(len(calls), 3)
                state = json.loads((directory / '.xo-sync-state.json').read_text())
                self.assertIn('uploaded_at', state['files']['dummy-red.png'])
                # New worker proves state survives restart. No network request at all.
                with patch.object(lab, 'request') as untouched:
                    worker().sync_once()
                    untouched.assert_not_called()
                (directory / 'dummy-red.png').write_bytes(lab.dummy_png((1, 2, 3)))
                worker().sync_once()
                self.assertEqual(calls[3:], ['/upload/dummy-red.png'])
                (directory / 'dummy-new.png').write_bytes(lab.dummy_png((4, 5, 6)))
                fail[0] = True
                worker().sync_once()
                state = json.loads((directory / '.xo-sync-state.json').read_text())
                self.assertNotIn('dummy-new.png', state['files'])
                fail[0] = False
                worker().sync_once()
                self.assertEqual(calls[-2:], ['/upload/dummy-new.png'] * 2)

    def test_continuous_monitor_survives_initial_sync(self):
        with tempfile.TemporaryDirectory() as folder:
            worker = lab.TransferWorker(queue.Queue(), Path(folder), interval=0.01)
            scans = []
            def scan():
                scans.append(1)
                if len(scans) == 3:
                    worker.stop.set()
            with patch.object(worker, 'sync_once', side_effect=scan):
                worker.run()
            self.assertEqual(len(scans), 3)

    def test_modified_sample_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path / 'dummy-red.png').write_bytes(b'personal data')
            with self.assertRaises(ValueError):
                lab.prepare_samples(path)


if __name__ == '__main__':
    unittest.main(verbosity=2)
