#!/usr/bin/env python3
"""Minimal self-hosted game publishing API for the Rustudio Android MVP.

Standard-library only. Intended for development/small private deployments;
put behind HTTPS reverse proxy before exposing it to the Internet.
"""
from __future__ import annotations
import hashlib, hmac, json, mimetypes, os, secrets, sqlite3, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('PLATFORM_DATA', ROOT / 'data')).resolve()
DB = DATA / 'platform.sqlite3'
FILES = DATA / 'games'
MAX_UPLOAD = int(os.environ.get('MAX_UPLOAD_BYTES', str(256 * 1024 * 1024)))
HOST = os.environ.get('PLATFORM_HOST', '0.0.0.0')
PORT = int(os.environ.get('PLATFORM_PORT', '8080'))
TOKEN_TTL = 60 * 60 * 24 * 30


def connect():
    DATA.mkdir(parents=True, exist_ok=True); FILES.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB); db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.executescript('''
    CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, salt BLOB NOT NULL, password_hash BLOB NOT NULL, created INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS tokens(token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS games(id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id), name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', published INTEGER NOT NULL DEFAULT 0, filename TEXT, size INTEGER NOT NULL DEFAULT 0, sha256 TEXT, version INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL, updated INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS games_public ON games(published, updated DESC);
    ''')
    return db


def password_hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 240_000)

class APIError(Exception):
    def __init__(self, status, message): self.status, self.message = status, message

