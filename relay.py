import os, asyncio, time, re
from aiohttp import web,WSMsgType

rooms={}
async def socket(request):
    code=request.match_info['code']
    host=request.match_info['role']=='host'
    if not re.fullmatch('[A-F0-9]{12}',code):raise web.HTTPBadRequest()
    if host:
        if code in rooms or len(rooms)>=32:raise web.HTTPConflict()
        pair=rooms[code]=[]
    else:
        pair=rooms.get(code)
        if not pair or len(pair)!=1:raise web.HTTPNotFound()
    ws=web.WebSocketResponse(max_msg_size=128,compress=False,heartbeat=30)
    pair.append(ws)
    try:
        await ws.prepare(request)
        start=time.monotonic()
        count=0
        async for message in ws:
            if len(pair)!=2 or message.type!=WSMsgType.BINARY or len(message.data)!=64:break
            now=time.monotonic()
            if now-start>=1:start=now;count=0
            count+=1
            if count>96:break
            await asyncio.wait_for(pair[1 if host else 0].send_bytes(message.data),3)
    finally:
        if rooms.get(code) is pair:rooms.pop(code,None)
        for client in pair:
            if client.prepared:await client.close()
    return ws
app=web.Application(client_max_size=2048)
if os.getenv('DATABASE_URL'):
    import account
    account.install(app)
app.router.add_get('/v1/{role:host|join}/{code}',socket)
async def health(request):
    return web.Response(text='CLUTCH 0.8')
app.router.add_get('/',health)
if __name__=='__main__':
    web.run_app(app,host='0.0.0.0' if os.getenv('RENDER') else '127.0.0.1',port=int(os.getenv('PORT','38721')),access_log=None)


