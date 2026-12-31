import unittest,tempfile,os
from pathlib import Path
from unittest.mock import patch
import server,roads

class Driving(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        env=patch.dict(os.environ,KIN_ROADS=str(self.base/'roads.db'))
        env.start()
        self.addCleanup(env.stop)
        server.DB=str(self.base/'app.db')
        server.start()
        self.token=server.run(dict(action='create',name='Test'))['token']
        self.index()
    def index(self,extra='',parallel=False):
        source=self.base/'roads.osm'
        other='''<way id="2"><nd ref="3"/><nd ref="4"/><tag k="highway" v="service"/><tag k="name" v="Side"/><tag k="maxspeed" v="30 mph"/></way>''' if parallel else ''
        source.write_text(f'''<osm version="0.6">
        <node id="1" lat="29" lon="-95.1"/><node id="2" lat="29" lon="-94.9"/>
        <node id="3" lat="29.00003" lon="-95.1"/><node id="4" lat="29.00003" lon="-94.9"/>
        <way id="1"><nd ref="1"/><nd ref="2"/><tag k="highway" v="primary"/>
        <tag k="name" v="Test Rd"/><tag k="maxspeed" v="65 mph"/>{extra}</way>{other}</osm>''')
        roads.build(source,os.environ['KIN_ROADS'])
    def send(self,t,**kwargs):
        d=dict(action='fix',token=self.token,lat=29,lon=-95,accuracy=6,bearing=90,city='Houston',region='Texas',speed=67,battery=78)
        d.update(kwargs)
        with patch('server.time.time',return_value=2000000000+t):
            server.run(d)
            state=server.run(dict(action='state',token=self.token))
            return state['people'][0]['fix'],state['events']
    def test_two_samples_and_cooldown(self):
        f,e=self.send(0)
        self.assertFalse(e)
        self.assertTrue(f['driving'])
        self.assertEqual((f['street'],f['limit'],f['over'],f['bearing'],f['city'],f['region']),('Test Rd',65,2,90,'Houston','Texas'))
        self.assertEqual(self.send(4)[1][0]['kind'],'speed')
        self.assertEqual(len(self.send(8)[1]),1)
        self.assertEqual(self.send(12,speed=64)[0]['over'],0)
    def test_missing_and_old(self):
        self.send(0)
        for kwargs in [dict(speed=None),dict(age=19),dict(accuracy=45),dict(bearing=0),dict(speed=0)]:
            f,e=self.send(5,**kwargs)
            self.assertFalse(f['over'])
            self.assertFalse(e)
    def test_ambiguous(self):
        self.index(parallel=True)
        self.assertIsNone(self.send(0)[0]['limit'])
    def test_conditional(self):
        self.index('<tag k="maxspeed:conditional" v="30 @ wet"/>')
        self.assertIsNone(self.send(0)[0]['limit'])
    def test_direction(self):
        self.index('<tag k="maxspeed:backward" v="45 mph"/>')
        self.assertEqual(self.send(0,bearing=270)[0]['limit'],45)
        self.assertIsNone(self.send(4,bearing=None)[0]['limit'])
    def test_units(self):
        self.assertAlmostEqual(roads.mph('100'),62.14)
        self.assertEqual(roads.mph('55 mph'),55)
        self.assertIsNone(roads.mph('signals'))
    def test_fallback(self):
        os.unlink(os.environ['KIN_ROADS'])
        f,e=self.send(0,street='From phone')
        self.assertEqual(f['street'],'From phone')
        self.assertIsNone(f['limit'])
    def test_peak(self):
        self.send(0,speed=25)
        self.send(4,speed=51)
        state=server.run(dict(action='state',token=self.token))
        with patch('server.time.time',return_value=2000000010):
            point=server.run(dict(action='history',token=self.token,id=state['me'],day=0))['points'][0]
        self.assertEqual((point['speed'],point['peak']),(25,51))
