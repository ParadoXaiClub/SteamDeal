#!/usr/bin/env python3
"""Steam Price Intelligence: local-first Steam prices and observed history."""
import csv
import io
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get('SPI_DATABASE', ROOT / 'steam_prices.sqlite3'))
HOST = os.environ.get('SPI_HOST', '127.0.0.1')
PORT = int(os.environ.get('SPI_PORT', '8000'))
REGIONS = {'JP':'JPY','US':'USD','CN':'CNY','KR':'KRW','GB':'GBP','EU':'EUR','CA':'CAD','AU':'AUD','TW':'TWD','HK':'HKD','BR':'BRL','IN':'INR'}
CACHE_SECONDS = 15 * 60
_lock = threading.Lock()
_last_request = 0.0

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
class ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_value, traceback):
        try: return super().__exit__(exc_type, exc_value, traceback)
        finally: self.close()

def connect():
    db = sqlite3.connect(DB, timeout=30, factory=ClosingConnection)
    db.row_factory = sqlite3.Row
    return db

def init_db():
    with connect() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS games(appid INTEGER PRIMARY KEY, name TEXT NOT NULL, image TEXT, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY, appid INTEGER NOT NULL, region TEXT NOT NULL, currency TEXT, initial INTEGER, final INTEGER, discount INTEGER, observed_at TEXT NOT NULL, source TEXT NOT NULL, status TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS snap_idx ON snapshots(appid,region,observed_at);
        CREATE TABLE IF NOT EXISTS tracking(appid INTEGER NOT NULL, region TEXT NOT NULL, target_price INTEGER, target_discount INTEGER, low_alert INTEGER NOT NULL DEFAULT 0, added_at TEXT NOT NULL, PRIMARY KEY(appid,region));
        ''')

def request_json(url):
    global _last_request
    # Keep a conservative global pace, including concurrent browser requests.
    with _lock:
        delay = 0.35 - (time.monotonic() - _last_request)
        if delay > 0: time.sleep(delay)
        _last_request = time.monotonic()
    req = urllib.request.Request(url, headers={'User-Agent':'SteamPriceIntelligence/1.0 (local personal price research)', 'Accept':'application/json'})
    with urllib.request.urlopen(req, timeout=15) as response:
        result = response.headers.get('X-EResult')
        if result == '15':
            raise ValueError('Steam 拒绝匿名访问心愿单（EResult 15）。请检查个人资料和游戏详情的公开设置；也可能存在其他访问限制。')
        if result and result != '1':
            raise ValueError('Steam 返回错误状态 EResult ' + result + '，请稍后重试。')
        return json.load(response)

def valid_appid(value):
    s = str(value)
    if not re.fullmatch(r'[0-9]{1,10}', s) or int(s) < 1: raise ValueError('AppID 必须是正整数')
    return int(s)

def valid_region(value):
    value = str(value).upper()
    # Steam accepts country codes beyond the preset list.
    if not re.fullmatch(r'[A-Z]{2}', value): raise ValueError('地区必须是两位国家代码')
    return value

def search(term):
    term = str(term).strip()
    if not term or len(term) > 150: raise ValueError('请输入不超过 150 字的游戏名称')
    url = 'https://store.steampowered.com/api/storesearch/?' + urllib.parse.urlencode({'term':term,'l':'english','cc':'JP'})
    data = request_json(url)
    return [{'appid':x['id'],'name':x.get('name',''), 'image':x.get('tiny_image','')} for x in data.get('items',[]) if x.get('id')]

def price(appid, region, refresh=False):
    appid, region = valid_appid(appid), valid_region(region)
    with connect() as db:
        row = db.execute('''SELECT s.*, g.name,g.image FROM snapshots s JOIN games g ON g.appid=s.appid
          WHERE s.appid=? AND s.region=? ORDER BY s.id DESC LIMIT 1''',(appid, region)).fetchone()
        if row and not refresh:
            age = time.time() - datetime.fromisoformat(row['observed_at']).timestamp()
            if age < CACHE_SECONDS: return enrich(dict(row), db, cached=True)
    url = 'https://store.steampowered.com/api/appdetails?' + urllib.parse.urlencode({'appids':appid,'cc':region.lower(),'l':'english'})
    data = request_json(url).get(str(appid), {})
    if not data.get('success') or not isinstance(data.get('data'), dict): raise ValueError('Steam 未返回此游戏在该地区的数据；可能不存在、受地区限制或暂时不可用')
    game = data['data']; p = game.get('price_overview')
    if p:
        currency, initial, final, discount, status = p.get('currency'), p.get('initial'), p.get('final'), p.get('discount_percent',0), 'priced'
    elif game.get('is_free'):
        currency, initial, final, discount, status = None, 0, 0, 0, 'free'
    else:
        currency, initial, final, discount, status = None, None, None, None, 'unavailable'
    stamp = now()
    with connect() as db:
        db.execute('INSERT INTO games VALUES(?,?,?,?) ON CONFLICT(appid) DO UPDATE SET name=excluded.name,image=excluded.image,updated_at=excluded.updated_at',(appid,game.get('name',str(appid)),game.get('header_image',''),stamp))
        cur = db.execute('INSERT INTO snapshots(appid,region,currency,initial,final,discount,observed_at,source,status) VALUES(?,?,?,?,?,?,?,?,?)',(appid,region,currency,initial,final,discount,stamp,'Steam Store appdetails',status))
        row = db.execute('SELECT s.*,g.name,g.image FROM snapshots s JOIN games g ON g.appid=s.appid WHERE s.id=?',(cur.lastrowid,)).fetchone()
        return enrich(dict(row),db,cached=False)

def enrich(row, db, cached=False):
    # Exclude the current observation; local snapshots never prove complete lifetime history.
    old = db.execute('''SELECT MIN(final) AS low, MIN(observed_at) AS start, COUNT(*) AS n FROM snapshots
       WHERE appid=? AND region=? AND status='priced' AND currency=? AND id<>?''',(row['appid'],row['region'],row['currency'],row['id'])).fetchone()
    low = old['low'] if old else None
    date = None
    if low is not None:
        x = db.execute('''SELECT MIN(observed_at) FROM snapshots WHERE appid=? AND region=? AND status='priced' AND currency=? AND final=? AND id<>?''',(row['appid'],row['region'],row['currency'],low,row['id'])).fetchone()
        date = x[0]
    row.update({'cached':cached,'history':{'prior_low':low,'prior_low_date':date,'coverage_start':old['start'] if old else None,'observations':old['n'] if old else 0,'source':'本地 Steam Store 价格快照','complete':False},'assessment':'数据不足'})
    if row['status']=='priced' and low is not None:
        row['observed_comparison'] = '低于本地此前记录' if row['final'] < low else '持平本地此前最低' if row['final'] == low else '接近本地此前最低' if low > 0 and row['final'] <= low * 1.1 else '高于本地此前最低'
    return row

def history(appid, region, refresh=False):
    appid, region = valid_appid(appid), valid_region(region)
    with connect() as db:
        rows = db.execute('SELECT final,currency,observed_at,source,status FROM snapshots WHERE appid=? AND region=? ORDER BY observed_at,id LIMIT 5000', (appid, region)).fetchall()
    return {'points': [dict(r) for r in rows], 'complete': False, 'source': '本地 Steam Store 价格快照', 'coverage_start': rows[0]['observed_at'] if rows else None}

def wishlist(steamid):
    steamid=str(steamid).strip()
    if not re.fullmatch(r'7656119[0-9]{10}',steamid): raise ValueError('请输入有效格式的 SteamID64（17 位数字）')
    # This endpoint returns AppIDs only; prices supply names on subsequent lookup.
    url='https://api.steampowered.com/IWishlistService/GetWishlist/v1/?'+urllib.parse.urlencode({'steamid':steamid})
    data=request_json(url)
    response=data.get('response') if isinstance(data,dict) else None
    if not isinstance(response,dict) or 'items' not in response:
        raise ValueError('无法读取心愿单：可能为空、非公开，或 Steam 接口不可用')
    items=response['items']
    if not isinstance(items,list): raise ValueError('Steam 返回的心愿单格式无法识别')
    return [{'appid':valid_appid(x['appid']),'name':str(x['appid'])} for x in items if isinstance(x,dict) and x.get('appid')]

def tracking():
    with connect() as db:
        rows=db.execute('SELECT t.*,g.name,g.image FROM tracking t LEFT JOIN games g ON g.appid=t.appid ORDER BY t.added_at DESC').fetchall()
        result=[]
        for r in rows:
            d=dict(r)
            latest=db.execute('SELECT s.*,g.name,g.image FROM snapshots s JOIN games g ON g.appid=s.appid WHERE s.appid=? AND s.region=? ORDER BY s.id DESC LIMIT 1',(r['appid'],r['region'])).fetchone()
            d['price']=enrich(dict(latest),db,True) if latest else None
            result.append(d)
        return result

def save_tracking(data):
    appid=valid_appid(data.get('appid','')); region=valid_region(data.get('region','JP'))
    target=data.get('target_price'); discount=data.get('target_discount')
    if target in ('',None): target=None
    else:
        target=int(target)
        if target < 0: raise ValueError('目标价格不能为负数')
    if discount in ('',None): discount=None
    else:
        discount=int(discount)
        if not 0<=discount<=100: raise ValueError('目标折扣应在 0 到 100 之间')
    with connect() as db:
        db.execute('''INSERT INTO tracking VALUES(?,?,?,?,?,?) ON CONFLICT(appid,region) DO UPDATE SET target_price=excluded.target_price,target_discount=excluded.target_discount,low_alert=excluded.low_alert''',(appid,region,target,discount,int(bool(data.get('low_alert'))),now()))
    return {'ok':True}

def export_rows():
    rows=tracking(); out=[]
    for r in rows:
        p=r['price'] or {}; h=p.get('history',{})
        out.append([r['appid'],r['name'] or '',r['region'],p.get('currency') or '',p.get('initial'),p.get('final'),p.get('discount'),h.get('prior_low'),h.get('prior_low_date'),h.get('coverage_start'),'数据不足',p.get('observed_at'),p.get('source'),r['target_price'],r['target_discount'],r['low_alert']])
    return out
HEADERS=['AppID','名称','地区','币种','原价（最小货币单位）','现价（最小货币单位）','折扣百分比','本地此前最低价','本地最低价观察时间 UTC','本地记录起始时间 UTC','史低判断','观察时间 UTC','数据来源','目标价格（最小货币单位）','目标折扣','史低提醒']
def csv_bytes():
    s=io.StringIO(newline=''); w=csv.writer(s); w.writerow(HEADERS)
    for row in export_rows():
        # Defend against spreadsheet formula injection in game titles.
        w.writerow([("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v) for v in row])
    return b'\xef\xbb\xbf'+s.getvalue().encode('utf-8')
def xlsx_bytes():
    rows=[HEADERS]+export_rows(); sheet=[]
    for i,row in enumerate(rows,1):
        cells=[]
        for j,v in enumerate(row):
            if v is None: continue
            n=j+1; col=''
            while n: n,rem=divmod(n-1,26); col=chr(65+rem)+col
            ref=f'{col}{i}'
            if isinstance(v,(int,float)): cells.append(f'<c r="{ref}"><v>{v}</v></c>')
            else: cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(v))}</t></is></c>')
        sheet.append(f'<row r="{i}">'+''.join(cells)+'</row>')
    files={'[Content_Types].xml':'<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>','_rels/.rels':'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>','xl/workbook.xml':'<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Tracking" sheetId="1" r:id="rId1"/></sheets></workbook>','xl/_rels/workbook.xml.rels':'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>','xl/worksheets/sheet1.xml':'<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'+''.join(sheet)+'</sheetData></worksheet>'}
    output=io.BytesIO()
    with ZipFile(output,'w',ZIP_DEFLATED) as z:
        for name,content in files.items(): z.writestr(name,content)
    return output.getvalue()

class Handler(BaseHTTPRequestHandler):
    def log_request(self, code='-', size='-'):
        # Never write URL query strings (including SteamIDs) to access logs.
        self.log_message('"%s %s %s" %s %s', self.command,
                         urllib.parse.urlsplit(self.path).path, self.request_version,
                         str(code), str(size))
    def respond(self,code,body,ctype='application/json; charset=utf-8',extra=None):
        if isinstance(body,(dict,list)): body=json.dumps(body,ensure_ascii=False).encode()
        elif isinstance(body,str): body=body.encode()
        self.send_response(code); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(body))); self.send_header('X-Content-Type-Options','nosniff')
        if extra:
            for k,v in extra.items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        u=urllib.parse.urlparse(self.path); q=urllib.parse.parse_qs(u.query)
        try:
            if u.path=='/': return self.respond(200,(ROOT/'static/index.html').read_bytes(),'text/html; charset=utf-8')
            if u.path in ('/static/app.js','/static/style.css'):
                return self.respond(200,(ROOT/u.path.lstrip('/')).read_bytes(),'text/javascript; charset=utf-8' if u.path.endswith('.js') else 'text/css; charset=utf-8')
            if u.path=='/api/search': return self.respond(200,search(q.get('q',[''])[0]))
            if u.path=='/api/price': return self.respond(200,price(q.get('appid',[''])[0],q.get('region',['JP'])[0],q.get('refresh',['0'])[0]=='1'))
            if u.path=='/api/history': return self.respond(200,history(q.get('appid',[''])[0],q.get('region',['JP'])[0],q.get('refresh',['0'])[0]=='1'))
            if u.path=='/api/wishlist': return self.respond(200,wishlist(q.get('steamid',[''])[0]))
            if u.path=='/api/tracking': return self.respond(200,tracking())
            if u.path=='/api/export.csv': return self.respond(200,csv_bytes(),'text/csv; charset=utf-8',{'Content-Disposition':'attachment; filename="steam-prices.csv"'})
            if u.path=='/api/export.xlsx': return self.respond(200,xlsx_bytes(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',{'Content-Disposition':'attachment; filename="steam-prices.xlsx"'})
            self.respond(404,{'error':'未找到'})
        except (ValueError,KeyError) as e: self.respond(400,{'error':str(e)})
        except (urllib.error.URLError,TimeoutError, OSError, json.JSONDecodeError) as e: self.respond(502,{'error':'Steam 请求失败或响应无法解析，请稍后重试：'+str(e)})
    def do_POST(self):
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length>100000: raise ValueError('请求过大')
            data=json.loads(self.rfile.read(length) or b'{}')
            if self.path=='/api/tracking': return self.respond(200,save_tracking(data))
            if self.path=='/api/tracking/delete':
                with connect() as db: db.execute('DELETE FROM tracking WHERE appid=? AND region=?',(valid_appid(data.get('appid','')),valid_region(data.get('region','JP'))))
                return self.respond(200,{'ok':True})
            self.respond(404,{'error':'未找到'})
        except (ValueError,TypeError,json.JSONDecodeError) as e: self.respond(400,{'error':str(e)})

if __name__=='__main__':
    init_db(); print(f'Steam Price Intelligence: http://{HOST}:{PORT}',flush=True)
    ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
