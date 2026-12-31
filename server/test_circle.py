import unittest,tempfile,os,server
class Circle(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        server.DB=os.path.join(tmp.name,'test.db')
        server.start()
        self.a=server.run(dict(action='create',name='A'))
        self.code=self.do('invite')['code']
        self.b=server.run(dict(action='join',name='B',code=self.code))
        self.do('approve',id=self.b['me'],pairing=self.do('state',self.b)['pairing'])
    def do(self,action,user=None,**fields):
        return server.run(dict(action=action,token=(user or self.a)['token'],**fields))
    def test_invite(self):
        with self.assertRaises(ValueError):self.do('join',name='C',code=self.code)
        with self.assertRaises(ValueError):self.do('invite',self.b)
    def test_isolation(self):
        other=self.do('create',name='other')
        with self.assertRaises(ValueError):self.do('history',other,id=self.a['me'],day=0)
        self.do('remove',id=self.b['me'])
        with self.assertRaises(ValueError):self.do('state',self.b)
    def fix(self,x):
        self.do('fix',self.b,lat=x,lon=0,speed=5,accuracy=5,battery=13)
    def test_places(self):
        self.do('place',name='Home',lat=0,lon=0,radius=200)
        self.fix(1);self.fix(0);self.fix(0);self.fix(1)
        self.assertEqual([e['msg'] for e in self.do('state')['events']],['B · Left Home','B · Arrived at Home','B · Low battery'])
    def test_privacy(self):
        self.fix(0)
        self.do('pause',self.b)
        self.assertTrue(all(not p['fix'] for p in self.do('state')['people']))
        def history():return self.do('history',id=self.b['me'],day=0)['points']
        self.assertEqual(len(history()),1)
        self.do('erase',self.b)
        self.assertEqual(history(),[])
        self.assertFalse(self.do('state')['events'])
    def test_transfer(self):
        self.do('leave')
        self.assertTrue(self.do('invite',self.b)['code'])
    def test_feed(self):
        self.do('sos');self.do('check',self.b);self.do('chat',msg='Hello')
        self.assertEqual([e['kind'] for e in self.do('state')['events']],['chat','check','sos'])
    def test_expiry(self):
        from unittest.mock import patch
        self.fix(0)
        with patch('time.time',return_value=server.time.time()+31*86400):server.clean()
        self.assertEqual(self.do('history',id=self.b['me'],day=0)['points'],[])
        self.assertFalse(self.do('state')['events'])
