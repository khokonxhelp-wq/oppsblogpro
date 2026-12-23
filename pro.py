import os, json, time, tempfile, threading, secrets
from functools import wraps
from flask import Flask, request, jsonify, Response

app = Flask(__name__)
DATA_FILE = os.environ.get("SUBSCRIPTIONS_FILE", "subscriptions.json")
ADMIN_KEY = os.environ.get("ADMIN_KEY", "")
_lock = threading.RLock()
PLANS = {
    "monthly": {"name": "Monthly", "price_bdt": 100, "days": 30},
    "yearly": {"name": "Yearly", "price_bdt": 300, "days": 365},
    "lifetime": {"name": "Lifetime", "price_bdt": 1200, "days": None},
}

def now_ts():
    return int(time.time())

def load_db():
    with _lock:
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return {"subscriptions": {}}
            if not isinstance(data.get("subscriptions"), dict):
                data["subscriptions"] = {}
            return data
        except FileNotFoundError:
            return {"subscriptions": {}}
        except (json.JSONDecodeError, OSError):
            app.logger.exception("Subscription database read failed")
            return {"subscriptions": {}}

def save_db(data):
    folder = os.path.dirname(os.path.abspath(DATA_FILE))
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="subscriptions_", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, DATA_FILE)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

def is_active(record):
    if not record or record.get("status") != "active":
        return False
    expiry = record.get("expires_at")
    return expiry is None or int(expiry) > now_ts()

def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not ADMIN_KEY:
            return jsonify(error="ADMIN_KEY environment variable is not configured"), 503
        supplied = request.headers.get("X-Admin-Key", "") or request.args.get("admin_key", "")
        if not secrets.compare_digest(str(supplied), str(ADMIN_KEY)):
            return jsonify(error="Unauthorized"), 401
        return fn(*args, **kwargs)
    return wrapped

@app.get("/")
def home():
    return Response("<!doctype html><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><body style='font:16px Arial;background:#0b1020;color:#fff;padding:40px'><h1>OppsVlog Pro API</h1><p>Subscription service is online.</p><a style='color:#a5b4fc' href='/admin'>Open Admin Dashboard</a></body>", mimetype="text/html")

@app.get("/health")
def health():
    return jsonify(ok=True, service="OppsVlog Pro", timestamp=now_ts())

@app.get("/api/status")
def subscription_status():
    app_id = (request.args.get("app_id") or "").strip()
    if not app_id or len(app_id) > 128:
        return jsonify(error="Valid app_id is required"), 400
    record = load_db()["subscriptions"].get(app_id)
    active = is_active(record)
    if not record:
        return jsonify(app_id=app_id, is_pro=False, plan="free", expires_at=None, status="inactive")
    return jsonify(app_id=app_id, is_pro=active,
        plan=record.get("plan", "free") if active else "free",
        expires_at=record.get("expires_at"), status="active" if active else "expired",
        activated_at=record.get("activated_at"))

@app.get("/api/plans")
def plans():
    return jsonify(plans=PLANS, currency="BDT")

