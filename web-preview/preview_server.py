from http.server import SimpleHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent
VENDOR=ROOT.parent/'text-to-sign/public/static/vendor/three'
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a,directory=str(ROOT),**kw)
    def translate_path(self,path):
        p=urlsplit(path).path
        if p.startswith('/vendor/'):
            target=(VENDOR/p[len('/vendor/'):]).resolve()
            if target.is_relative_to(VENDOR.resolve()):return str(target)
        if p=='/':return str(ROOT/'preview.html')
        return super().translate_path(path)
    def do_POST(self):
        if self.path!='/capture':self.send_error(404);return
        n=int(self.headers.get('Content-Length',0))
        if not 0<n<12000000:self.send_error(400);return
        data=self.rfile.read(n)
        if not data.startswith(b'\x89PNG'):self.send_error(400);return
        (ROOT/'web_canvas_025.png').write_bytes(data)
        self.send_response(200);self.end_headers()
HTTPServer(('127.0.0.1',8765),Handler).serve_forever()