class Handler(BaseHTTPRequestHandler):
    server_version = 'MyPlatform/0.1'
    def log_message(self, fmt, *args): print('%s - %s' % (self.address_string(), fmt % args))
    def send_json(self, status, obj):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(data)
    def body(self):
        n = int(self.headers.get('Content-Length','0'))
        if n < 0 or n > MAX_UPLOAD + 1024*1024: raise APIError(413,'Request too large')
        raw = self.rfile.read(n)
        try: return json.loads(raw or b'{}')
        except Exception: raise APIError(400,'Invalid JSON')
    def auth(self, db):
        header = self.headers.get('Authorization','')
        if not header.startswith('Bearer '): raise APIError(401,'Bearer token required')
        token = header[7:].strip(); row = db.execute('SELECT user_id,expires FROM tokens WHERE token_hash=?',(hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        if not row or row['expires'] < int(time.time()): raise APIError(401,'Invalid or expired token')
        return row['user_id']
    def do_GET(self): self.route('GET')
    def do_POST(self): self.route('POST')
    def do_PUT(self): self.route('PUT')
    def do_DELETE(self): self.route('DELETE')
    def route(self, method):
        db=connect()
        try:
            path=urllib.parse.urlparse(self.path).path
            q=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if method=='GET' and path=='/health': return self.send_json(200,{'ok':True,'service':'my-platform-api','version':1})
            if method=='POST' and path=='/api/register':
                x=self.body(); username=str(x.get('username','')).strip(); password=str(x.get('password',''))
                if not 3<=len(username)<=24 or not username.replace('_','').isalnum(): raise APIError(400,'Username must be 3-24 letters, digits or underscores')
                if len(password)<8 or len(password)>128: raise APIError(400,'Password must be 8-128 characters')
                salt=secrets.token_bytes(16); uid=secrets.token_hex(16)
                try: db.execute('INSERT INTO users VALUES(?,?,?,?,?)',(uid,username,salt,password_hash(password,salt),int(time.time()))); db.commit()
                except sqlite3.IntegrityError: raise APIError(409,'Username already exists')
                return self.issue_token(db,uid)
            if method=='POST' and path=='/api/login':
                x=self.body(); row=db.execute('SELECT * FROM users WHERE username=?',(str(x.get('username','')).strip(),)).fetchone()
                if not row or not hmac.compare_digest(password_hash(str(x.get('password','')),row['salt']),row['password_hash']): raise APIError(401,'Incorrect username or password')
                return self.issue_token(db,row['id'])
            uid=self.auth(db)
            if method=='GET' and path=='/api/me':
                u=db.execute('SELECT id,username,created FROM users WHERE id=?',(uid,)).fetchone(); return self.send_json(200,dict(u))
            if method=='GET' and path=='/api/games':
                rows=db.execute('SELECT id,name,description,version,size,sha256,updated FROM games WHERE published=1 ORDER BY updated DESC').fetchall()
                return self.send_json(200,{'games':[dict(r) for r in rows]})
            if method=='POST' and path=='/api/games':
                x=self.body(); name=str(x.get('name','')).strip(); desc=str(x.get('description',''))[:1000]
                if not 1<=len(name)<=80: raise APIError(400,'Game name must be 1-80 characters')
                gid=secrets.token_urlsafe(12).replace('-','').replace('_','')[:16]; now=int(time.time())
                db.execute('INSERT INTO games(id,owner_id,name,description,created,updated) VALUES(?,?,?,?,?,?)',(gid,uid,name,desc,now,now)); db.commit()
                return self.send_json(201,{'id':gid,'name':name,'published':False,'version':0})
            parts=path.strip('/').split('/')
            if len(parts)>=3 and parts[0:2]==['api','games']:
                gid=parts[2]; game=db.execute('SELECT * FROM games WHERE id=?',(gid,)).fetchone()
                if not game: raise APIError(404,'Game not found')
                if game['owner_id']!=uid and not (method=='GET' and game['published']): raise APIError(403,'Not your game')
                if method=='PUT' and len(parts)==4 and parts[3]=='file':
                    filename=(q.get('filename',['place.rbxl'])[0]).split('/')[-1].split('\\')[-1]
                    ext=Path(filename).suffix.lower()
                    if ext not in ('.rbxl','.rbxlx'): raise APIError(400,'Only .rbxl and .rbxlx place files are supported')
                    n=int(self.headers.get('Content-Length','0'))
                    if n<=0 or n>MAX_UPLOAD: raise APIError(413,'Upload must be 1 byte to MAX_UPLOAD_BYTES')
                    payload=self.rfile.read(n); digest=hashlib.sha256(payload).hexdigest(); dest=FILES/(gid+ext); tmp=dest.with_suffix(dest.suffix+'.tmp')
                    tmp.write_bytes(payload); os.replace(tmp,dest)
                    db.execute('UPDATE games SET filename=?,size=?,sha256=?,version=version+1,updated=? WHERE id=?',(dest.name,n,digest,int(time.time()),gid)); db.commit()
                    return self.send_json(200,{'id':gid,'filename':filename,'size':n,'sha256':digest,'version':game['version']+1})
                if method=='POST' and len(parts)==4 and parts[3]=='publish':
                    if not game['filename'] or not (FILES/game['filename']).is_file(): raise APIError(409,'Upload a place file before publishing')
                    db.execute('UPDATE games SET published=1,updated=? WHERE id=?',(int(time.time()),gid)); db.commit()
                    return self.send_json(200,{'id':gid,'published':True,'version':game['version']})
                if method=='GET' and len(parts)==3:
                    return self.send_json(200,{'id':gid,'name':game['name'],'description':game['description'],'published':bool(game['published']),'version':game['version'],'size':game['size'],'sha256':game['sha256']})
                if method=='GET' and len(parts)==4 and parts[3]=='download':
                    if not game['published'] and game['owner_id']!=uid: raise APIError(404,'Game not found')
                    if not game['filename']: raise APIError(409,'No uploaded place file')
                    p=FILES/game['filename']; data=p.read_bytes(); self.send_response(200); self.send_header('Content-Type','application/octet-stream'); self.send_header('Content-Length',str(len(data))); self.send_header('Content-Disposition',f'attachment; filename="{game["filename"]}"'); self.send_header('X-Content-SHA256',game['sha256'] or ''); self.end_headers(); self.wfile.write(data); return
                if method=='DELETE' and len(parts)==3:
                    if game['filename']:
                        try: (FILES/game['filename']).unlink()
                        except FileNotFoundError: pass
                    db.execute('DELETE FROM games WHERE id=?',(gid,)); db.commit(); return self.send_json(200,{'deleted':True})
            raise APIError(404,'Endpoint not found')
        except APIError as e: self.send_json(e.status,{'error':e.message})
        except (BrokenPipeError, ConnectionResetError): pass
        except Exception as e:
            print('Internal error:',repr(e)); self.send_json(500,{'error':'Internal server error'})
        finally: db.close()
    def issue_token(self,db,uid):
        token=secrets.token_urlsafe(36); db.execute('INSERT INTO tokens VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),uid,int(time.time())+TOKEN_TTL)); db.commit()
        u=db.execute('SELECT username FROM users WHERE id=?',(uid,)).fetchone()
        return self.send_json(200,{'token':token,'token_type':'Bearer','expires_in':TOKEN_TTL,'user':{'id':uid,'username':u['username']}})

if __name__=='__main__':
    connect(); print(f'MyPlatform API listening on {HOST}:{PORT}; data={DATA}')
    ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
