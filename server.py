"""Independent Bridgewater pilot. Standard Python only; no existing Firebase changes."""
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
import os,json,sqlite3,time,secrets,hashlib,hmac,threading
ROOT=Path(__file__).resolve().parent
CAT={x['id']:x for x in json.loads((ROOT/'menu.json').read_text())}
PASSWORD=os.environ.get('BW_KITCHEN_PASSWORD')
if not PASSWORD: raise SystemExit('Set BW_KITCHEN_PASSWORD before starting. See START_HERE.txt.')
LIVE=os.environ.get('BW_ACCEPT_LIVE_ORDERS')=='yes'
DB=ROOT/'simple-orders.sqlite3';SESSIONS={};LOCK=threading.Lock()
REG=['Pepperoni','Salami','Bacon','Ground beef','Ham','Mushrooms','Green peppers','Hot banana peppers','Jalapenos','Red onions','Pineapple','Green olives','Black olives']
PRE=['Brothers pepperoni','Donair meat','Chicken breast strips','Italian sausage']
with sqlite3.connect(DB) as c:c.execute('CREATE TABLE IF NOT EXISTS orders (number INTEGER PRIMARY KEY AUTOINCREMENT, request TEXT UNIQUE, signature TEXT, body TEXT, done INTEGER DEFAULT 0)')
def clean(v,n):
 if not isinstance(v,str) or len(v)>n:raise ValueError('Invalid or overlong text.')
 return v.strip()
