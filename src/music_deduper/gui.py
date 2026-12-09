"""Loopback-only browser UI. Runs the existing CLI without a shell."""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import webbrowser
from uuid import uuid4


def cache_paths(root):
    return sorted({p.resolve() for folder in (root / "cache", root / "reports")
                   for p in folder.rglob("music_scan_*.json") if p.is_file()}, key=lambda p: p.stat().st_mtime, reverse=True)


def cache_name(path, root):
    name = str(path.relative_to(root))
    summary = path.with_name(path.stem + "_summary.txt")
    try:
        fields = dict(line.split(": ", 1) for line in summary.read_text().splitlines() if ": " in line)
    except OSError:
        return name
    for field in ("Artist filter", "Playlist filter"):
        if fields.get(field) not in (None, "none"):
            return f"{name} ({field}: {fields[field]}; scoped scan)"
    return name


def build_command(data, root, output):
    if not isinstance(data, dict):
        raise ValueError("Expected run options.")
    # Match the installed console entry point. Module execution additionally
    # reads __main__.py, which may be unavailable in a cloud-synced checkout.
    command = [sys.executable, "-c", "from music_deduper.cli import main; raise SystemExit(main())",
               "hunt", "--accept-all", "--non-interactive",
               "--output-dir", str(output), "--state-file", str(root / "reports/dupe_hunt_state.json")]
    scope = data.get("scope", "artist")
    if scope not in {"artist", "playlist", "library"}:
        raise ValueError("Unknown scope.")
    if scope != "library":
        name = str(data.get("name", "")).strip()
        if not name:
            raise ValueError("Enter the exact artist or playlist name.")
        command.append(f"--{scope}={name}")
    allowed = {str(p) for p in cache_paths(root)}
    for field, flag in (("library_cache", "--library-cache"), ("playlist_cache", "--playlist-cache")):
        value = data.get(field)
        if value:
            if value not in allowed:
                raise ValueError("Select an available scan cache.")
            command.extend([flag, value])
    if not data.get("playlist_cache"):
        command.append("--no-auto-playlist-cache")
    for field, flag in {
        "cloud": "--include-cloud", "prefer_cloud": "--prefer-cloud",
        "no_verify": "--no-verify-master-files", "cross_album": "--allow-different-albums",
        "loose": "--loose-title-matching", "numbers": "--allow-trailing-number-duplicates",
        "exclude_staged": "--exclude-staged", "playlists": "--apply-playlists",
        "stage": "--stage-review", "apply": "--apply",
    }.items():
        if data.get(field) is True:
            command.append(flag)
    tolerance = int(data.get("tolerance", 3))
    limit = int(data.get("limit", 20))
    if tolerance < 0 or limit < 0:
        raise ValueError("Duration tolerance and review limit must be nonnegative.")
    command.extend(["--duration-tolerance", str(tolerance)])
    if limit:
        command.extend(["--review-limit", str(limit)])
    playlist = str(data.get("review_name", "DupeHunt Review")).strip()
    if not playlist:
        raise ValueError("Enter a review playlist name.")
    command.append("--playlist-name=" + playlist)
    if data.get("apply") and data.get("confirm") is not True:
        raise ValueError("Confirm automatic acceptance and playlist writes.")
    return command


