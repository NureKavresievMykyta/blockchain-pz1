import sys
import subprocess
import tempfile
import time
from pathlib import Path
from node import call
from chain import block,level,sign,wallet,GENESIS,validate

ports = [18711,18712,18713]
a,b,c = ports
alice,bob = wallet(),wallet()
addr = alice['address']
tx = sign(alice['secret'],bob['address'],12,1,0)


def branch(count,step,include):
    chain = [GENESIS]
    for i in range(1,count+1):
        pool = [tx] if include and i==2 else []
        reward = dict(to=addr,amount=50+len(pool),height=i)
        chain.append(block(i,chain[-1]['hash'],1700000000+(i-1)*step,level(chain),[reward]+pool))
    return chain


def start(p):
    return subprocess.Popen([sys.executable,str(Path(__file__).with_name('node.py').resolve()),
                             'serve',str(p)],cwd=folder,stderr=subprocess.DEVNULL)


def ready(p,child):
    for _ in range(100):
        if child.poll() is not None:
            raise RuntimeError(f'Port unavailable: {p}')
        try:
            call(p,'check')
            return
        except OSError:
            time.sleep(.1)
    raise RuntimeError('startup timeout')


def show():
    results = [call(p,'check') for p in ports]
    for p,r in zip(ports,results):
        print(p,r)
    assert results[0]==results[1]==results[2]
    return results[0]


with tempfile.TemporaryDirectory() as folder:
    children = []
    try:
        import socket
        for p in ports:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',p))
        for p in ports:
            children.append(start(p))
        time.sleep(.6)
        for p, child in zip(ports, children):
            ready(p,child)
        slow = branch(12,30,True)
        fast = branch(11,1,False)
        for p,chain in zip(ports,[slow,fast,slow]):
            print('Before sync',p,call(p,'receive',chain=chain,pool=[]))
        for p in ports:
            for other in ports:
                if other!=p:
                    call(p,'peer',port=other)
        call(a,'sync')
        print('After sync: orphaned transfer returned')
        r = show()
        assert r['height']==11 and r['pending']==1 and r['work']==6656
        call(b,'mine',address=addr)
        assert call(c,'balance',address=bob['address'])['balance']==12
        call(c,'send',tx=sign(alice['secret'],bob['address'],3,1,1))
        assert show()['pending']==1
        call(a,'mine',address=addr)
        assert show()['pending']==0
        children[-1].terminate()
        children[-1].wait()
        children[-1] = start(c)
        ready(c,children[-1])
        assert call(c,'balance',address=bob['address'])['balance']==15
        print('Restart OK. Bob balance = 15')
    finally:
        for child in children:
            child.terminate()
            child.wait()