@app.get("/admin")
def admin_page():
    html = r'''<!doctype html>
<html lang="bn"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OppsVlog Pro Admin</title><style>
:root{--bg:#090d19;--panel:#121a2b;--line:#263550;--text:#eef3ff;--muted:#93a4c2;--pink:#fb5688;--purple:#8b70ff}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 15% 0%,#1a2850 0,transparent 38%),var(--bg);color:var(--text);font:14px Inter,system-ui,Arial,sans-serif;min-height:100vh}
.shell{max-width:1180px;margin:auto;padding:28px 22px 60px}.top,.hero,.toolbar{display:flex;justify-content:space-between;align-items:center;gap:16px}
.brand{display:flex;align-items:center;gap:13px}.logo{width:46px;height:46px;border-radius:15px;background:linear-gradient(135deg,var(--pink),var(--purple));display:grid;place-items:center;font-size:22px;font-weight:900}
.brand h1{font-size:20px;margin:0}.brand p,.sub{margin:4px 0 0;color:var(--muted);font-size:12px}.pill{border:1px solid #285447;color:#8bf0c8;background:#12352d;padding:8px 12px;border-radius:99px;font-size:12px}
.hero{margin:28px 0 20px}.hero h2{font-size:29px;margin:0 0 7px}.hero p{margin:0;color:var(--muted)}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:20px}.stat,.panel{background:linear-gradient(145deg,#17243b,#101a2d);border:1px solid var(--line);border-radius:18px;box-shadow:0 14px 38px #0002}
.stat{padding:18px}.label{color:var(--muted);font-size:12px}.num{font-size:27px;font-weight:750;margin-top:8px}.hint{font-size:11px;color:#7e91b1;margin-top:4px}
.layout{display:grid;grid-template-columns:minmax(280px,370px) 1fr;gap:16px;align-items:start}.panel{padding:20px}.panel h3{font-size:16px;margin:0 0 5px}
label{display:block;color:#b8c5dc;font-size:12px;margin:14px 0 7px}input,select{width:100%;background:#0b1425;border:1px solid #2b3c59;border-radius:10px;padding:12px 13px;color:var(--text);outline:none}
input:focus,select:focus{border-color:#927dff}button{border:0;border-radius:10px;padding:12px 15px;font-weight:700;cursor:pointer;color:white;background:linear-gradient(100deg,var(--pink),var(--purple))}
button:disabled{opacity:.55;cursor:wait}.full{width:100%;margin-top:17px}.secondary{background:#243550;border:1px solid #354968}.danger{background:#4a2030;border:1px solid #713146;color:#ffb2bf}
.message{display:none;padding:11px 12px;border-radius:10px;margin-top:14px;font-size:12px}.message.ok{display:block;background:#12372f;color:#8af0c6}.message.err{display:block;background:#3d1d2b;color:#ffb1bf}
.toolbar{margin-bottom:13px}.toolbar input{max-width:250px}.tablewrap{overflow:auto}table{width:100%;border-collapse:collapse;min-width:560px}
th{text-align:left;color:#8094b6;font-size:11px;text-transform:uppercase;padding:12px 10px;border-bottom:1px solid var(--line)}td{padding:14px 10px;border-bottom:1px solid #22314a;font-size:12px;vertical-align:middle}
.id{font-family:ui-monospace,monospace;color:#c5d1e7;max-width:190px;overflow-wrap:anywhere}.badge{display:inline-block;border-radius:99px;padding:5px 9px;font-size:10px;font-weight:700}
.active{background:#123b31;color:#83edc4}.expired{background:#442b1c;color:#f4c17c}.inactive{background:#33243a;color:#d2a7ef}.actions button{font-size:10px;padding:7px 9px}
.empty{padding:28px;text-align:center;color:var(--muted)}.login{max-width:420px;margin:11vh auto;padding:25px}.hidden{display:none!important}.foot{color:#667b9e;font-size:11px;margin-top:18px}
@media(max-width:850px){.grid{grid-template-columns:repeat(2,1fr)}.layout{grid-template-columns:1fr}.hero{align-items:flex-start;flex-direction:column}}
@media(max-width:480px){.shell{padding:20px 13px 40px}.grid{gap:9px}.stat{padding:13px}.stat .num{font-size:23px}.hero h2{font-size:24px}}
</style></head><body>
<div id="login" class="panel login"><div class="brand"><div class="logo">O</div><div><h1>OppsVlog Pro</h1><p>Secure admin access</p></div></div>
<h3 style="margin-top:26px">Admin sign in</h3><p class="sub">ড্যাশবোর্ড ব্যবহার করতে Render ADMIN_KEY দিন।</p>
<label>Admin Key</label><input id="loginKey" type="password" placeholder="Enter secret key" autocomplete="current-password">
<button class="full" onclick="signIn()">OPEN DASHBOARD →</button><div id="loginMsg" class="message"></div></div>
<div id="app" class="shell hidden"><header class="top"><div class="brand"><div class="logo">O</div><div><h1>OppsVlog Pro</h1><p>Subscription control center</p></div></div><div class="pill">● API SERVICE</div></header>
<section class="hero"><div><h2>Dashboard overview</h2><p>সাবস্ক্রিপশন, পেমেন্ট যাচাই এবং Pro access পরিচালনা করুন।</p></div><button class="secondary" onclick="refreshAll()">↻ Refresh data</button></section>
<section class="grid">
<div class="stat"><div class="label">TOTAL USERS</div><div class="num" id="total">—</div><div class="hint">সার্ভারে সংরক্ষিত অ্যাকাউন্ট</div></div>
<div class="stat"><div class="label">ACTIVE PRO</div><div class="num" id="active">—</div><div class="hint">সক্রিয় সাবস্ক্রিপশন</div></div>
<div class="stat"><div class="label">EXPIRED / OFF</div><div class="num" id="off">—</div><div class="hint">মেয়াদ শেষ বা বন্ধ</div></div>
<div class="stat"><div class="label">LIFETIME</div><div class="num" id="life">—</div><div class="hint">আজীবন Pro সদস্য</div></div></section>
<section class="layout"><div class="panel"><h3>Activate subscription</h3><p class="sub">পেমেন্ট যাচাই করে App ID-তে Pro চালু করুন।</p>
<label>User App ID</label><input id="appId" placeholder="Paste user App ID">
<label>Choose plan</label><select id="plan"><option value="monthly">Monthly · ৳100 / 30 days</option><option value="yearly">Yearly · ৳300 / 365 days</option><option value="lifetime">Lifetime · ৳1200</option></select>
<button class="full" id="activateBtn" onclick="activate()">✓ ACTIVATE PRO</button><div id="activateMsg" class="message"></div>
<div class="foot">Activate করার আগে পেমেন্ট যাচাই করুন। একই App ID-তে নতুন প্ল্যান দিলে আগের রেকর্ড প্রতিস্থাপিত হবে।</div></div>
<div class="panel"><div class="toolbar"><div><h3>Members</h3><p class="sub">সকল সাবস্ক্রিপশন রেকর্ড</p></div><input id="search" placeholder="Search App ID..." oninput="renderRows()"></div>
<div class="tablewrap"><table><thead><tr><th>App ID</th><th>Plan</th><th>Status</th><th>Expires</th><th>Action</th></tr></thead><tbody id="rows"></tbody></table></div><div id="empty" class="empty hidden">কোনো সাবস্ক্রিপশন পাওয়া যায়নি।</div></div></section>
<div class="foot">OppsVlog Pro · Subscription data is stored in the configured JSON file.</div></div>
<script>
let adminKey='',allRows=[];
function message(id,text,ok){let e=document.getElementById(id);e.textContent=text;e.className='message '+(ok?'ok':'err')}
async function api(path,method='GET',body=null){let o={method,headers:{'X-Admin-Key':adminKey}};if(body!==null){o.headers['Content-Type']='application/json';o.body=JSON.stringify(body)}let r=await fetch(path,o),d={};try{d=await r.json()}catch(e){}if(!r.ok)throw new Error(d.error||('HTTP '+r.status));return d}
async function signIn(){adminKey=document.getElementById('loginKey').value.trim();if(!adminKey){message('loginMsg','Admin Key দিন।',false);return}try{await api('/api/admin/subscriptions');sessionStorage.setItem('ov_admin_key',adminKey);document.getElementById('login').classList.add('hidden');document.getElementById('app').classList.remove('hidden');await refreshAll()}catch(e){message('loginMsg',e.message,false);adminKey=''}}
async function refreshAll(){try{let d=await api('/api/admin/subscriptions');allRows=d.subscriptions||[];let a=allRows.filter(x=>x.is_pro);document.getElementById('total').textContent=allRows.length;document.getElementById('active').textContent=a.length;document.getElementById('off').textContent=allRows.length-a.length;document.getElementById('life').textContent=a.filter(x=>x.plan==='lifetime').length;renderRows()}catch(e){alert('ডেটা লোড করা যায়নি: '+e.message)}}
function dateText(ts){if(ts===null||ts===undefined)return 'Lifetime';if(!ts)return '—';return new Date(ts*1000).toLocaleDateString()}
function renderRows(){let q=document.getElementById('search').value.toLowerCase(),body=document.getElementById('rows');body.innerHTML='';let list=allRows.filter(x=>(x.app_id||'').toLowerCase().includes(q));document.getElementById('empty').classList.toggle('hidden',list.length!==0);list.forEach(x=>{let tr=document.createElement('tr'),cells=[];let a=document.createElement('td');a.className='id';a.textContent=x.app_id;let b=document.createElement('td');b.textContent=(x.plan||'—').toUpperCase();let c=document.createElement('td'),badge=document.createElement('span');badge.className='badge '+(x.is_pro?'active':(x.status==='expired'?'expired':'inactive'));badge.textContent=x.is_pro?'ACTIVE':(x.status||'OFF').toUpperCase();c.appendChild(badge);let d=document.createElement('td');d.textContent=dateText(x.expires_at);let e=document.createElement('td');if(x.is_pro){let btn=document.createElement('button');btn.className='danger';btn.textContent='Deactivate';btn.onclick=()=>deactivate(x.app_id);e.appendChild(btn)}tr.append(a,b,c,d,e);body.appendChild(tr)})}
async function activate(){let id=document.getElementById('appId').value.trim(),plan=document.getElementById('plan').value;if(!id){message('activateMsg','App ID প্রয়োজন।',false);return}let b=document.getElementById('activateBtn');b.disabled=true;try{let d=await api('/api/admin/activate','POST',{app_id:id,plan});message('activateMsg','Pro চালু হয়েছে: '+d.subscription.plan+' · '+id,true);document.getElementById('appId').value='';await refreshAll()}catch(e){message('activateMsg',e.message,false)}finally{b.disabled=false}}
async function deactivate(id){if(!confirm('এই App ID-এর Pro বন্ধ করবেন?'))return;try{await api('/api/admin/deactivate','POST',{app_id:id});await refreshAll()}catch(e){alert(e.message)}}
window.addEventListener('load',async()=>{let saved=sessionStorage.getItem('ov_admin_key');if(saved){adminKey=saved;try{await api('/api/admin/subscriptions');document.getElementById('login').classList.add('hidden');document.getElementById('app').classList.remove('hidden');await refreshAll()}catch(e){sessionStorage.removeItem('ov_admin_key')}}});
</script></body></html>'''
    return Response(html, mimetype="text/html")

