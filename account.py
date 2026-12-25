import ssl, asyncio, hashlib, os, secrets, time, uuid, logging
from pathlib import Path
import asyncpg, jwt
from aiohttp import web

AUTH=os.environ['AUTH_URL']
KEYS=jwt.PyJWKClient(AUTH+'/.well-known/jwks.json',timeout=10)
COST=(0,220,260,300,80,120,340,380,420)
pending={}
sessions={}
def digest(value):return hashlib.sha256(value.encode()).digest()
def clean():
    now=time.monotonic()
    for store in (pending,sessions):
        for k in list(store):
            if store[k][0]<now:store.pop(k,None)
async def pool(app):
    app['db']=await asyncpg.create_pool(os.environ['DATABASE_URL'].split('?')[0],ssl=ssl.create_default_context(),min_size=0,max_size=5,command_timeout=8)
    async with app['db'].acquire() as db:
        await db.fetch('select id from clutch.google_players limit 0')
        await db.fetch('select owner from clutch.items limit 0')
        await db.fetch('select id from clutch.profiles limit 0')
    yield
    await app['db'].close()
async def page(req):
    name={'/login':'login.html','/login.js':'login.js','/auth/callback':'auth-callback.html'}[req.path]
    return web.FileResponse(Path(__file__).with_name(name),headers={'Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','Cache-Control':'no-store'})
async def inventory(db,user):
    row=await db.fetchrow('select credits from clutch.profiles where id=$1',user)
    items=await db.fetch('select item*10+finish as id from clutch.items where owner=$1',user)
    return dict(player=str(user),credits=row['credits'],items=[x['id'] for x in items])
def verify(token):
    key=KEYS.get_signing_key_from_jwt(token)
    return uuid.UUID(jwt.decode(token,key.key,algorithms=['EdDSA'],options={'verify_aud':False,'require':['sub','exp','iat']})['sub'])
async def account(req):
    clean()
    op=req.match_info['op']
    try:body=await req.json()
    except Exception:raise web.HTTPBadRequest()
    if not isinstance(body,dict):raise web.HTTPBadRequest()
    def response(**data):return web.json_response(data,headers={'Cache-Control':'no-store'})
    if op=='start':
        if len(pending)>512:raise web.HTTPTooManyRequests()
        ticket=secrets.token_urlsafe(24);secret=secrets.token_urlsafe(32)
        pending[ticket]=[time.monotonic()+300,digest(secret),None,None]
        return response(ticket=ticket,secret=secret)
    token=req.headers.get('Authorization','').removeprefix('Bearer ')
    if op in ('bind','poll'):
        ticket=str(body.get('ticket',''))
        state=pending.get(ticket)
        if not state:raise web.HTTPGone()
        if op=='bind':
            if req.headers.get('Origin')!='https://clutch-room-relay.onrender.com':raise web.HTTPForbidden()
            try:user=await asyncio.to_thread(verify,token)
            except Exception as exc:
                logging.warning("Google token verification failed: %s",type(exc).__name__)
                raise web.HTTPUnauthorized()
            async with req.app['db'].acquire() as db:
                if not await db.fetchval('select exists(select from clutch.google_players where id=$1)',user):raise web.HTTPForbidden()
                await db.execute('insert into clutch.profiles(id) values($1) on conflict do nothing',user)
            if state[2] is not None:
                if state[2]!=user:raise web.HTTPConflict()
                return response(ok=True)
            state[2]=user
            return response(ok=True)
        if not secrets.compare_digest(state[1],digest(token)):raise web.HTTPForbidden()
        if not state[2]:return response(wait=True)
        user=state[2]
        # A lost response must not consume the login ticket. Repeated polls
        # with the same secret return the same session until the ticket expires.
        if state[3] is None:
            state[3]=secrets.token_urlsafe(32)
            sessions[digest(state[3])]=(time.monotonic()+43200,user)
        token=state[3]
        async with req.app['db'].acquire() as db:return response(token=token,**await inventory(db,user))
    session=sessions.get(digest(token))
    if not session:raise web.HTTPUnauthorized()
    user=session[1]
    if op=='logout':
        sessions.pop(digest(token),None)
        return response(ok=True)
    async with req.app['db'].acquire() as db,db.transaction():
        balance=await db.fetchval('select credits from clutch.profiles where id=$1 for update',user)
        if op=='buy':
            item,skin=body.get('item'),body.get('finish')
            if type(item)!=int or type(skin)!=int or not(0<=item<12 and 1<=skin<=8):raise web.HTTPBadRequest()
            if balance>=COST[skin]:
                inserted=await db.fetchval('insert into clutch.items values($1,$2,$3) on conflict do nothing returning true',user,item,skin)
                if inserted:await db.execute('update clutch.profiles set credits=credits-$2 where id=$1',user,COST[skin])
        elif op=='begin':
            ticket=secrets.token_urlsafe(24)
            await db.execute('update clutch.profiles set started=now(),ticket=$2 where id=$1',user,ticket)
            return response(ticket=ticket,**await inventory(db,user))
        elif op=='result':
            kills=body.get('kills')
            if type(kills)!=int or not 0<=kills<=20:raise web.HTTPBadRequest()
            reward=(120 if body.get('won') is True else 60)+5*kills
            await db.execute("""update clutch.profiles set credits=credits+$3,ticket=null where id=$1 and ticket=$2
                and started between now()-interval '2 hours' and now()-interval '5 seconds'""",user,str(body.get('ticket','')),reward)
        elif op!='inventory':raise web.HTTPNotFound()
        return response(**await inventory(db,user))
def install(app):
    app.cleanup_ctx.append(pool)
    app.router.add_get('/auth/callback',page)
    app.router.add_get('/login',page)
    app.router.add_get('/login.js',page)
    app.router.add_post('/account/{op}',account)

