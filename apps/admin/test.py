import subprocess, os, tempfile, secrets, time, json, http.client
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    env=dict(os.environ,PORT='18291',PUBLIC_HTTPS='0',DB_PATH=tmp+'/test.sqlite',
             ZAKIR_PASSWORD=secrets.token_hex(), AYAZ_PASSWORD=secrets.token_hex())
    def call(path,data=None,cookie='',status=200):
        c=http.client.HTTPConnection('127.0.0.1',18291)
        c.request('GET' if data is None else 'POST',path,json.dumps(data) if data is not None else None,{'Cookie':cookie,'X-Veltro':'1'})
        r=c.getresponse()
        body=r.read()
        assert r.status==status,(r.status,body)
        return r.getheader('Set-Cookie','').split(';')[0],body
    quote=dict(project='Thane',width=1.5,depth=1.5,height=100,shafts=1,floors=30,months=3,extra=0,tax=0,notes='',rows=[dict(name='Ledger',qty=400,kg=4.4,rate=None)])
    for name in ['Zakir','Ayaz']:
        p=subprocess.Popen(['node',str(Path(__file__).with_name('server.mjs'))],env=env)
        try:
            time.sleep(1)
            assert b'Veltro' in call('/')[1]
            assert b'Quote workspace' in call('/admin/')[1]
            call('/quotes',status=401)
            call('/login',dict(name=name,password='wrong'),status=401)
            sid=call('/login',dict(name=name,password=env[name.upper()+'_PASSWORD']))[0]
            call('/quotes',dict(quote,shafts=-1),sid,400)
            if name=='Zakir':
                call('/quotes',quote,sid,201)
            else:
                record=json.loads(call('/quotes',cookie=sid)[1])[0]
                assert record['author']=='Zakir' and record['data']==quote
                call('/quotes',dict(quote,months=5),sid,201)
                assert len(json.loads(call('/quotes',cookie=sid)[1]))==2
            call('/logout',{},sid)
            call('/quotes',cookie=sid,status=401)
        finally:
            p.terminate()
            p.wait()
print('Passed')
