import roads
import sqlite3, time, secrets, hashlib, math, json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import closing
DB=os.getenv('KIN_DB','kinway.db')
def start():
    with closing(sqlite3.connect(DB)) as c:
        c.executescript("""
        pragma journal_mode=WAL;
        create table if not exists requests(id text primary key, room text, name text, token text unique, pairing text, expiry int);
        create index if not exists requests_room on requests(room);
        create table if not exists members(id text primary key, room text, name text, token text unique, owner integer, fix text);
        create table if not exists invites(key text primary key, room text, expiry int);
        create table if not exists places(id text primary key, room text, name text, lat real, lon real, radius int);
        create table if not exists points(member text,t int,lat real,lon real,speed real);
        create index if not exists history on points(member,t);
        create table if not exists events(id integer primary key autoincrement,room text,member text,t int,kind text,msg text);
        create index if not exists feed on events(room,id);
        create table if not exists presence(member text,place text,inside int,primary key(member,place));
        """)
        if 'peak' not in [row[1] for row in c.execute('pragma table_info(points)')]:
            c.execute('alter table points add column peak real')
            c.execute('update points set peak=speed')
            c.commit()
def require(ok,msg='Invalid request'):
    if not ok: raise ValueError(msg)
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def key():return secrets.token_hex(16)
def run(d):
    with closing(sqlite3.connect(DB,timeout=10)) as c,c:
        c.row_factory=sqlite3.Row
        q=c.execute
        q('begin immediate')
        now=int(time.time())
        cutoff=now-30*86400
        a=d['action']
        def field(k,n):
            v=d[k].strip()
            require(0<len(v)<=n,'Check '+k)
            return v
        def number(k,lo,hi):
            v=float(d[k])
            require(lo<=v<=hi)
            return v
        if a=='capabilities':
            return dict(approvalRequired=True)
        if a in ('create','join'):
            token=secrets.token_urlsafe(32)
            who=key()
            name=field('name',30)
            if a=='join':
                code=digest(field('code',64))
                r=q('select room from invites where key=? and expiry>?',(code,now)).fetchone()
                require(r,'Invite expired or already used')
                room=r[0]
                q('delete from invites where key=?',(code,))
                pairing=f'{secrets.randbelow(1000000):06d}'
                q('insert into requests values(?,?,?,?,?,?)',(who,room,name,digest(token),pairing,now+900))
                return dict(token=token,me=who,pending=True)
            q('insert into members values(?,?,?,?,1,null)',(who,key(),name,digest(token)))
            return dict(token=token,me=who)
        session=digest(d['token'])
        m=q('select * from members where token=?',(session,)).fetchone()
        if not m:
            req=q('select id,pairing,expiry from requests where token=? and expiry>?',(session,now)).fetchone()
            require(req,'Access revoked')
            if a=='cancel':
                q('delete from requests where id=?',(req['id'],))
                return dict(ok=True)
            require(a=='state','Waiting for owner approval')
            return dict(pending=True,pairing=req['pairing'],seconds=req['expiry']-now)
        room,who=m['room'],m['id']
        if a=='cancel':
            raise ValueError('Already approved. Refresh and leave the circle to exit.')
        if a in ('approve','deny','revoke_invite'):
            require(m['owner'],'Only the owner can review requests')
            if a=='revoke_invite':
                q('delete from invites where room=?',(room,))
                return dict(ok=True)
            req=q('select * from requests where id=? and room=? and expiry>?',(d['id'],room,now)).fetchone()
            require(req,'Request is no longer available')
            if a=='approve':
                require(secrets.compare_digest(req['pairing'],str(d.get('pairing',''))),'The code does not match')
                q('insert into members values(?,?,?,?,0,null)',(req['id'],room,req['name'],req['token']))
            q('delete from requests where id=?',(req['id'],))
            return dict(ok=True)
        def event(kind,msg):
            q('insert into events(room,member,t,kind,msg) values(?,?,?,?,?)',(room,who,now,kind,m['name']+' · '+msg))
        def member():
            r=q('select * from members where room=? and id=?',(room,d['id'])).fetchone()
            require(r,'Member unavailable')
            return r
        if a=='invite':
            require(m['owner'])
            code=secrets.token_urlsafe(15)
            q('delete from invites where room=?',(room,))
            q('insert into invites values(?,?,?)',(digest(code),room,now+900))
            return dict(code=code)
        elif a=='state':
            people=[dict(r) for r in q('select id,name,owner,fix from members where room=?',(room,))]
            for p in people:
                p['fix']=json.loads(p['fix']) if p['fix'] else None
            requests=[dict(r) for r in q('select id,name,expiry-? as seconds from requests where room=? and expiry>? order by rowid',(now,room,now))] if m['owner'] else []
            return dict(me=who,people=people,requests=requests,approvalRequired=True,places=[dict(r) for r in q('select * from places where room=?',(room,))],
                events=[dict(r) for r in q('select * from events where room=? and t>=? order by id desc limit 100',(room,cutoff))])
        elif a=='history':
            target=member()['id']
            day=int(number('day',0,29))
            end=now-day*86400
            return dict(points=[dict(r) for r in q('select * from points where member=? and t>? and t<=? order by t',(target,end-86400,end))])
        elif a=='place':
            require(m['owner'])
            q('insert into places values(?,?,?,?,?,?)',(key(),room,field('name',40),number('lat',-90,90),number('lon',-180,180),number('radius',100,5000)))
        elif a=='unplace':
            require(m['owner'])
            if q('delete from places where id=? and room=?',(d['id'],room)).rowcount:
                q('delete from presence where place=?',(d['id'],))
        elif a=='fix':
            x,y=number('lat',-90,90),number('lon',-180,180)
            speed=number('speed',0,1000) if d.get('speed') is not None else None
            bearing=number('bearing',0,360) if d.get('bearing') is not None and (speed or 0)>=3 else None
            age=int(number('age',0,60)) if 'age' in d else 0
            accuracy=number('accuracy',0,100000)
            battery=int(number('battery',-1,100))
            old=json.loads(m['fix']) if m['fix'] else {}
            if 0<=battery<=15 and old.get('battery',100)>15:event('battery','Low battery')
            street,limit=roads.match(x,y,accuracy,bearing)
            def label(k):
                return str(d.get(k) or '').strip()[:100] if accuracy<=100 else ''
            fresh=age<=12 and now-old.get('t',0)<=15
            driving=(speed or 0)>=10 or (fresh and old.get('driving',False) and (speed or 0)>=5)
            over=round(speed-limit,2) if speed is not None and limit and age<=12 and speed-limit>=1 else 0
            consecutive=fresh and old.get('street')==street and old.get('limit')==limit and old.get('over',0)>0
            alert=old.get('alert',0)
            if over and consecutive and now-alert>=120 and now-age>old.get('t',0):
                alert=now
                event('speed',f'Possible speeding · {speed:.0f} mph in a {limit:g} mph zone · {street or "Unnamed road"}')
            fix=dict(lat=x,lon=y,speed=speed,accuracy=accuracy,battery=battery,t=now-age,
                street=street or label('street'),city=label('city'),region=label('region'),bearing=bearing,
                driving=driving,limit=limit,over=over,alert=alert)
            q('update members set fix=? where id=?',(json.dumps(fix),who))
            last=q('select max(t) from points where member=?',(who,)).fetchone()[0]
            if last is None or now-last>=60:
                q('insert into points values(?,?,?,?,?,?)',(who,now-age,x,y,speed,speed))
            elif speed is not None:
                q('update points set peak=? where member=? and t=? and (peak is null or peak<?)',(speed,who,last,speed))
            for p in q('select * from places where room=?',(room,)):
                rad=math.radians
                h=math.sin(rad(x-p['lat'])/2)**2+math.cos(rad(x))*math.cos(rad(p['lat']))*math.sin(rad(y-p['lon'])/2)**2
                dist=12742000*math.asin(min(1,math.sqrt(h)))
                if abs(dist-p['radius'])<max(20,accuracy):continue
                inside=dist<p['radius']
                prev=q('select inside from presence where member=? and place=?',(who,p['id'])).fetchone()
                if prev and prev[0]!=inside:event('place',('Arrived at ' if inside else 'Left ')+p['name'])
                q('insert or replace into presence values(?,?,?)',(who,p['id'],inside))
        elif a in ('chat','check','sos'):
            event(a,field('msg',500) if a=='chat' else ('Checked in safely' if a=='check' else 'SOS — please contact me now'))
        elif a in ('pause','erase','leave','remove'):
            target=who
            if a=='remove':
                require(m['owner'] and not member()['owner'])
                target=d['id']
            q('update members set fix=null where id=?',(target,))
            q('delete from presence where member=?',(target,))
            if a!='pause':
                q('delete from points where member=?',(target,))
                q('delete from events where member=?',(target,))
            if a in ('leave','remove'):
                q('delete from members where id=?',(target,))
                q('delete from invites where room=?',(room,))
                if a=='leave' and m['owner']:
                    q('delete from requests where room=?',(room,))
                    new=q('select id from members where room=? order by rowid limit 1',(room,)).fetchone()
                    if new:q('update members set owner=1 where id=?',(new[0],))
                    else:q('delete from places where room=?',(room,))
        else: raise ValueError('Unknown action')
        return dict(ok=True)
def clean():
    with closing(sqlite3.connect(DB)) as c,c:
        now=int(time.time())
        for table in ('points','events'):c.execute('delete from '+table+' where t<?',(now-2592000,))
        c.execute('delete from invites where expiry<=?',(now,))
        c.execute('delete from requests where expiry<=?',(now,))
        c.execute("update members set fix=null where json_extract(fix,'$.t')<?",(now-86400,))
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            n=int(self.headers['Content-Length'])
            require(self.path=='/api' and 0<n<=8192 and self.headers.get_content_type()=='application/json')
            result=run(json.loads(self.rfile.read(n)))
        except ValueError as e:result=dict(error=str(e)[:90])
        except Exception:result=dict(error='Request failed')
        data=json.dumps(result).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def log_message(self,*args):pass
if __name__=='__main__':
    import threading
    def maintenance():
        while True:
            time.sleep(900)
            clean()
    start()
    clean()
    threading.Thread(target=maintenance,daemon=True).start()
    ThreadingHTTPServer(('127.0.0.1',8787),Handler).serve_forever()