class App:
    def __init__(self, root):
        self.root = root.resolve()
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.Lock()
        self.job = {"running": False, "log": "", "exit_code": None}

    def plans(self):
        return sorted((self.root / "reports").rglob("cleanup_plan_*.json"),
                      key=lambda p: p.stat().st_mtime, reverse=True)

    def catalog(self):
        return {"caches": [{"path": str(p), "name": cache_name(p, self.root)} for p in cache_paths(self.root)],
                "runs": [{"path": str(p.relative_to(self.root)), "name": str(p.relative_to(self.root))} for p in self.plans()],
                "job": dict(self.job)}

    def result(self, name):
        available = {str(p.relative_to(self.root)): p for p in self.plans()}
        if name not in available:
            raise ValueError("Run not found.")
        path = available[name]
        result = {"plan": json.loads(path.read_text()), "actions": [], "warnings": []}
        for prefix in ("playlist_apply", "review_stage"):
            for report in sorted(path.parent.glob(prefix + "_*.json")):
                data = json.loads(report.read_text())
                source = Path(data.get("source_cleanup_plan") or "")
                if not source.is_absolute():
                    source = self.root / source
                if source.resolve() == path.resolve():
                    result["actions"].extend(dict(action, operation=prefix, dry_run=data.get("dry_run")) for action in data.get("actions", []))
                    result["warnings"].extend(data.get("warnings", []))
        return result

    def start(self, data):
        with self.lock:
            if self.job["running"]:
                raise ValueError("A hunt is already running. Wait for it to finish.")
            output = self.root / "reports/gui" / uuid4().hex
            command = build_command(data, self.root, output)
            self.job = {"running": True, "log": "Starting hunt…\n", "exit_code": None}
            threading.Thread(target=self.run, args=(command,), daemon=True).start()

    def run(self, command):
        try:
            env = dict(os.environ)
            env["PYTHONUNBUFFERED"] = "1"
            env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent) + os.pathsep + env.get("PYTHONPATH", "")
            with subprocess.Popen(command, cwd=self.root, env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as process:
                for line in process.stdout:
                    with self.lock:
                        self.job["log"] = (self.job["log"] + line)[-60000:]
                code = process.wait()
            with self.lock:
                self.job.update(running=False, exit_code=code)
        except Exception as exc:
            with self.lock:
                self.job.update(running=False, exit_code=1, log=self.job["log"] + str(exc))


def serve(port=8765, *, open_browser=True):
    app = App(Path.cwd())

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, body, kind="application/json"):
            encoded = body.encode() if isinstance(body, str) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(encoded)

        def authorized(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.authorized():
                return self.send(403, {"error": "Use the displayed loopback URL."})
            url = urlparse(self.path)
            if url.path == "/":
                return self.send(200, HTML.replace("__TOKEN__", app.token), "text/html")
            if self.headers.get("X-DupeHunt-Token") != app.token:
                return self.send(403, {"error": "Invalid browser token."})
            try:
                if url.path == "/api/catalog":
                    with app.lock:
                        return self.send(200, app.catalog())
                if url.path == "/api/result":
                    return self.send(200, app.result(parse_qs(url.query).get("path", [""])[0]))
                self.send(404, {"error": "Not found"})
            except (ValueError, OSError) as exc:
                self.send(400, {"error": str(exc)})

        def do_POST(self):
            origin = self.headers.get("Origin")
            if (not self.authorized() or self.headers.get("X-DupeHunt-Token") != app.token
                    or origin not in (None, f"http://127.0.0.1:{self.server.server_port}")):
                return self.send(403, {"error": "Invalid local request."})
            try:
                if self.path != "/api/run":
                    return self.send(404, {"error": "Not found"})
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 20000:
                    raise ValueError("Invalid request size.")
                app.start(json.loads(self.rfile.read(size)))
                self.send(202, {"ok": True})
            except (ValueError, OSError, TypeError) as exc:
                self.send(400, {"error": str(exc)})

    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError as exc:
        print(f"Cannot start GUI: {exc}", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"Dupe Hunt: {url}\nKeep this terminal open. Finish active hunts before stopping with Ctrl+C.", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


HTML = r'''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dupe Hunt · Library review</title>
<style>
:root{font-family:system-ui,-apple-system,sans-serif;color:#172b31;background:#f3f5f2;line-height:1.5}*{box-sizing:border-box}body{margin:0}header{background:#143a3b;color:white;padding:24px 4%;display:flex;justify-content:space-between;align-items:center}h1{margin:0;font-size:27px;letter-spacing:-1px}header small{color:#b6d7cb}.layout{display:grid;grid-template-columns:340px minmax(0,1fr);gap:28px;padding:28px 4%;max-width:1700px;margin:auto}aside,.panel{background:white;border:1px solid #dce3dd;border-radius:14px;padding:22px}aside{align-self:start}h2{font-size:19px;margin:0 0 16px}h3{margin:0 0 10px;font-size:17px}label{display:block;margin:13px 0;font-size:13px;font-weight:600}input:not([type=checkbox]),select{display:block;width:100%;padding:10px;border:1px solid #bccbc4;border-radius:7px;background:white;color:inherit;margin-top:5px}input[type=checkbox]{accent-color:#176558;margin-right:7px}button{border:0;border-radius:8px;background:#176558;color:white;padding:12px 18px;font-weight:650;cursor:pointer}button:disabled{opacity:.5;cursor:wait}small,.muted{color:#5c706d;font-size:12px}.note{background:#fff6dd;padding:12px;border-radius:8px;font-size:12px}.bar{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:18px}.bar select{flex:1;min-width:180px}.metrics{display:flex;gap:14px;margin:20px 0}.metric{flex:1;background:#e4eee8;border-radius:10px;padding:16px}.metric b{font-size:27px;display:block}.group{margin:20px 0;border:1px solid #d4ded7;border-radius:12px;overflow:hidden;background:white}.group>h3{padding:15px 20px;background:#ecf1ed;margin:0}.pair{display:grid;grid-template-columns:1fr 1fr;gap:20px;padding:20px}.track{padding:15px;border-radius:8px;background:#f6f7f5;overflow-wrap:anywhere}.master{background:#e4f2eb;border-left:4px solid #277653}.tag{font-size:11px;font-weight:750;text-transform:uppercase;letter-spacing:1px;color:#176558}.copy{margin-bottom:10px}.details{padding:0 20px 20px;overflow-wrap:anywhere}summary{cursor:pointer;font-size:13px;font-weight:650}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#102b30;color:#d4ede2;padding:16px;border-radius:8px;max-height:320px;overflow:auto;font-size:12px}.error{color:#a53122}.action{padding:8px 0;border-bottom:1px solid #e7ece8;font-size:13px}.empty{padding:55px 25px;text-align:center;color:#637770}#search{margin:12px 0}details{margin:12px 0}@media(max-width:900px){.layout{grid-template-columns:1fr}.pair{grid-template-columns:1fr}header{gap:20px}}
</style>
<header><div><h1>Dupe Hunt</h1><small>Make room. Keep the right recording.</small></div><span>Local library workspace</span></header>
<div class="layout"><aside><h2>New hunt</h2><form id="form">
<label>Search scope<select name="scope"><option value="artist">Artist</option><option value="playlist">Playlist seeds</option><option value="library">Whole library</option></select></label>
<label>Exact artist / playlist name<input name="name" placeholder="Ana Torroja"></label>
<label>Library cache<select name="library_cache" id="libraryCache"><option value="">Scan tracks live</option></select></label>
<label>Playlist cache<select name="playlist_cache" id="playlistCache"><option value="">Use live scan / library snapshot</option></select></label>
<small>Explicit caches reuse their captured memberships, including incomplete data. A library cache must be complete. Refresh after manual playlist changes.</small>
<label><input type="checkbox" name="cloud">Include cloud tracks</label>
<label><input type="checkbox" name="prefer_cloud">Prefer cloud masters (default: local)</label>
<label><input type="checkbox" name="no_verify">Allow masters without verified local files</label>
<label><input type="checkbox" name="exclude_staged" checked>Exclude already staged copies</label>
<details><summary>Matching options</summary>
<label><input type="checkbox" name="cross_album">Allow different albums</label>
<label><input type="checkbox" name="loose">Loose title matching</label>
<label><input type="checkbox" name="numbers">Match trailing copy numbers</label>
<label>Duration tolerance (seconds)<input type="number" name="tolerance" value="3" min="0"></label></details>
<label>Maximum groups (0 = all)<input type="number" name="limit" value="20" min="0"></label>
<label><input type="checkbox" name="playlists" checked>Add masters to missing playlists</label>
<label><input type="checkbox" name="stage" checked>Stage copies for review</label>
<label>Review playlist name<input name="review_name" value="DupeHunt Review"></label>
<label><input type="checkbox" name="apply" id="apply">Apply playlist changes</label>
<p class="note">All selected groups are accepted automatically. Default: dry-run. Applying adds playlist memberships and stages copies; it never deletes songs. Inspect results before manual deletion.</p>
<label id="confirmation" hidden><input type="checkbox" name="confirm">I approve automatic acceptance and the selected playlist writes.</label>
<button id="runButton" type="submit">Preview hunt</button><p id="error" class="error" role="alert"></p></form></aside>
<main><section class="panel"><div class="bar"><h2 style="margin:0">Run results</h2><select id="runs" aria-label="Choose a run"><option value="">Select a previous run</option></select><button id="refresh">Refresh</button></div>
<div id="jobStatus" role="status">Ready to preview a hunt.</div><details><summary>Run progress &amp; errors</summary><pre id="log">No hunt launched in this browser server.</pre></details>
<input id="search" placeholder="Filter results by title, artist, album or ID" aria-label="Filter results">
<div id="results"><div class="empty"><h2>Your library, copy by copy.</h2>Select an existing run or preview a new hunt.<br>See exactly which master is kept and which copies are staged.</div></div></section></main></div>
<script>
const token='__TOKEN__', $=id=>document.getElementById(id);let current=null,lastRunning=false;
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(path,body){const r=await fetch(path,{method:body?'POST':'GET',headers:{'X-DupeHunt-Token':token,'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});const data=await r.json();if(!r.ok)throw Error(data.error||'Request failed');return data}
function options(id,items){const select=$(id),old=select.value,first=select.options[0].outerHTML;select.innerHTML=first+items.map(x=>`<option value="${esc(x.path)}">${esc(x.name)}</option>`).join('');select.value=old}
async function refresh(){try{const c=await api('/api/catalog');options('libraryCache',c.caches);options('playlistCache',c.caches);options('runs',c.runs);$('runButton').disabled=c.job.running;$('log').textContent=c.job.log||'No hunt launched in this browser server.';$('jobStatus').textContent=c.job.running?'Hunt running — results will appear when ready.':c.job.exit_code===null?'Ready.':c.job.exit_code===0?'Run finished. Inspect action statuses and warnings below.':'Run failed. Open progress & errors for details.';if(lastRunning&&!c.job.running&&c.runs.length){$('runs').value=c.runs[0].path;await load()}lastRunning=c.job.running}catch(e){$('error').textContent=e.message}}
function track(t,role){if(!t)return '<div class="track error">No verified master selected</div>';return `<div class="track ${role==='Keep'?'master':'copy'}"><span class="tag">${role}</span><h3>${esc(t.name)}</h3><div>${esc(t.artist||t.album_artist)} · ${esc(t.album)}</div><p class="muted">${esc(t.kind||t.track_class)} · ${esc(t.bit_rate||'?')} kbps · ${esc(t.duration)} sec<br>Cloud: ${esc(t.cloud_status||'unknown')} · Rating: ${esc(t.rating||0)} · Plays: ${esc(t.played_count||0)}</p><small>ID: ${esc(t.persistent_id)}<br>${esc(t.location||'No local file path')}</small></div>`}
function render(){if(!current)return;const p=current.plan,q=$('search').value.toLowerCase(),all=p.groups||[],groups=all.filter(g=>JSON.stringify(g).toLowerCase().includes(q));let copies=all.reduce((n,g)=>n+(g.copies||[]).length,0);$('results').innerHTML=`<div class="metrics"><div class="metric"><b>${all.length}</b>Accepted groups</div><div class="metric"><b>${copies}</b>Candidate copies</div><div class="metric"><b>${current.actions.filter(a=>a.status==='failed').length}</b>Failed actions</div></div><p class="muted">${esc(p.generated_at)} · Showing ${groups.length} groups. “Keep” is a recommendation; action statuses below show what actually happened.</p><details><summary>Run warnings and plan blockers</summary><p>${[...(p.global_blockers||[]),...(p.warnings||[]),...current.warnings].map(esc).join('<br>')||'None recorded'}</p></details>`+groups.map(g=>{const acts=current.actions.filter(a=>a.group_id===g.group_id);return `<article class="group"><h3>${esc(g.master?.name||g.group_id)} <small> / ${esc(g.group_id)} · ${esc(g.duplicate_confidence)}</small></h3><div class="pair"><div>${track(g.master,'Keep')}</div><div>${(g.copies||[]).map(c=>track(c.track,'Duplicate copy')).join('')}</div></div><div class="details"><h3>Playlist changes &amp; review staging</h3>${acts.length?acts.map(a=>`<div class="action"><b>${esc(a.status)}</b> · ${esc(a.operation==='playlist_apply'?'Add master':'Stage copy')} → ${esc(a.playlist_name)}<br><small>${esc(a.copy_track_persistent_id||a.master_track_persistent_id)} · ${esc(a.message)}${a.shared_file?' · KEEP THE PHYSICAL FILE':''}</small></div>`).join(''):'No apply/staging actions recorded.'}<details><summary>Planned memberships, metadata &amp; blockers</summary><pre>${esc(JSON.stringify({playlist_migrations:g.playlist_migrations,metadata_preservation:g.metadata_preservation,blockers:g.blockers,warnings:g.warnings},null,2))}</pre></details></div></article>`}).join('')+(groups.length?'':'<div class="empty">No accepted groups match this view. Check run logs if you expected results.</div>')}
async function load(){if(!$('runs').value)return;try{current=await api('/api/result?path='+encodeURIComponent($('runs').value));render()}catch(e){$('error').textContent=e.message}}
$('apply').onchange=()=>{$('confirmation').hidden=!$('apply').checked;$('runButton').textContent=$('apply').checked?'Run & apply playlists':'Preview hunt'};
$('form').onsubmit=async e=>{e.preventDefault();$('error').textContent='';const data=Object.fromEntries(new FormData(e.target));e.target.querySelectorAll('input[type=checkbox]').forEach(x=>data[x.name]=x.checked);try{await api('/api/run',data);lastRunning=true;await refresh()}catch(e){$('error').textContent=e.message}};
$('runs').onchange=load;$('search').oninput=render;$('refresh').onclick=refresh;refresh();setInterval(refresh,2500);
</script></html>'''
