import json
import time
import re
from collections import Counter
from hashlib import sha256
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

K, TARGET, REWARD = 10, 10, 50


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(data):
    return sha256(data).hexdigest()


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def address(a):
    check(isinstance(a, str) and re.fullmatch('[0-9a-f]{64}', a), 'invalid address')
    return a


def wallet():
    key = Ed25519PrivateKey.generate()
    return dict(secret=key.private_bytes_raw().hex(), address=digest(key.public_key().public_bytes_raw()))


def sign(secret, to, amount, fee, nonce):
    key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(secret))
    pub = key.public_key().public_bytes_raw()
    tx = dict(sender=digest(pub), public=pub.hex(), to=to, amount=amount, fee=fee, nonce=nonce)
    return dict(tx, signature=key.sign(encode(tx)).hex())


def merkle(txs):
    layer = [sha256(encode(t)).digest() for t in txs]
    if not layer:
        return digest(b'')
    while len(layer) > 1:
        if len(layer) % 2:
            layer.append(layer[-1])
        layer = [sha256(a+b).digest() for a, b in zip(layer[::2], layer[1::2])]
    return layer[0].hex()


def mine_header(h):
    h = dict(h, nonce=0)
    while True:
        value = digest(encode(h))
        if value.startswith('0' * h['difficulty']):
            return h, value
        h['nonce'] += 1


def block(height, previous, stamp, difficulty, txs):
    h, value = mine_header(dict(height=height, previous=previous, timestamp=stamp,
                                difficulty=difficulty, root=merkle(txs)))
    return dict(header=h, hash=value, transactions=txs)


GENESIS = block(0, '0'*64, 0, 1, [])


def level(chain):
    n = len(chain)-1
    if not n:
        return 2
    d = chain[-1]['header']['difficulty']
    if n % K == 0:
        span = chain[-1]['header']['timestamp'] - chain[-K]['header']['timestamp']
        expected = TARGET*(K-1)
        d += int(span < expected/2) - int(span > expected*2)
    return max(1, min(5, d))


def build(chain, miner, pool):
    reward = dict(to=address(miner), amount=REWARD+sum(t['fee'] for t in pool), height=len(chain))
    return block(len(chain), chain[-1]['hash'], int(time.time()), level(chain), [reward]+pool)


class State:
    def __init__(self):
        self.balance = Counter()
        self.next = Counter()
        self.seen = set()
        self.work = 0

    def apply(self, tx, pending=False):
        data = tx.copy()
        sig = data.pop('signature')
        check(set(data) == {'sender','public','to','amount','fee','nonce'}, 'fields')
        a = address(data['sender'])
        b = address(data['to'])
        pub = bytes.fromhex(data['public'])
        check(digest(pub) == a, 'wrong sender')
        try:
            Ed25519PublicKey.from_public_bytes(pub).verify(bytes.fromhex(sig), encode(data))
        except InvalidSignature:
            raise ValueError('invalid signature')
        check(all(type(data[k]) is int for k in ('amount','fee','nonce'))
              and data['amount'] > 0 and data['fee'] >= 0, 'invalid amount or fee')
        uid = digest(encode(tx))
        check(uid not in self.seen, 'duplicate transaction / nonce used')
        check(data['nonce'] == self.next[a], 'wrong nonce')
        cost = data['amount'] + data['fee']
        check(self.balance[a] >= cost, 'insufficient funds')
        self.balance[a] -= cost
        if not pending:
            self.balance[b] += data['amount']
        self.next[a] += 1
        self.seen.add(uid)


def validate(chain, pool=()):
    check(chain and encode(chain[0]) == encode(GENESIS), 'genesis')
    s = State()
    for i, item in enumerate(chain[1:], 1):
        h, txs = item['header'], item['transactions']
        check(set(item)=={'header','transactions','hash'} and set(h)==set(GENESIS['header']), 'fields')
        check(all(type(h[k]) is int and h[k]>=0 for k in ('height','timestamp','difficulty','nonce')), 'header')
        check(h['height']==i and h['previous']==chain[i-1]['hash'], 'broken link')
        check(h['timestamp'] >= chain[i-1]['header']['timestamp'], 'timestamp')
        d = level(chain[:i])
        check(d==h['difficulty'] and item['hash']==digest(encode(h))
              and item['hash'].startswith('0'*d), 'invalid proof')
        check(txs and merkle(txs)==h['root'], 'Merkle mismatch')
        for tx in txs[1:]:
            s.apply(tx)
        miner = address(txs[0]['to'])
        total = REWARD + sum(t['fee'] for t in txs[1:])
        check(encode(txs[0])==encode(dict(to=miner, amount=total, height=i)), 'reward')
        s.balance[miner] += total
        s.work += 16**d
    for tx in pool:
        s.apply(tx, True)
    return s


def merge(local, pool, remote, incoming):
    if validate(remote).work > validate(local).work:
        orphaned = [t for b in local[1:] for t in b['transactions'][1:]]
        local, pool = remote, orphaned + pool
    state = validate(local)
    result = []
    for tx in pool + incoming:
        try:
            state.apply(tx, True)
            result.append(tx)
        except ValueError:
            pass
    return local, result
