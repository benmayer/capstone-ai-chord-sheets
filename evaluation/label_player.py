"""Local player for the labelling sheets: plays the song, highlights the current bar and beat, click a bar
to jump there, type the section name in place. Labels are saved straight into the Markdown sheets, so
the sheets stay the one source of truth.

    .venv/bin/python evaluation/label_player.py        # then open http://127.0.0.1:8765

Runs on your machine only (127.0.0.1). Needs the sheets and their .cache from make_label_sheets.py.
"""

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
SHEETS = ROOT / "evaluation/labels/sheets"
AUDIO = ROOT / "data/raw/jamendolyrics/repo/mp3"
PORT = 8765
ROW = re.compile(r"^\|\s*(\d+)\s*\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|\s*$")
NOTES = re.compile(r"^(Notes \(optional[^)]*\):)(.*)$")


def sheets():
    return sorted(p for p in SHEETS.glob("[0-9][0-9]_*.md"))


def stem(path):
    return path.stem[3:]


def bars_from_cache(s):
    c = json.loads((SHEETS / ".cache" / f"{s}.json").read_text())
    bars, cur = [], []
    for t, pos in c["beats"]:
        if pos == 1 and cur:
            bars.append(cur)
            cur = []
        cur.append(t)
    if cur:
        bars.append(cur)
    return bars, c["duration"]


def song(n):
    path = sheets()[n - 1]
    lines = path.read_text(encoding="utf-8").splitlines()
    beats, duration = bars_from_cache(stem(path))
    rows, notes = [], ""
    for line in lines:
        if m := ROW.match(line):
            b = int(m.group(1))
            rows.append({"bar": b, "chords": m.group(3).strip(), "lyrics": m.group(4).strip(),
                         "section": m.group(5).strip(), "beats": beats[b - 1] if b <= len(beats) else []})
        elif m := NOTES.match(line):
            notes = m.group(2).strip()
    return {"n": n, "title": lines[0].lstrip("# "), "info": lines[2], "stem": stem(path),
            "duration": duration, "notes": notes, "rows": rows}


def save(n, labels, notes):
    path = sheets()[n - 1]
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if m := ROW.match(line):
            label = labels.get(m.group(1), "").replace("|", "/").strip()
            line = f"| {m.group(1)} |{m.group(2)}|{m.group(3)}|{m.group(4)}| {label} |"
        elif m := NOTES.match(line):
            line = f"{m.group(1)} {notes.strip()}".rstrip()
        out.append(line)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, ctype="application/json", code=200):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        p = unquote(self.path.split("?")[0])
        if p == "/":
            return self.send(PAGE, "text/html; charset=utf-8")
        if p == "/api/songs":
            return self.send(json.dumps([{"n": i, "name": s.stem} for i, s in enumerate(sheets(), 1)]))
        if m := re.fullmatch(r"/api/song/(\d+)", p):
            return self.send(json.dumps(song(int(m.group(1)))))
        if m := re.fullmatch(r"/audio/([^/]+\.mp3)", p):
            f = AUDIO / m.group(1)
            if f.parent == AUDIO and f.exists():
                return self.audio(f)
        self.send("not found", "text/plain", 404)

    def audio(self, f):
        """Serve with Range support, so the browser can seek."""
        size = f.stat().st_size
        rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        start, end = 0, size - 1
        if rng:
            start = int(rng.group(1) or 0)
            end = int(rng.group(2)) if rng.group(2) else size - 1
        with open(f, "rb") as fh:
            fh.seek(start)
            data = fh.read(end - start + 1)
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(data)))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if m := re.fullmatch(r"/api/song/(\d+)", self.path):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            save(int(m.group(1)), body["labels"], body.get("notes", ""))
            return self.send('{"ok":true}')
        self.send("not found", "text/plain", 404)


PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Section labelling</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#111316;--panel:#1b1e23;--cell:#2a2e35;--text:#e8eaee;--dim:#8a909a;--accent:#e9edf5;--now:#3b6fd8;--sec:#d9a441}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.4 -apple-system,system-ui,sans-serif}
header{position:sticky;top:0;background:var(--panel);padding:10px 16px;z-index:2;border-bottom:1px solid #000}
header .top{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
select,input,button{background:var(--cell);color:var(--text);border:1px solid #3a3f47;border-radius:6px;padding:5px 8px;font:inherit}
audio{width:100%;margin-top:8px}
.info{color:var(--dim);font-size:13px;margin-top:4px}
#notes{width:100%;box-sizing:border-box;margin-top:6px}
main{padding:8px 16px 60vh}
.row{display:grid;grid-template-columns:42px 260px 1fr 150px;gap:10px;align-items:center;padding:3px 6px;border-radius:6px;cursor:pointer}
.row:hover{background:#181b20}
.row.now{background:#1e2a44}
.row.start{border-top:2px solid var(--sec);margin-top:10px}
.num{color:var(--dim);text-align:right;font-variant-numeric:tabular-nums}
.beats{display:grid;gap:3px}
.beat{background:var(--cell);border-radius:4px;padding:4px 6px;min-height:20px;font-size:13px;white-space:nowrap;overflow:hidden}
.beat.unsure{color:var(--dim);font-style:italic}
.beat.on{background:var(--accent);color:#111}
.lyr{color:#c9ccd2}
.lyr b{color:#fff}
.row input{width:100%;box-sizing:border-box}
.row input:not(:placeholder-shown){border-color:var(--sec);color:var(--sec);font-weight:600}
.status{color:var(--dim);font-size:13px}
kbd{background:var(--cell);border-radius:3px;padding:0 4px;font-size:12px}
@media(max-width:700px){.row{grid-template-columns:32px 1fr;}.lyr,.row input{grid-column:2}}
</style></head><body>
<header>
 <div class="top">
  <select id="pick"></select>
  <label>Speed <select id="rate"><option>1</option><option>0.9</option><option>0.75</option></select></label>
  <label><input type="checkbox" id="follow" checked> follow</label>
  <span class="status" id="status"></span>
 </div>
 <div class="info" id="info"></div>
 <audio id="audio" controls preload="auto"></audio>
 <input id="notes" placeholder="Notes for this song (grid off, unclear part, minutes it took)">
 <div class="info"><kbd>Space</kbd> play/pause · click a bar to jump there (starts half a bar early) · type the section on the bar with the <b>bold</b> beat-1 word · <kbd>L</kbd> label the current bar · saves automatically</div>
</header>
<main id="rows"></main>
<script>
const $=s=>document.querySelector(s), audio=$('#audio');
let song=null, rowEls=[], cur=-1, saveTimer=null;
const esc=s=>s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'})[c]);
async function init(){
  const songs=await (await fetch('/api/songs')).json();
  $('#pick').innerHTML=songs.map(s=>`<option value="${s.n}">${esc(s.name.replace(/_/g,' '))}</option>`).join('');
  let n=1; try{n=+localStorage.getItem('song')||1}catch(e){}
  $('#pick').value=n; load(n);
}
async function load(n){
  try{localStorage.setItem('song',n)}catch(e){}
  song=await (await fetch('/api/song/'+n)).json();
  $('#info').textContent=song.title+' · '+song.info;
  $('#notes').value=song.notes; audio.src='/audio/'+encodeURIComponent(song.stem)+'.mp3';
  audio.playbackRate=+$('#rate').value; cur=-1;
  $('#rows').innerHTML=song.rows.map((r,i)=>{
    const toks=r.chords.split(/\\s+/).filter(Boolean), nb=Math.max(r.beats.length,1);
    let cells=[]; if(toks.length===1){for(let k=0;k<nb;k++)cells.push(k?'':toks[0])} else cells=toks.map(t=>t==='.'?'':t);
    while(cells.length<nb)cells.push('');
    const beats=cells.slice(0,nb).map(c=>`<div class="beat${c.endsWith('*')?' unsure':''}">${esc(c.replace('*',''))}</div>`).join('');
    const lyr=esc(r.lyrics).replace(/\\*\\*(.+?)\\*\\*/g,'<b>$1</b>');
    return `<div class="row${r.section?' start':''}" data-i="${i}"><div class="num">${r.bar}</div>
      <div class="beats" style="grid-template-columns:repeat(${nb},1fr)">${beats}</div>
      <div class="lyr">${lyr}</div><input value="${esc(r.section)}" placeholder=" "></div>`}).join('');
  rowEls=[...document.querySelectorAll('.row')];
  rowEls.forEach((el,i)=>{
    el.addEventListener('click',e=>{if(e.target.tagName==='INPUT')return; seekBar(i)});
    el.querySelector('input').addEventListener('input',e=>{el.classList.toggle('start',!!e.target.value.trim()); queueSave()});
  });
  status('loaded');
}
function seekBar(i){const b=song.rows[i].beats; if(!b.length)return;
  const half=b.length>1?(b[b.length-1]-b[0])*b.length/(b.length-1)/2:1;
  audio.currentTime=Math.max(0,b[0]-half); audio.play()}
function status(t){$('#status').textContent=t}
function queueSave(){status('unsaved…'); clearTimeout(saveTimer); saveTimer=setTimeout(save,600)}
async function save(){
  const labels={}; song.rows.forEach((r,i)=>{const v=rowEls[i].querySelector('input').value.trim(); if(v)labels[r.bar]=v});
  const res=await fetch('/api/song/'+song.n,{method:'POST',body:JSON.stringify({labels,notes:$('#notes').value})});
  status(res.ok?'saved to sheet '+new Date().toLocaleTimeString():'SAVE FAILED');
}
function tick(){
  if(song){const t=audio.currentTime; let i=-1;
    for(let k=0;k<song.rows.length;k++){const b=song.rows[k].beats; if(b.length&&b[0]<=t+0.02)i=k; else if(b.length)break}
    if(i!==cur){if(cur>=0)rowEls[cur].classList.remove('now'); cur=i;
      if(i>=0){rowEls[i].classList.add('now'); if($('#follow').checked&&!audio.paused)rowEls[i].scrollIntoView({block:'center',behavior:'smooth'})}}
    rowEls.forEach(el=>el.querySelectorAll('.beat.on').forEach(c=>c.classList.remove('on')));
    if(i>=0){const b=song.rows[i].beats; let j=0; b.forEach((bt,k)=>{if(bt<=t+0.02)j=k});
      const c=rowEls[i].querySelectorAll('.beat')[j]; if(c)c.classList.add('on')}}
  requestAnimationFrame(tick)}
$('#pick').onchange=e=>load(+e.target.value);
$('#rate').onchange=e=>audio.playbackRate=+e.target.value;
$('#notes').addEventListener('input',queueSave);
document.addEventListener('keydown',e=>{if(e.target.tagName==='INPUT')return;
  if(e.code==='Space'){e.preventDefault(); audio.paused?audio.play():audio.pause()}
  if(e.key==='l'&&cur>=0){e.preventDefault(); audio.pause(); rowEls[cur].querySelector('input').focus()}});
init(); tick();
</script></body></html>"""


if __name__ == "__main__":
    print(f"Label player on http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
