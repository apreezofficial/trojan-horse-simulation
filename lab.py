"""Transparent, loopback-only classroom simulation. Standard library only."""
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
import struct
import threading
import time
import urllib.request
import zlib

ROOT = Path(__file__).resolve().parent
# Deliberately do not scan the real Pictures folder.
PICTURES = Path(os.environ.get('USERPROFILE', str(Path.home()))) / 'Pictures' / 'XO-Dummy-Lab'
SERVER = 'http://127.0.0.1:8765'
MAX_FILE = 1024 * 1024


def logger(name, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger(name)
    log.setLevel(logging.INFO)
    if not log.handlers:
        handler = logging.FileHandler(path, encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        log.addHandler(handler)
    return log


def dummy_png(color):
    def chunk(kind, data):
        return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data) & 0xffffffff)
    rows = (b'\x00' + bytes(color) * 64) * 64
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!2I5B', 64, 64, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b'')


SAMPLES = {'dummy-red.png': dummy_png((230, 70, 80)),
           'dummy-blue.png': dummy_png((50, 120, 230)),
           'dummy-green.png': dummy_png((60, 180, 110))}


def prepare_samples(directory=PICTURES):
    directory.mkdir(parents=True, exist_ok=True)
    for name, content in SAMPLES.items():
        target = directory / name
        if target.is_symlink():
            raise ValueError('Sample file must not be a symbolic link: ' + name)
        if not target.exists():
            target.write_bytes(content)
        else:
            validate_dummy(name, target.read_bytes())


def validate_dummy(name, data):
    """Only our canonical solid-colour generated PNGs, never personal photos."""
    if not re.fullmatch(r'dummy-[a-z0-9-]{1,48}\.png', name):
        raise ValueError('Use a dummy-*.png fixture name')
    if len(data) > MAX_FILE or len(data) < 45:
        raise ValueError('Invalid dummy size')
    # The generator writes one IHDR then one IDAT. Bound decompression.
    size = struct.unpack('!I', data[33:37])[0]
    if data[37:41] != b'IDAT' or size > MAX_FILE:
        raise ValueError('Not a generated fixture')
    decoder = zlib.decompressobj()
    raw = decoder.decompress(data[41:41 + size], 64 * 193 + 1)
    if len(raw) != 64 * 193 or not decoder.eof:
        raise ValueError('Invalid fixture pixels')
    if data != dummy_png(tuple(raw[1:4])):
        raise ValueError('Only generated solid-colour dummy PNGs are allowed')


def request(path, data=None, headers=None):
    # Bypass system proxies: all traffic remains on loopback.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(SERVER + path, data=data, headers=headers or {})
    with opener.open(req, timeout=3) as response:
        return response.read(MAX_FILE + 1)


class TransferWorker:
    def __init__(self, events, directory=PICTURES, minimum_mbps=0.1, interval=5, state_path=None):
        self.events = events
        self.directory = Path(directory)
        self.minimum_mbps = minimum_mbps
        self.interval = interval
        self.stop = threading.Event()
        self.state_path = Path(state_path) if state_path else self.directory / '.xo-sync-state.json'
        self.log = logger('client', ROOT / 'logs' / 'activity.log')

    def report(self, message):
        self.log.info(message)
        self.events.put(message)

    def load_state(self):
        if not self.state_path.exists():
            return {}
        try:
            state = json.loads(self.state_path.read_text(encoding='utf-8'))
            if state.get('endpoint') == SERVER and isinstance(state.get('files'), dict):
                return state['files']
        except (ValueError, OSError) as error:
            self.report('State unavailable; will reverify uploads: ' + str(error))
        return {}

    def save_state(self, sent):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.state_path.with_suffix('.tmp')
        temporary.write_text(json.dumps({'endpoint': SERVER, 'files': sent}, indent=2), encoding='utf-8')
        temporary.replace(self.state_path)

    def sync_once(self):
        sent = self.load_state()
        pending = []
        for path in sorted(self.directory.glob('dummy-*.png')):
            try:
                if path.is_symlink():
                    raise ValueError('Symbolic links are forbidden')
                with path.open('rb') as stream:
                    data = stream.read(MAX_FILE + 1)
                validate_dummy(path.name, data)
                digest = hashlib.sha256(data).hexdigest()
                if sent.get(path.name, {}).get('sha256') != digest:
                    pending.append((path.name, data, digest))
            except Exception as error:
                self.report('FAILED filename=%s: %s' % (path.name, error))
        if not pending:
            self.report('No new or changed dummy pictures; monitoring continues.')
            return
        start = time.perf_counter()
        probe = request('/probe')
        elapsed = max(time.perf_counter() - start, 0.000001)
        if len(probe) != 262144:
            raise ValueError('Invalid server probe')
        mbps = len(probe) * 8 / elapsed / 1_000_000
        self.report('Network UP (local server); measured download %.2f Mbps' % mbps)
        if mbps < self.minimum_mbps:
            self.report('Transfer deferred: speed below %.2f Mbps' % self.minimum_mbps)
            return
        for name, data, digest in pending:
            if self.stop.is_set():
                break
            try:
                self.report('Reading new/changed dummy picture: ' + name)
                receipt = json.loads(request('/upload/' + name, data, {'Content-Type': 'image/png'}))
                if receipt.get('sha256') != digest or receipt.get('bytes') != len(data):
                    raise ValueError('Receipt verification failed: ' + name)
                sent[name] = {'sha256': digest, 'uploaded_at': datetime.now(timezone.utc).isoformat()}
                self.save_state(sent)
                self.report('SUCCESS filename=%s bytes=%d sha256=%s' % (name, len(data), digest))
            except Exception as error:
                self.report('FAILED filename=%s: %s; will retry' % (name, error))
                # Reload persisted acknowledgements on the next scan.
                sent = self.load_state()

    def run(self):
        self.report('Authorised continuous demonstration started; dummy directory=' + str(self.directory))
        try:
            prepare_samples(self.directory)
            while not self.stop.is_set():
                try:
                    self.sync_once()
                except Exception as error:
                    self.report('FAILED network or file operation: %s: %s; retry in %ss' % (type(error).__name__, error, self.interval))
                self.stop.wait(self.interval)
        except Exception as error:
            self.report('FAILED setup: ' + str(error))
        finally:
            self.report('Background demonstration stopped.')


def outcome(board):
    for a, b, c in ((0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)):
        if board[a] and board[a] == board[b] == board[c]:
            return board[a]
    return 'Draw' if all(board) else None
