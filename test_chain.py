import unittest
from copy import deepcopy
from chain import *


class Tests(unittest.TestCase):
    def setUp(self):
        self.w = wallet()
        self.a = self.w['address']
        self.b = wallet()['address']
        self.c = [GENESIS]
        self.c.append(build(self.c,self.a,[]))
        self.t = self.tx(12)
        self.c.append(build(self.c,self.b,[self.t]))
        self.c.append(build(self.c,self.a,[]))

    def tx(self,amount,n=0,fee=1):
        return sign(self.w['secret'],self.b,amount,fee,n)

    def reject(self,reason,fn,*args):
        with self.assertRaisesRegex(ValueError, reason) as e:
            fn(*args)
        print(self._testMethodName, '->', e.exception)

    def test_01_old_amount(self):
        self.t['amount'] += 1
        self.reject('Merkle',validate,self.c)

    def test_02_remined_block(self):
        b = self.c[2]
        b['transactions'][0]['to'] = self.a
        h = b['header']
        h['root'] = merkle(b['transactions'])
        b['header'], b['hash'] = mine_header(h)
        validate(self.c[:3])
        self.reject('broken link',validate,self.c)

    def test_03_fake_signature(self):
        tx = dict(self.t,signature='00'*64)
        self.reject('signature',validate,self.c[:2],[tx])

    def test_04_double_spend(self):
        self.reject('funds',validate,self.c[:2],[self.tx(50,0,0),self.tx(50,1,0)])

    def test_05_replay(self):
        self.reject('nonce',validate,self.c,[self.t])

    def test_nonce(self):
        self.reject('nonce',validate,self.c,[self.tx(1,4)])

    def test_duplicate(self):
        self.reject('duplicate',validate,self.c[:2],[self.t,self.t])

    def test_fee(self):
        self.reject('funds',validate,self.c[:2],[self.tx(50)])

    def test_balance(self):
        self.assertEqual(validate(self.c).balance[self.b],63)

    def test_reward(self):
        b = self.c[-1]
        b['transactions'][0]['amount'] += 1
        b['header']['root'] = merkle(b['transactions'])
        b['header'],b['hash'] = mine_header(b['header'])
        self.reject('reward',validate,self.c)

    def test_even(self):
        self.assertEqual(merkle([1,2]),digest(bytes.fromhex(merkle([1])+merkle([2]))))

    def test_odd(self):
        self.assertEqual(merkle([1,2,3]),digest(bytes.fromhex(merkle([1,2])+merkle([3,3]))))

    def test_genesis(self):
        self.reject('genesis',validate,[])

    def test_serialization(self):
        self.assertEqual(encode(dict(a=1,b=2)),encode(dict(b=2,a=1)))

    def test_work(self):
        self.assertEqual(validate(self.c).work,768)


if __name__=='__main__':
    unittest.main(verbosity=2)
