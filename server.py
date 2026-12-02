# -*- coding: utf-8 -*-
"""Servidor web del Analizador de ofertas (solo biblioteca estándar).
   python server.py            → http://127.0.0.1:7860
   GET  /                      → la página
   POST /api/analizar          → {oferta, cv} y responde en directo (Server-Sent Events) con cada paso de los agentes
   GET  /api/ejemplo           → oferta de ejemplo (ficticia)
   GET  /api/lecciones         → la memoria del equipo
Límite: 8 análisis por IP y hora (las IAs gratuitas tienen cupo). No se guarda ninguna oferta ni CV."""
import json, os, time, threading, queue
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import agentes, equipo_v3

AQUI = os.path.dirname(os.path.abspath(__file__))
PUERTO = int(os.environ.get('PORT', 7860))
_uso = {}; _cerr = threading.Lock()

def permitido(ip):
    with _cerr:
        ahora = time.time(); L = [t for t in _uso.get(ip, []) if ahora - t < 3600]
        if len(L) >= 8: _uso[ip] = L; return False
        L.append(ahora); _uso[ip] = L; return True

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _envia(self, cod, tipo, cuerpo):
        b = cuerpo if isinstance(cuerpo, bytes) else cuerpo.encode('utf-8')
        self.send_response(cod); self.send_header('Content-Type', tipo); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path in ('/', '/index.html'):
            return self._envia(200, 'text/html; charset=utf-8', open(os.path.join(AQUI, 'static', 'index.html'), 'rb').read())
        if self.path == '/api/ejemplo':
            return self._envia(200, 'text/plain; charset=utf-8', open(os.path.join(AQUI, 'datos', 'oferta_ejemplo.txt'), 'rb').read())
        if self.path == '/api/lecciones':
            return self._envia(200, 'application/json; charset=utf-8', json.dumps(agentes.lecciones(), ensure_ascii=False))
        if self.path.startswith('/static/'):
            p = os.path.normpath(os.path.join(AQUI, self.path.lstrip('/')))
            if p.startswith(os.path.join(AQUI, 'static')) and os.path.isfile(p):
                tipo = 'image/png' if p.endswith('.png') else 'image/svg+xml' if p.endswith('.svg') else 'application/octet-stream'
                return self._envia(200, tipo, open(p, 'rb').read())
        self._envia(404, 'text/plain', 'no existe')
    def do_POST(self):
        if self.path != '/api/analizar': return self._envia(404, 'text/plain', 'no existe')
        try: d = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0) or 0)).decode('utf-8'))
        except Exception: return self._envia(400, 'text/plain', 'petición mal formada')
        ip = self.headers.get('X-Forwarded-For', self.client_address[0]).split(',')[0].strip()
        self.send_response(200); self.send_header('Content-Type', 'text/event-stream; charset=utf-8'); self.send_header('Cache-Control', 'no-cache'); self.end_headers()
        def manda(tipo, datos):
            try: self.wfile.write(('event: %s\ndata: %s\n\n' % (tipo, json.dumps(datos, ensure_ascii=False))).encode('utf-8')); self.wfile.flush()
            except Exception: pass
        if not permitido(ip):
            return manda('error', {'texto': 'Has hecho muchos análisis seguidos. Espera un rato (las IAs gratuitas tienen un cupo por hora).'})
        cola = queue.Queue()
        def trabajo():
            try: cola.put(('fin', equipo_v3.analizar_todo(d.get('oferta', ''), d.get('cvs') or ([d['cv']] if d.get('cv') else []), lambda e: cola.put(('paso', e)))))
            except Exception as e: cola.put(('error', {'texto': str(e)}))
        threading.Thread(target=trabajo, daemon=True).start()
        while True:
            tipo, datos = cola.get()
            manda(tipo, datos)
            if tipo in ('fin', 'error'): break

if __name__ == '__main__':
    print('Analizador de ofertas en http://127.0.0.1:%d' % PUERTO)
    # en el PC solo se escucha en el propio ordenador; en la nube (HOST=0.0.0.0) se abre al público
    ThreadingHTTPServer((os.environ.get('HOST', '127.0.0.1'), PUERTO), H).serve_forever()
