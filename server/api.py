import math
import os
import secrets
from uuid import UUID, uuid4
import chess
import httpx
import psycopg
from psycopg.rows import dict_row
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from .engine import Engine
from .rules import CONTROLS

app = FastAPI(title="Sigma Chess")
app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("WEB_ORIGINS","http://localhost:8080").split(","),
                   allow_methods=["GET","POST"], allow_headers=["Authorization","Content-Type"])
engine = Engine()
def db():
    return psycopg.connect(os.environ['DATABASE_URL'], row_factory=dict_row,
                           options='-c search_path=chess_app,pg_catalog')

def viewer(authorization: str = Header()):
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Please sign in.")
    try:
        r = httpx.get(os.environ['SUPABASE_URL'].rstrip('/') + '/auth/v1/user',
                      headers={'Authorization':authorization,'apikey':os.environ['SUPABASE_ANON_KEY']},timeout=8)
    except httpx.HTTPError:
        raise HTTPException(503, "Account service unavailable.")
    if r.status_code != 200:
        raise HTTPException(401 if r.status_code < 500 else 503, "Account verification failed.")
    user = r.json()
    meta = user.get('user_metadata') or {}
    name = str(meta.get('name') or meta.get('full_name') or 'Player')[:60]
    with db() as conn:
        conn.execute('insert into profiles(id,name) values (%s,%s) on conflict(id) do nothing',(user['id'],name))
    return UUID(user['id'])

class Start(BaseModel):
    mode: str
    code: str = ''
class Play(BaseModel):
    uci: str
    ply: int

def active(c, uid):
    return c.execute("select * from games where (white_id=%s or black_id=%s) and state in ('waiting','playing') order by created_at limit 1",(uid,uid)).fetchone()

def game(c, gid, uid, lock=False):
    sql = 'select * from games where id=%s and (white_id=%s or black_id=%s)'
    g = c.execute(sql + (' for update' if lock else ''),(gid,uid,uid)).fetchone()
    if not g:
        raise HTTPException(404,'Game unavailable.')
    return g

def replay(g):
    b = chess.Board()
    for uci in g['moves']:
        b.push_uci(uci)
    return b

def snapshot(c,g,uid):
    b = replay(g)
    names = c.execute('select id,name from profiles where id=%s or id=%s',(g['white_id'],g['black_id'])).fetchall()
    players = {p['id']:p['name'] for p in names}
    return dict(id=str(g['id']),mode=g['mode'],state=g['state'],code=g['code'],moves=g['moves'],
                checkedKing=chess.square_name(b.king(b.turn)) if b.is_check() else None,
                fen=b.fen(), result=g['result'],white=players[g['white_id']],
                black=players.get(g['black_id'], 'Sigma' if g['mode']=='ai' else 'Opponent'),
                myWhite=uid==g['white_id'],legal=[m.uci() for m in b.legal_moves] if g['state']=='playing' else [])

@app.get('/v1/time-controls')
def time_controls():
    return {'items': CONTROLS}

@app.get('/me')
def me(uid=Depends(viewer)):
    with db() as c:
        p = c.execute('select name,rating from profiles where id=%s',(uid,)).fetchone()
        g = active(c,uid)
        return {**p, 'game':snapshot(c,g,uid) if g else None}

@app.post('/games')
def start(req:Start,uid=Depends(viewer)):
    if req.mode not in ('friend','random','ai'):
        raise HTTPException(400,'Unknown mode.')
    with db() as c:
        # Serialize lobby changes so retries and simultaneous joins share one game.
        c.execute('select pg_advisory_xact_lock(817201)')
        existing = active(c,uid)
        if existing:
            return snapshot(c,existing,uid)
        pending = None
        if req.mode=='friend' and req.code:
            pending = c.execute("select * from games where code=%s and mode='friend' and state='waiting' for update",(req.code.strip().upper(),)).fetchone()
            if not pending:
                raise HTTPException(404,'Invitation unavailable.')
        if req.mode=='random':
            pending = c.execute("select * from games where mode='random' and state='waiting' order by created_at limit 1 for update").fetchone()
        if pending:
            g = c.execute("update games set black_id=%s,state='playing',code=null where id=%s returning *",(uid,pending['id'])).fetchone()
        else:
            g = c.execute('insert into games(id,mode,white_id,state,code) values(%s,%s,%s,%s,%s) returning *',
                          (uuid4(),req.mode,uid,'playing' if req.mode=='ai' else 'waiting',
                           secrets.token_hex(6).upper() if req.mode=='friend' else None)).fetchone()
        return snapshot(c,g,uid)

@app.get('/games/{gid}')
def read_game(gid:UUID,uid=Depends(viewer)):
    with db() as c:
        return snapshot(c,game(c,gid,uid),uid)

def finish(c,g,result):
    c.execute("update games set state='finished',result=%s where id=%s",(result,g['id']))
    if g['mode'] != 'random':
        return
    ratings = {r['id']:r['rating'] for r in c.execute('select id,rating from profiles where id in (%s,%s) order by id for update',(g['white_id'],g['black_id']))}
    diff = ratings[g['black_id']] - ratings[g['white_id']]
    actual = {'1-0':1,'0-1':0,'1/2-1/2':.5}[result]
    delta = round(24 * (actual - 1/(1 + math.pow(10,diff/400))))
    for side, change in [('white_id',delta),('black_id',-delta)]:
        c.execute('update profiles set rating=rating+%s where id=%s',(change,g[side]))

@app.post('/games/{gid}/move')
def move(gid:UUID,req:Play,uid=Depends(viewer)):
    with db() as c:
        g = game(c,gid,uid,True)
        b = replay(g)
        if g['state']!='playing' or len(g['moves'])!=req.ply or (g['white_id']==uid)!=b.turn:
            raise HTTPException(409,'Position changed. Refresh the game.')
        try:
            candidate = b.parse_uci(req.uci)
        except ValueError:
            raise HTTPException(400,'Illegal move.')
        if not candidate or candidate.uci() != req.uci or candidate not in b.legal_moves:
            raise HTTPException(400,'Illegal move.')
        b.push(candidate)
        if g['mode']=='ai' and not b.is_game_over():
            b.push(engine.reply(b))
        c.execute('update games set moves=%s where id=%s',([m.uci() for m in b.move_stack],gid))
        if b.is_game_over():
            finish(c,g,b.result())
        return snapshot(c,game(c,gid,uid),uid)

@app.post('/games/{gid}/leave')
def leave(gid:UUID,uid=Depends(viewer)):
    with db() as c:
        g = game(c,gid,uid,True)
        if g['state']=='waiting':
            c.execute("update games set state='cancelled',code=null where id=%s",(gid,))
        elif g['state']=='playing':
            finish(c,g,'0-1' if uid==g['white_id'] else '1-0')
        return snapshot(c,game(c,gid,uid),uid)
