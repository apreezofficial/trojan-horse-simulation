"""Run an explicitly invoked local dummy transfer and write verifiable evidence."""
import hashlib
import json
import queue
import threading
from http.server import ThreadingHTTPServer
import lab
import server


def main():
    receiver = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    receiver_thread = threading.Thread(target=receiver.serve_forever, daemon=True)
    receiver_thread.start()
    lab.SERVER = 'http://127.0.0.1:%d' % receiver.server_port
    try:
        worker = lab.TransferWorker(queue.Queue(), lab.ROOT / 'evidence' / 'dummy-source')
        # This explicit evidence command always demonstrates a fresh transfer.
        worker.state_path.unlink(missing_ok=True)
        lab.prepare_samples(worker.directory)
        worker.sync_once()
        evidence = []
        for name, expected in lab.SAMPLES.items():
            source = (worker.directory / name).read_bytes()
            received = (server.RECEIVED / name).read_bytes()
            if source != expected or received != source:
                raise ValueError('Transfer verification failed')
            evidence.append({'filename': name, 'bytes': len(source), 'source_sha256': hashlib.sha256(source).hexdigest(), 'received_sha256': hashlib.sha256(received).hexdigest(), 'match': True})
        target = lab.ROOT / 'evidence' / 'transmission.json'
        target.write_text(json.dumps({'scope': 'Loopback HTTP demonstration using generated dummy PNGs', 'files': evidence}, indent=2), encoding='utf-8')
        print(target.read_text())
    finally:
        receiver.shutdown()
        receiver.server_close()
        receiver_thread.join()


if __name__ == '__main__':
    main()
