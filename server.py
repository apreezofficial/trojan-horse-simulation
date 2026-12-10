"""Authorised receiver: accepts only generated solid-colour dummy pictures on loopback."""
import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from lab import ROOT, MAX_FILE, validate_dummy, logger

LOG = logger('server', ROOT / 'logs' / 'server.log')
RECEIVED = ROOT / 'received'


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, content_type='application/json'):
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/probe':
            self.reply(200, b'X' * 262144, 'application/octet-stream')
        else:
            self.reply(404, b'{}')

    def do_POST(self):
        name = self.path.removeprefix('/upload/')
        try:
            if self.path != '/upload/' + name:
                raise ValueError('Only named dummy fixtures are accepted')
            length = int(self.headers.get('Content-Length', '-1'))
            if not 0 < length <= MAX_FILE:
                raise ValueError('Unexpected size')
            self.connection.settimeout(3)
            data = self.rfile.read(length)
            validate_dummy(name, data)
            RECEIVED.mkdir(parents=True, exist_ok=True)
            target = RECEIVED / name
            if target.is_symlink():
                raise ValueError('Destination symlink is forbidden')
            target.write_bytes(data)
            receipt = {'filename': name, 'bytes': length, 'sha256': hashlib.sha256(data).hexdigest()}
            LOG.info('RECEIVED %s', json.dumps(receipt))
            self.reply(200, json.dumps(receipt).encode())
        except (ValueError, OSError) as error:
            LOG.warning('REJECTED path=%s error=%s', self.path, error)
            self.reply(400, b'{"error":"Invalid dummy upload"}')

    def log_message(self, fmt, *args):
        LOG.info(fmt, *args)


if __name__ == '__main__':
    print('Authorised dummy receiver: http://127.0.0.1:8765; Ctrl+C to stop')
    server = ThreadingHTTPServer(('127.0.0.1', 8765), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
