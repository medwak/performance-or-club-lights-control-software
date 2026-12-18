"""Tiny web control surface (stdlib only). Open http://<host>:8080 on a phone/tablet."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = """<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<title>lightctl</title><style>
body{font:16px system-ui;background:#111;color:#eee;margin:0;padding:12px}
button{background:#2a2a35;color:#eee;border:1px solid #444;border-radius:8px;padding:12px 14px;margin:3px;font-size:15px}
button.on{background:#6d28d9;border-color:#a78bfa}button.bo{background:#7f1d1d}
h3{margin:14px 0 4px;color:#a78bfa}input[type=range]{width:100%}select,input[type=color]{font-size:16px;margin:3px}
</style>
<h3>Cues</h3><div id=cues></div>
<div><button onclick="c('back')">&laquo; Back</button><button onclick="c('go')">GO &raquo;</button>
<button id=bo class=bo onclick="c('blackout')">BLACKOUT</button></div>
<h3>Master <span id=mv></span></h3><input id=master type=range min=0 max=1 step=.01 oninput="c('master',{value:+this.value})">
<h3>Tempo <span id=bpm></span> BPM</h3><input id=bs type=range min=60 max=200 step=1 oninput="c('bpm',{value:+this.value})">
<button onclick="c('tap')">TAP</button><button onclick="c('sync')">Sync beat</button>
<h3>Effects</h3><select id=fxn></select><select id=fxg></select>
<button onclick="c('fx',{name:fxn.value,group:fxg.value})">Add</button><button onclick="c('fxstop')">Stop all</button><div id=fx></div>
<h3>Colour</h3><select id=cg></select><input type=color id=col value="#ff0000">
<button onclick="c('color',{group:cg.value,color:col.value})">Apply</button><button onclick="c('release')">Release</button>
<script>
async function c(cmd,a={}){await fetch('/api',{method:'POST',body:JSON.stringify({cmd,...a})});load()}
async function load(){const s=await (await fetch('/api')).json();
cues.innerHTML=s.cues.map((n,i)=>`<button class="${i==s.cue?'on':''}" onclick="c('cue',{index:${i}})">${n}</button>`).join('');
mv.textContent=Math.round(s.master*100)+'%';bpm.textContent=s.bpm;
if(document.activeElement!=master)master.value=s.master;if(document.activeElement!=bs)bs.value=s.bpm;
bo.textContent=s.blackout?'BLACKOUT ON':'BLACKOUT';
if(!fxn.options.length){fxn.innerHTML=s.effect_names.map(n=>`<option>${n}</option>`).join('');
fxg.innerHTML=cg.innerHTML=s.groups.map(n=>`<option>${n}</option>`).join('')}
fx.innerHTML=Object.entries(s.effects).map(([k,v])=>`<button onclick="c('fxstop',{id:${k}})">&times; ${v.name} (${v.group})</button>`).join('')}
load();setInterval(load,1500)</script>"""


def make_handler(engine):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def _send(self, body, ctype="application/json", code=200):
            b = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if self.path.startswith("/api"):
                self._send(json.dumps(engine.status()))
            else:
                self._send(PAGE, "text/html; charset=utf-8")

        def do_POST(self):
            try:
                req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                self._send(json.dumps({"ok": True, "result": dispatch(engine, req)}))
            except Exception as e:
                self._send(json.dumps({"ok": False, "error": str(e)}), code=400)
    return H


def dispatch(e, r):
    c = r["cmd"]
    if c == "go": return e.go()
    if c == "back": return e.back()
    if c == "cue": return e.go(int(r["index"]))
    if c == "blackout": e.blackout = not e.blackout; return e.blackout
    if c == "master": e.master = min(1.0, max(0.0, float(r["value"])))
    elif c == "bpm": e.clock.set_bpm(r["value"])
    elif c == "tap": return e.clock.tap()
    elif c == "sync": e.clock.sync()
    elif c == "fx": return e.add_effect(r["name"], r.get("group", "all"), r.get("rate"), r.get("depth", 1.0))
    elif c == "fxstop": e.stop_effect(r.get("id"))
    elif c == "color": e.set(r.get("group", "all"), color=r["color"], dimmer=1.0)
    elif c == "release": e.release(r.get("group"))
    else: raise ValueError(f"unknown command {c}")


def serve(engine, port=8080):
    srv = ThreadingHTTPServer(("0.0.0.0", port), make_handler(engine))
    import threading
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
