import os,server,tempfile,time,unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

def call(user,action,**data):
    return server.run(dict(action=action,token=user['token'],**data))

class Approval(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        server.DB=os.path.join(tmp.name,'test.db')
        server.start()
        self.owner=server.run(dict(action='create',name='Owner'))
        self.other=server.run(dict(action='create',name='Another'))
        self.code=call(self.owner,'invite')['code']
        self.guest=self.join()
        self.pin=call(self.guest,'state')['pairing']
    def join(self):
        return server.run(dict(action='join',code=self.code,name='Guest'))
    def approve(self):
        call(self.owner,'approve',id=self.guest['me'],pairing=self.pin)
    def test_private_until_approved(self):
        call(self.owner,'chat',msg='Private')
        self.assertEqual(set(call(self.guest,'state')),{'pending','pairing','seconds'})
        for a in ('invite','history','fix','chat','sos','approve','erase','place','remove','check','leave'):
            with self.assertRaisesRegex(ValueError,'Waiting'):call(self.guest,a,id=self.owner['me'])
        state=call(self.owner,'state')
        self.assertEqual(len(state['people']),1)
        self.assertEqual(set(state['requests'][0]),{'name','id','seconds'})
        self.assertFalse(call(self.other,'state')['requests'])
        self.approve()
        self.assertEqual(len(call(self.guest,'state')['people']),2)
        self.assertEqual(len(call(self.guest,'state')['events']),1)
        self.assertFalse(call(self.owner,'state')['requests'])
        with self.assertRaises(ValueError):self.approve()
    def test_owner_and_pin(self):
        with self.assertRaises(ValueError):call(self.other,'approve',id=self.guest['me'],pairing=self.pin)
        with self.assertRaises(ValueError):call(self.owner,'approve',id=self.guest['me'],pairing='not valid')
        self.approve()
        self.code=call(self.owner,'invite')['code']
        second=self.join()
        self.assertFalse(call(self.guest,'state')['requests'])
        for a in ('approve','deny','revoke_invite'):
            with self.assertRaises(ValueError):call(self.guest,a,id=second['me'],pairing=call(second,'state')['pairing'])
    def test_denied(self):
        call(self.owner,'deny',id=self.guest['me'])
        with self.assertRaises(ValueError):self.join()
        with self.assertRaises(ValueError):call(self.guest,'state')
    def test_cancel(self):
        call(self.guest,'cancel')
        with self.assertRaises(ValueError):self.approve()
    def test_owner_exit(self):
        call(self.owner,'leave')
        with self.assertRaises(ValueError):call(self.guest,'state')
    def test_timeout(self):
        with patch('server.time.time',return_value=time.time()+901):
            with self.assertRaises(ValueError):self.approve()
            with self.assertRaises(ValueError):call(self.guest,'state')
            self.assertEqual(call(self.owner,'state')['requests'],[])
    def test_revoke(self):
        self.code=call(self.owner,'invite')['code']
        call(self.owner,'revoke_invite')
        with self.assertRaises(ValueError):self.join()
    def test_simultaneous_use(self):
        self.code=call(self.owner,'invite')['code']
        def tryjoin(_):
            try:return self.join()['pending']
            except ValueError:return False
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(tryjoin,range(2))),1)
