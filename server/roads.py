"""Private, offline road index. Import a regional OSM XML or PBF extract."""
import math, os, sqlite3, re, sys
from contextlib import closing
from pathlib import Path
from xml.etree import ElementTree as ET

def mph(raw):
    m=re.fullmatch(r'(\d+(?:\.\d+)?)\s*(mph|km/h|kph)?',raw.strip().lower())
    if m:
        v=float(m[1])*(1 if m[2]=='mph' else 1/1.609344)
        if 0<v<=150:return round(v,2)

def add(db,tags,coords):
    if tags.get('highway') not in ('motorway trunk primary secondary tertiary residential living_street unclassified service road motorway_link trunk_link primary_link secondary_link tertiary_link').split():return
    name=' · '.join(dict.fromkeys(x for x in (tags.get('ref'),tags.get('name')) if x))[:160]
    def limit(direction):
        if any(k.startswith('maxspeed:') and ('conditional' in k or 'variable' in k or 'lanes' in k) for k in tags):return None
        return mph(tags.get('maxspeed:'+direction,tags.get('maxspeed','')))
    f,b=limit('forward'),limit('backward')
    one=tags.get('oneway','yes' if tags['highway']=='motorway' else '')
    for (x,y),(u,v) in zip(coords,coords[1:]):
        if (x,y)==(u,v):continue
        i=db.execute('insert into segments values(NULL,?,?,?,?,?,?,?,?)',(x,y,u,v,name,f,b,one)).lastrowid
        db.execute('insert into bounds values(?,?,?,?,?)',(i,min(x,u),max(x,u),min(y,v),max(y,v)))

def build(source,target):
    tmp=str(target)+'.building'
    if os.path.exists(tmp):raise ValueError('Remove stale .building file before restarting')
    with closing(sqlite3.connect(tmp)) as db,db:
        db.executescript('''
            create virtual table bounds using rtree(id,minlat,maxlat,minlon,maxlon);
            create table segments(id integer primary key,x real,y real,u real,v real,name text,f real,b real,one text);
        ''')
        if str(source).endswith('.pbf'):
            import osmium
            class Reader(osmium.SimpleHandler):
                def way(self,w):
                    if 'highway' in w.tags and all(n.location.valid() for n in w.nodes):
                        add(db,dict(w.tags),[(n.lat,n.lon) for n in w.nodes])
            Reader().apply_file(str(source),locations=True)
        else:
            nodes={}
            for _,e in ET.iterparse(source):
                if e.tag=='node':
                    nodes[e.get('id')]=(float(e.get('lat')),float(e.get('lon')))
                    e.clear()
                elif e.tag=='way':
                    refs=[n.get('ref') for n in e.findall('nd')]
                    if all(k in nodes for k in refs):
                        add(db,{t.get('k'):t.get('v') for t in e.findall('tag')},[nodes[k] for k in refs])
                    e.clear()
        count=db.execute('select count(*) from segments').fetchone()[0]
        if not count:raise ValueError('No road segments found')
    os.replace(tmp,target)
    return count

def match(lat,lon,accuracy,bearing):
    path=Path(os.getenv('KIN_ROADS','roads.db'))
    if accuracy>35 or not path.is_file():return '',None
    scale=111320*max(.01,math.cos(math.radians(lat)))
    candidates=[]
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            sql='select x,y,u,v,name,f,b,one from bounds join segments using(id) where minlat<=? and maxlat>=? and minlon<=? and maxlon>=?'
            for x,y,u,v,name,f,b,one in db.execute(sql,(lat+.0004,lat-.0004,lon+40/scale,lon-40/scale)):
                a,c=(x-lat)*111320,(y-lon)*scale
                dx,dy=(u-x)*111320,(v-y)*scale
                if dx*dx+dy*dy==0:continue
                t=max(0,min(1,-(a*dx+c*dy)/(dx*dx+dy*dy)))
                distance=math.hypot(a+t*dx,c+t*dy)
                if distance>min(30,accuracy+10):continue
                limit=f if f==b else None
                angle=0
                if bearing is not None:
                    delta=abs((math.degrees(math.atan2(dy,dx))-bearing+180)%360-180)
                    forward=delta<90
                    angle=min(delta,180-delta)
                    if angle>35 or (one in ('yes','true','1') and not forward) or (one=='-1' and forward):continue
                    limit=f if forward else b
                if accuracy>20 or distance>18:limit=None
                candidates.append((distance+angle*.25,name,limit))
    except sqlite3.Error:return '',None
    if not candidates:return '',None
    score,name,limit=min(candidates,key=lambda r:r[0])
    for s,n,l in candidates:
        if s-score<=max(5,accuracy*.7) and (name,limit)!=(n,l):
            return '',None
    return name,limit

if __name__=='__main__':
    print(build(sys.argv[1],os.getenv('KIN_ROADS','roads.db')),'segments indexed')