def price_item(raw):
 item=CAT.get(str(raw.get('id')))
 if not item:raise ValueError('Unknown menu item.')
 size=raw.get('size');prices=item['prices']
 if size not in prices:raise ValueError('Invalid size.')
 qty=raw.get('qty')
 if type(qty)!=int or not 1<=qty<=20:raise ValueError('Quantity must be a whole number from 1 to 20.')
 choices=raw.get('choices',[])
 if not isinstance(choices,list) or len(choices)>25 or any(not isinstance(x,str) for x in choices) or len(set(choices))!=len(choices):raise ValueError('Invalid choices.')
 i=list(prices).index(size);cat=item['cat'];allowed={};free=[]
 if cat=='Build Your Own':
  allowed.update({x:[199,299,399,499][i] for x in PRE});allowed['Extra cheese']=[199,299,399,499][i];free+=REG
 if cat in ['Classic Pizza','Gourmet Pizza','Build Your Own']:
  allowed['Stuffed crust']=[399,499,599,699][i]
  if i==1:allowed['Gluten-free crust']=550
 if item['name']=='Donair':allowed['Extra meat & cheese']=[225,299,399,499][i]
 if cat=='Poutine':allowed['Extra cheese']=100 if i==0 else 150
 if cat=='Panzerotti':allowed.update({'Extra meat':399,'Extra cheese':399});free+=['Oven baked','Deep fried']
 if cat=='Wings':free+=['Mild','Medium','Hot','BBQ','Honey Garlic']
 if cat=='Nachos':allowed['Add chicken']=450
 if any(x not in allowed and x not in free for x in choices):raise ValueError('An option is not available for this item.')
 if cat=='Panzerotti' and sum(x in choices for x in ['Oven baked','Deep fried'])!=1:raise ValueError('Choose one cooking method.')
 if cat=='Wings' and sum(x in choices for x in ['Mild','Medium','Hot','BBQ','Honey Garlic'])!=1:raise ValueError('Choose one wings flavour.')
 n=sum(x in REG for x in choices) if cat=='Build Your Own' else 0
 extra=sum(allowed.get(x,0) for x in choices)
 if n:extra+=min(n,5)*[50,100,150,175][i]+max(0,n-5)*[199,275,350,450][i]
 notes=clean(raw.get('notes',''),300)
 if cat=='Specials' and not notes:raise ValueError('Enter choices and drink flavours for your special.')
 return {'id':item['id'],'name':item['name'],'description':item['desc'],'size':size,'choices':choices,'notes':notes,'qty':qty,'unit':prices[size]+extra}
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def answer(self,status,obj,cookie=None):
  b=json.dumps(obj).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(b)))
  if cookie:self.send_header('Set-Cookie',cookie)
  self.end_headers();self.wfile.write(b)
 def authed(self):
  cookies=dict(x.strip().split('=',1) for x in self.headers.get('Cookie','').split(';') if '=' in x)
  return SESSIONS.get(cookies.get('bw_session',''),0)>time.time()
 def do_GET(self):
  path=self.path.split('?')[0]
  if path=='/api/info':return self.answer(200,{'accepting':LIVE})
  if path=='/api/orders':
   if not self.authed():return self.answer(401,{'error':'Kitchen sign-in required.'})
   with sqlite3.connect(DB) as c:rows=c.execute('SELECT number,body,done FROM orders ORDER BY number DESC').fetchall()
   return self.answer(200,[dict(json.loads(body),number=n,done=bool(done)) for n,body,done in rows])
  files={'/':'order-simple.html','/order-simple.html':'order-simple.html','/kitchen-simple.html':'kitchen-simple.html'}
  if path not in files:return self.answer(404,{'error':'Not found'})
  b=(ROOT/files[path]).read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def do_POST(self):
  # Same-origin JSON only; no public CORS permission.
  if self.headers.get('Origin') and self.headers.get('Origin').split('://')[-1]!=self.headers.get('Host'):return self.answer(403,{'error':'Origin rejected.'})
  if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.answer(415,{'error':'JSON required.'})
  try:
   size=int(self.headers.get('Content-Length','0'))
   if not 0<size<=50000:raise ValueError('Invalid request size.')
   data=json.loads(self.rfile.read(size))
   if not isinstance(data,dict):raise ValueError('Invalid request.')
   if self.path=='/api/login':
    if not hmac.compare_digest(str(data.get('password','')),PASSWORD):time.sleep(.3);return self.answer(401,{'error':'Incorrect kitchen password.'})
    token=secrets.token_urlsafe(32);SESSIONS[token]=time.time()+43200
    return self.answer(200,{'ok':True},'bw_session='+token+'; HttpOnly; SameSite=Strict; Path=/'+('; Secure' if os.environ.get('BW_HTTPS')=='yes' else ''))
   if self.path=='/api/complete':
    if not self.authed():return self.answer(401,{'error':'Kitchen sign-in required.'})
    with sqlite3.connect(DB) as c:
     found=c.execute('UPDATE orders SET done=? WHERE number=?',(1 if data.get('done') else 0,int(data['number']))).rowcount
    return self.answer(200 if found else 404,{'ok':bool(found)})
   if self.path!='/api/orders':return self.answer(404,{'error':'Not found'})
   req=clean(data.get('requestId',''),100)
   if not req:raise ValueError('Missing order request ID.')
   raw=data.get('items')
   if not isinstance(raw,list) or not 1<=len(raw)<=50:raise ValueError('Choose 1 to 50 items.')
   items=[price_item(x) for x in raw]
   cust=data.get('customer',{})
   customer={k:clean(cust.get(k,''),limit) for k,limit in [('name',100),('phone',40),('address',250),('notes',500),('fulfillment',20)]}
   if not customer['name'] or len(customer['phone'])<7:raise ValueError('Enter your name and phone number.')
   if customer['fulfillment'] not in ['Pickup','Delivery']:raise ValueError('Choose pickup or delivery.')
   if customer['fulfillment']=='Delivery' and not customer['address']:raise ValueError('Enter a delivery address.')
   if customer['fulfillment']=='Pickup':customer['address']=''
   subtotal=sum(x['qty']*x['unit'] for x in items);tax=(subtotal*14+50)//100
   order={'createdAt':time.time()*1000,'customer':customer,'items':items,'subtotal':subtotal,'tax':tax,'total':subtotal+tax,'demo':not LIVE}
   signature=hashlib.sha256(json.dumps({'customer':customer,'items':items},sort_keys=True).encode()).hexdigest()
   with LOCK,sqlite3.connect(DB) as c:
    row=c.execute('SELECT number,signature FROM orders WHERE request=?',(req,)).fetchone()
    if row:
     if row[1]!=signature:raise ValueError('Order changed; refresh and retry.')
     number=row[0]
    else:number=c.execute('INSERT INTO orders(request,signature,body) VALUES (?,?,?)',(req,signature,json.dumps(order))).lastrowid
   self.answer(200,{'number':number,'total':subtotal+tax,'demo':not LIVE})
  except (ValueError,TypeError,KeyError,json.JSONDecodeError) as e:self.answer(400,{'error':str(e)})
  except Exception:self.answer(500,{'error':'Order service unavailable. Please retry or call the restaurant.'})
if __name__=='__main__':
 port=int(os.environ.get('BW_PORT','8080'));print(f'Independent pilot: http://localhost:{port}/order-simple.html | Kitchen: /kitchen-simple.html | Live: {LIVE}',flush=True)
 ThreadingHTTPServer(('0.0.0.0',port),Handler).serve_forever()
