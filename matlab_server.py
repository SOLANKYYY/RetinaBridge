"""Loopback-only MATLAB screening bridge. No external AI service."""
import base64, json, os, shutil, subprocess, tempfile, threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from PIL import Image
from fundus import decode, inspect_fundus, rejection, GATE_VERSION, MAX_BYTES, UploadError
ROOT=Path(__file__).resolve().parent
LOCK=threading.Lock()

def matlab_exe():
    value=os.environ.get('MATLAB_EXE','matlab')
    return shutil.which(value) or (value if Path(value).is_file() else None)

def analyze(raw):
    pixels = decode(raw)
    quality = inspect_fundus(pixels)
    if not quality['accepted']:
        return rejection(quality)
    rgb = Image.fromarray(pixels)
    if not matlab_exe(): raise RuntimeError('MATLAB was not found. Set MATLAB_EXE as explained in START_HERE.md.')
    if not LOCK.acquire(blocking=False): raise RuntimeError('Another image is being processed. Please wait.')
    try:
        with tempfile.TemporaryDirectory(prefix='retina_') as d:
            d=Path(d); rgb.save(d/'input.png')
            env=os.environ.copy(); env['DR_GATE_VERSION']=GATE_VERSION; env['DR_JOB_DIR']=str(d); env['DR_PROJECT_DIR']=str(ROOT)
            command=[matlab_exe()]
            if os.name=='nt': command+=['-wait']
            command+=['-sd',str(ROOT/'matlab'),'-batch','screen_image']
            run=subprocess.run(command,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=300)
            if run.returncode or not (d/'result.json').exists():
                print("MATLAB job failed, exit code", run.returncode)
                raise RuntimeError('MATLAB could not finish. Check the server window for toolbox or model errors.')
            result=json.loads((d/'result.json').read_text())
            if result['quality'].get('accepted') is not True:
                quality.update(accepted=False, failed_checks=['matlab_quality'],
                               feedback='MATLAB quality checks failed. Recapture the fundus image.')
                return rejection(quality)
            result['quality'].update(gate_version=GATE_VERSION, failed_checks=[],
                                     input_width=rgb.width, input_height=rgb.height,
                                     upscaled=min(rgb.size)<224)
            for name in ['enhanced','heatmap','vessels']:
                f=d/(name+'.png')
                if f.exists(): result[name]='data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode()
            return result
    finally: LOCK.release()

class Handler(BaseHTTPRequestHandler):
    def send(self,status,data,kind='application/json'):
        body=json.dumps(data,allow_nan=False).encode() if kind=='application/json' else data
        self.send_response(status); self.send_header('Content-Type',kind)
        self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path=='/api/status':
            return self.send(200,{'runtime':'MATLAB','gate_version':GATE_VERSION,'matlab':bool(matlab_exe()),'model':(ROOT/'models/dr_model.mat').exists()})
        allowed={'/':'index.html','/style.css':'style.css','/app.js':'app.js'}
        if self.path not in allowed:return self.send(404,{'error':'Not found'})
        f=ROOT/'web'/allowed[self.path]
        self.send(200,f.read_bytes(),{'html':'text/html; charset=utf-8','css':'text/css','js':'text/javascript'}[f.suffix[1:]])
    def do_POST(self):
        if self.path!='/api/screen':return self.send(404,{'error':'Not found'})
        if self.headers.get('Origin') not in (None,'http://127.0.0.1:5000','http://localhost:5000'):
            return self.send(403,{'error':'Use the local website.'})
        try:
            lengths = self.headers.get_all('Content-Length', [])
            if not lengths:
                return self.send(411, {'error':'Content-Length is required.'})
            if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 16:
                return self.send(400, {'error':'Invalid Content-Length.'})
            size=int(lengths[0])
            if not 0<size<=MAX_BYTES:return self.send(413,{'error':'Choose an image under 15 MB.'})
            raw = self.rfile.read(size)
            if len(raw) != size:
                return self.send(400, {'error':'Incomplete upload.'})
            self.send(200,analyze(raw))
        except UploadError as e:self.send(400,{'error':str(e)})
        except subprocess.TimeoutExpired:self.send(504,{'error':'MATLAB exceeded 5 minutes. Check MATLAB and try again.'})
        except RuntimeError as e:self.send(503,{'error':str(e)})
        except Exception:
            import traceback; traceback.print_exc(); self.send(500,{'error':'Processing failed. Check the server window.'})
if __name__=='__main__':
    print('RetinaBridge: http://127.0.0.1:5000 — Ctrl+C to stop')
    ThreadingHTTPServer(('127.0.0.1',5000),Handler).serve_forever()
