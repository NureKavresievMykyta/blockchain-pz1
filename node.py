import json
import sys
import subprocess
import threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import urlopen, Request, ProxyHandler, build_opener
from urllib.error import HTTPError
from chain import GENESIS, validate, merge, build, wallet, sign, encode, check

PORTS = [8711, 8712, 8713]
lock = threading.RLock()


def call(port, cmd, /, **args):
    req = Request(f'http://127.0.0.1:{int(port)}/{cmd}', encode(args))
    try:
        with build_opener(ProxyHandler({})).open(req, timeout=60) as r:
            return json.load(r)
    except HTTPError as e:
        raise ValueError(json.load(e)['error'])


def save():
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(encode(dict(chain=chain, pool=pool)))
    tmp.replace(path)


def execute(cmd, x):
    global chain, pool
    with lock:
        targets = list(peers)
    # Не тримаємо блокування під час мережевих запитів.
    if cmd == 'sync':
        for p in targets:
            other = call(p, 'chain')
            execute('receive', other)
    with lock:
        if cmd == 'wallet':
            return wallet()
        if cmd == 'chain':
            return dict(chain=chain, pool=pool)
        if cmd == 'balance':
            a = x['address']
            return dict(balance=validate(chain).balance[a], nonce=validate(chain,pool).next[a])
        if cmd == 'peer':
            p = int(x['port'])
            check(1024 <= p <= 65535 and p != port, 'invalid port')
            peers.add(p)
            return sorted(peers)
        if cmd == 'send':
            validate(chain,pool).apply(x['tx'], True)
            pool.append(x['tx'])
        elif cmd == 'mine':
            candidate = chain + [build(chain, x['address'], pool)]
            validate(candidate)
            chain, pool = candidate, []
        elif cmd == 'receive':
            chain,pool = merge(chain,pool,x['chain'],x['pool'])
        elif cmd not in ('check','sync'):
            raise ValueError('unknown command')
        state = validate(chain,pool)
        if cmd not in ('check','sync'):
            save()
        result = dict(valid=True, height=len(chain)-1, tip=chain[-1]['hash'],
                      work=state.work, pending=len(pool))
        snapshot = dict(chain=chain, pool=pool.copy())
    if cmd in ('send','mine','sync'):
        for p in targets:
            try:
                call(p, 'receive', **snapshot)
            except (OSError, ValueError) as e:
                result[str(p)] = str(e)
    return result


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            check(self.headers.get('Origin') is None, 'local CLI only')
            size = int(self.headers['Content-Length'])
            check(0 < size <= 8000000, 'size')
            data = encode(execute(self.path[1:], json.loads(self.rfile.read(size))))
            self.send_response(200)
        except Exception as e:
            data = encode(dict(error=str(e)))
            self.send_response(400)
        self.send_header('Content-Type','application/json')
        self.end_headers()
        self.wfile.write(data)


def launch(ports):
    children = []
    try:
        for p in ports:
            children.append(subprocess.Popen([sys.executable, __file__, 'serve', str(p)]))
        for child in children:
            child.wait()
    except KeyboardInterrupt:
        pass
    finally:
        for child in children:
            child.terminate()
            child.wait()


if __name__ == '__main__':
    if len(sys.argv)==1:
        launch(PORTS)
    elif sys.argv[1]=='serve':
        port = int(sys.argv[2])
        peers = set(PORTS)-{port} if port in PORTS else set()
        path = Path(f'node-{port}.json')
        saved = json.loads(path.read_bytes()) if path.exists() else dict(chain=[GENESIS],pool=[])
        chain, pool = saved['chain'], saved['pool']
        validate(chain,pool)
        server = ThreadingHTTPServer(('127.0.0.1',port), Handler)
        print('Ready', port, flush=True)
        server.serve_forever()
    else:
        port, cmd, *args = sys.argv[1:]
        params = {}
        if cmd == 'wallet':
            w = wallet()
            with Path(args[0]+'.key').open('xb') as f:
                f.write(encode(w))
            print(w['address'])
            sys.exit()
        def account(name):
            return json.loads(Path(name+'.key').read_bytes())
        if cmd in ('balance','mine'):
            params['address'] = account(args[0])['address'] if len(args[0])!=64 else args[0]
        elif cmd == 'send':
            w = account(args[0])
            nonce = call(port,'balance',address=w['address'])['nonce']
            to = account(args[1])['address'] if len(args[1])!=64 else args[1]
            params['tx'] = sign(w['secret'],to,int(args[2]),int(args[3]),nonce)
        elif cmd == 'peer':
            params['port'] = int(args[0])
        print(json.dumps(call(port,cmd,**params), indent=2))

