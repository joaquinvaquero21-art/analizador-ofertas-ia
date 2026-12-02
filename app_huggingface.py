# Arranque para Hugging Face Spaces (servidor gratuito ZeroGPU, que exige una app de Gradio con una función @spaces.GPU).
# Gradio arranca en el puerto 7860 y, delante de sus rutas, se ponen las de la app (la misma página y los mismos agentes).
# Gradio se queda la portada «/», que redirige al momento a «/app», donde está la página de verdad.
import os, json, queue, threading
import spaces
import gradio as gr
from fastapi import Request
from fastapi.responses import HTMLResponse, PlainTextResponse, JSONResponse, StreamingResponse
from fastapi.routing import APIRoute
import agentes, server, equipo_v3

AQUI = os.path.dirname(os.path.abspath(__file__))

@spaces.GPU(duration=5)
def gpu_no_usada(x=0):
    """La app no usa GPU (la IA va por API). Esta función solo existe porque ZeroGPU la exige."""
    return 'ok'

with gr.Blocks(title='Analizador de ofertas', head='<script>if(location.pathname==="/"||location.pathname==="")location.replace("/app"+location.search)</script>') as demo:
    gr.Markdown('Abriendo el Analizador de ofertas… Si no se abre solo, entra en [/app](/app).')
    b = gr.Button('comprobar', visible=False); t = gr.Textbox(visible=False)
    b.click(gpu_no_usada, None, t)

def portada(): return HTMLResponse(open(os.path.join(AQUI, 'static', 'index.html'), encoding='utf-8').read())
def ejemplo(): return PlainTextResponse(open(os.path.join(AQUI, 'datos', 'oferta_ejemplo.txt'), encoding='utf-8').read())
def lecciones(): return JSONResponse(agentes.lecciones())

async def analizar(req: Request):
    d = await req.json()
    ip = (req.headers.get('x-forwarded-for') or (req.client.host if req.client else '')).split(',')[0].strip()
    def flujo():
        def ev(tipo, datos): return 'event: %s\ndata: %s\n\n' % (tipo, json.dumps(datos, ensure_ascii=False))
        if not server.permitido(ip):
            yield ev('error', {'texto': 'Has hecho muchos análisis seguidos. Espera un rato (las IAs gratuitas tienen un cupo por hora).'}); return
        cola = queue.Queue()
        def trabajo():
            try: cola.put(('fin', equipo_v3.analizar_todo(d.get('oferta', ''), d.get('cvs') or ([d['cv']] if d.get('cv') else []), lambda e: cola.put(('paso', e)))))
            except Exception as e: cola.put(('error', {'texto': str(e)}))
        threading.Thread(target=trabajo, daemon=True).start()
        while True:
            tipo, datos = cola.get(); yield ev(tipo, datos)
            if tipo in ('fin', 'error'): break
    return StreamingResponse(flujo(), media_type='text/event-stream', headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

demo.launch(server_name='0.0.0.0', server_port=7860, prevent_thread_lock=True, ssr_mode=False)      # sin SSR: si no, Gradio se queda todas las páginas
nuevas = [APIRoute('/app', portada, methods=['GET']), APIRoute('/api/ejemplo', ejemplo, methods=['GET']),
          APIRoute('/api/lecciones', lecciones, methods=['GET']), APIRoute('/api/analizar', analizar, methods=['POST'])]
for r in reversed(nuevas): demo.app.router.routes.insert(0, r)      # delante de las de Gradio: «/» es la app
print('Analizador de ofertas listo (rutas propias delante de Gradio)')
demo.block_thread()
