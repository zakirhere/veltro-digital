import {createServer} from 'node:http'
import {DatabaseSync} from 'node:sqlite'
import {randomBytes,scryptSync,timingSafeEqual} from 'node:crypto'
import {readFileSync} from 'node:fs'
const env=process.env, token=()=>randomBytes(32).toString('hex')
const users=new Map()
for(const name of ['Zakir','Ayaz']){
 const password=env[name.toUpperCase()+'_PASSWORD']
 if(!password||password.length<16||env.ZAKIR_PASSWORD===env.AYAZ_PASSWORD)throw Error('Set two distinct passwords of at least 16 characters')
 const salt=token()
 users.set(name,{salt,digest:scryptSync(password,salt,32)})
}
const db=new DatabaseSync(env.DB_PATH||'veltro.sqlite')
db.exec(`CREATE TABLE IF NOT EXISTS quotes(
 id INTEGER PRIMARY KEY, author TEXT NOT NULL,
 created TEXT DEFAULT CURRENT_TIMESTAMP, data TEXT NOT NULL)`)
const sessions=new Map(), attempts=[]
const files={'/':'../website/index.html','/site.js':'../website/site.js','/admin/':'index.html'}
const publicMode=env.PUBLIC_HTTPS==='1'
const cookie='; Path=/; HttpOnly; SameSite=Strict'+(publicMode?'; Secure':'')
function valid(q){
 const num=(x,max,min=0)=>Number.isFinite(x)&&x>=min&&x<=max
 const str=x=>typeof x==='string'&&x.length<=2000
 return q&&str(q.project)&&q.project.trim()&&str(q.notes)&&
 ['width','depth','height'].every(k=>num(q[k],10000,0.01))&&
 ['shafts','floors','months'].every(k=>Number.isInteger(q[k])&&num(q[k],1000,1))&&
 num(q.extra,1e9)&&num(q.tax,100)&&Array.isArray(q.rows)&&q.rows.length&&q.rows.length<=100&&
 q.rows.every(r=>r&&str(r.name)&&r.name.trim()&&Number.isInteger(r.qty)&&num(r.qty,100000)&&
 num(r.kg,10000)&&(r.rate===null||num(r.rate,1000000)))
}
createServer(async(req,res)=>{
 const path=req.url, post=req.method==='POST'
 res.setHeader('Cache-Control','no-store')
 res.setHeader('X-Frame-Options','DENY')
 res.setHeader('X-Content-Type-Options','nosniff')
 function send(code,data){
  res.writeHead(code,{'Content-Type':'application/json'})
  res.end(JSON.stringify(data))
 }
 try{
 if(req.method==='GET'&&path==='/admin'){res.writeHead(302,{Location:'/admin/'});return res.end()}
 if(req.method==='GET'&&Object.hasOwn(files,path)){
  res.setHeader('Content-Type',path.endsWith('.js')?'text/javascript':'text/html; charset=utf-8')
  return res.end(readFileSync(new URL(files[path],import.meta.url)))
 }
 if(req.headers['x-veltro']!=='1'||(!post&&req.method!=='GET'))return send(403,'Forbidden')
 let body=''
 if(post){
  req.setEncoding('utf8')
  for await(const chunk of req){body+=chunk;if(body.length>64000)return send(413,'Quote too large')}
 }
 const now=Date.now()
 for(const [key,s] of sessions)if(s.until<=now)sessions.delete(key)
 const sid=req.headers.cookie?.match(/(?:^|; *)veltrosid=([a-f0-9]{64})/)?.[1]
 if(post&&path==='/login'){
  while(attempts.length&&attempts[0]<now-60000)attempts.shift()
  if(attempts.length>=12)return send(429,'Wait one minute before retrying')
  attempts.push(now)
  const {name,password}=JSON.parse(body),u=users.get(name)
  if(!u||typeof password!=='string'||!timingSafeEqual(u.digest,scryptSync(password,u.salt,32)))return send(401,'Check your login')
  const id=token()
  sessions.delete(sid)
  sessions.set(id,{name,until:now+28800000})
  res.setHeader('Set-Cookie','veltrosid='+id+cookie+'; Max-Age=28800')
  return send(200,name)
 }
 const user=sessions.get(sid)?.name
 if(!user)return send(401,'Sign in required')
 if(post&&path==='/logout'){
  sessions.delete(sid)
  res.setHeader('Set-Cookie','veltrosid='+cookie+'; Max-Age=0')
  return send(200,true)
 }
 if(path==='/me'&&!post)return send(200,user)
 if(path!=='/quotes')return send(404,'Missing route')
 if(post){
  const q=JSON.parse(body)
  if(!valid(q))return send(400,'Check quantities, dimensions and amounts')
  const id=db.prepare('INSERT INTO quotes(author,data) VALUES (?,?)').run(user,body).lastInsertRowid
  return send(201,id)
 }
 send(200,db.prepare('SELECT * FROM quotes ORDER BY id DESC').all().map(r=>({...r,data:JSON.parse(r.data)})))
 }catch(e){send(e instanceof SyntaxError?400:500,'Request failed')}
}).listen(Number(env.PORT||8080),publicMode?'0.0.0.0':'127.0.0.1')
