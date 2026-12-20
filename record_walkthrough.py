"""Record the real loopback release lab in Chromium; no cloud or mock video metrics."""
import json
import pathlib
import subprocess
import tempfile
from playwright.sync_api import sync_playwright
from release_lab import LabService, serve, request_status, evaluate, REQUESTS

HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;background:#151615;color:#f2f2ec;font:26px/1.35 system-ui,sans-serif}
main{width:1660px;margin:68px auto;padding:0 10px}
header{display:flex;align-items:end;justify-content:space-between;border-bottom:1px solid #42453f;padding:0 0 25px}
h1{font-size:58px;letter-spacing:-2px;margin:0}header p{margin:8px 0 0;color:#c5c8c0;font-size:27px}
header .scope{color:#e9b75d;font:600 22px monospace;text-align:right}
#summary{display:flex;align-items:center;justify-content:space-between;background:#20231f;border:1px solid #464941;margin:27px 0;padding:25px 30px;border-radius:5px}
#phase{font-weight:750;font-size:35px}#decision{font-size:27px;color:#f0c06a;text-align:right}
.rows{display:grid;gap:15px}.phase{border:1px solid #474a43;background:#1c1e1b;padding:22px 25px;border-radius:5px}
.phase.active{border-color:#e9b75d}.rowhead{display:flex;align-items:center;gap:22px;justify-content:space-between}
.rowhead h2{font-size:30px;margin:0}.rowhead p{margin:0;font:600 23px monospace;color:#c3c6bf}
.track{display:grid;grid-template-columns:repeat(20,minmax(0,1fr));gap:8px;margin-top:15px}
.cell{height:45px;border:1px solid #444842;background:#262925;border-radius:3px;display:flex;align-items:center;justify-content:center;font:600 17px monospace;color:#adafa8}
.cell.ok{background:#1c523e;border-color:#5aa980;color:#d8fae9}.cell.bad{background:#6a302d;border-color:#e78276;color:#ffe1db}
.footer{display:flex;align-items:center;gap:28px;justify-content:space-between;border-top:1px solid #454941;margin-top:24px;padding-top:17px}
#event{color:#cdd0c9;font:22px/1.4 monospace} .legend{font:21px monospace;white-space:nowrap}.legend .good{color:#89dcb1}.legend .bad{color:#ffb19f}
small{font-size:20px;color:#aeb2a9}
</style></head><body><main>
<header><div><h1>Release gate & rollback</h1><p>Actual HTTP requests against a local Python service</p></div><div class="scope">INDEPENDENT ENGINEERING LAB<br><small>Synthetic faults · not production telemetry</small></div></header>
<div id="summary"><div id="phase">Confirm the stable baseline</div><div id="decision">95% success threshold · 20 requests per phase</div></div>
<div class="rows" id="rows"></div>
<div class="footer"><div id="event">Waiting for the first loopback request…</div><div class="legend"><span class="good">200 success</span> &nbsp; <span class="bad">503 injected failure</span></div></div>
<script>
const names=['Stable baseline','Candidate release','Stable recovery'];
for(let i=0;i<3;i++){const el=document.createElement('section');el.className='phase';el.id='row'+i;el.innerHTML='<div class="rowhead"><h2>'+names[i]+'</h2><p id="metric'+i+'">Awaiting measurement</p></div><div class="track" id="track'+i+'"></div>';document.getElementById('rows').append(el);for(let j=0;j<20;j++){const b=document.createElement('div');b.className='cell';b.textContent='–';document.getElementById('track'+i).append(b);}}
function begin(i,ready,msg){document.querySelectorAll('.phase').forEach((e,j)=>e.classList.toggle('active',i===j));document.getElementById('phase').textContent=msg;document.getElementById('decision').textContent='Readiness: HTTP '+ready+' · measure actual requests';document.getElementById('event').textContent='GET /ready → '+ready;}
function record(i,j,status,success){const cell=document.getElementById('track'+i).children[j];cell.textContent=status||'ERR';cell.classList.add(status>=200&&status<300?'ok':'bad');document.getElementById('metric'+i).textContent=success+' / '+(j+1)+' successful';document.getElementById('event').textContent='GET /work · request '+(j+1)+' / 20 → HTTP '+status;}
function finish(i,result,message){document.getElementById('metric'+i).textContent=(result.requests-result.failed)+' / '+result.requests+' · '+result.success_pct+'% · '+(result.pass?'PASS':'FAIL');document.getElementById('decision').textContent=message;document.getElementById('event').textContent='Decision gate: '+result.failed+' failures; at most '+result.allowed_failures+' allowed.';}
</script></main></body></html>"""

def main():
    out=pathlib.Path("walkthrough-output")
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser=pw.chromium.launch()
        ctx=browser.new_context(viewport={"width":1920,"height":1080}, record_video_dir=tmp,record_video_size={"width":1920,"height":1080})
        page=ctx.new_page()
        page.set_content(HTML)
        page.wait_for_timeout(2000)
        service=LabService()
        results={}
        with serve(service) as base:
            for i,(release,title,decision) in enumerate([
                ("stable","1 · Establish a healthy baseline","PASS · baseline permits evaluation"),
                ("regression","2 · Candidate is ready; test workload","REJECT · rollback to stable"),
                ("stable","3 · Verify recovery independently","PASS · recovery verified")
            ]):
                service.activate(release)
                ready=request_status(base,"/ready")
                page.evaluate("args => begin(...args)", [i,ready,title])
                page.wait_for_timeout(800)
                statuses=[]
                for j in range(REQUESTS):
                    status=request_status(base,"/work")
                    statuses.append(status)
                    page.evaluate("args => record(...args)", [i,j,status,sum(200<=s<300 for s in statuses)])
                    page.wait_for_timeout(350)
                result=evaluate(statuses,ready)
                results[["baseline","candidate","recovery"][i]]=result
                assert result["pass"] == (i!=1), result
                page.evaluate("args => finish(...args)", [i,result,decision])
                page.wait_for_timeout(2300)
        page.evaluate("() => {document.getElementById('phase').textContent='Rollback recovered the stable release';document.getElementById('decision').textContent='VERIFIED · 20 / 20 recovery requests succeeded';document.getElementById('event').textContent='Result: reject the candidate and verify recovery before promotion.'}")
        page.wait_for_timeout(4500)
        page.screenshot(path=out/"release-gate-preview.png")
        vid=page.video
        ctx.close()
        raw=vid.path()
        subprocess.run(["ffmpeg","-y","-loglevel","error","-i",raw,"-vf","fps=30","-c:v","libx264","-crf","22","-preset","medium","-pix_fmt","yuv420p","-movflags","+faststart",str(out/"release-gate-walkthrough.mp4")],check=True)
        browser.close()
    (out/"result.json").write_text(json.dumps(results,indent=2)+"\n")
    print(json.dumps(results))

if __name__=="__main__":
    main()