@app.post("/api/admin/activate")
@admin_required
def activate():
    payload = request.get_json(silent=True) or {}
    app_id = str(payload.get("app_id", "")).strip()
    plan = str(payload.get("plan", "")).strip().lower()
    if not app_id or len(app_id) > 128:
        return jsonify(error="Valid app_id is required"), 400
    if plan not in PLANS:
        return jsonify(error="Plan must be monthly, yearly, or lifetime"), 400
    current = now_ts()
    days = PLANS[plan]["days"]
    record = {"app_id": app_id, "plan": plan, "price_bdt": PLANS[plan]["price_bdt"],
        "status": "active", "activated_at": current,
        "expires_at": None if days is None else current + days * 86400, "updated_at": current}
    with _lock:
        db = load_db()
        db["subscriptions"][app_id] = record
        save_db(db)
    return jsonify(ok=True, message="Pro activated", subscription=record)

@app.post("/api/admin/deactivate")
@admin_required
def deactivate():
    payload = request.get_json(silent=True) or {}
    app_id = str(payload.get("app_id", "")).strip()
    if not app_id:
        return jsonify(error="app_id is required"), 400
    with _lock:
        db = load_db()
        record = db["subscriptions"].get(app_id)
        if not record:
            return jsonify(error="Subscription not found"), 404
        record["status"] = "inactive"
        record["updated_at"] = now_ts()
        save_db(db)
    return jsonify(ok=True, app_id=app_id, status="inactive")

@app.get("/api/admin/subscriptions")
@admin_required
def list_subscriptions():
    db = load_db()
    rows = []
    for record in db["subscriptions"].values():
        item = dict(record)
        item["is_pro"] = is_active(record)
        rows.append(item)
    rows.sort(key=lambda x: x.get("updated_at", 0), reverse=True)
    return jsonify(count=len(rows), subscriptions=rows)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "10000")))
