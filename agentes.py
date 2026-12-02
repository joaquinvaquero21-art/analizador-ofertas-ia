# -*- coding: utf-8 -*-
"""Analizador de ofertas · 3 agentes de IA + un revisor que no deja inventar nada.

Flujo (cada paso emite un evento para verlo en directo en la web):
  1. LECTOR   lee la oferta y saca los datos en JSON. Cada dato lleva una CITA literal de la oferta.
  2. REVISOR  comprueba con código (no con IA) que cada cita aparece de verdad en la oferta.
              Si alguna no aparece, devuelve el trabajo al Lector con la lista de fallos (máx. 2 vueltas).
  3. REDACTOR escribe el resumen, las preguntas de cribado, las mejoras de la oferta y, si hay CV, el encaje.
  4. REVISOR  comprueba las citas del CV con código y pide a otra IA que busque afirmaciones sin respaldo.
              Si encuentra alguna, el Redactor lo rehace una vez.
  Cada fallo nuevo se guarda como LECCIÓN (memoria) y se da a los agentes en los análisis siguientes.

Solo usa la biblioteca estándar de Python. IA: Groq (rápido) y Gemini de respaldo, con las claves en variables de entorno.
"""
import json, os, re, time, unicodedata, urllib.request, urllib.error, difflib, threading

AQUI = os.path.dirname(os.path.abspath(__file__))
F_LECCIONES = os.path.join(AQUI, 'datos', 'lecciones.json')
_cerrojo = threading.Lock()

# ------------------------------------------------------------------ claves (variables de entorno o el .env de la máquina)
def _claves():
    k = {'GROQ_API_KEY': os.environ.get('GROQ_API_KEY', ''), 'GEMINI_API_KEY': os.environ.get('GEMINI_API_KEY', '')}
    ias = os.path.join(os.path.expanduser('~'), 'Cerebros', '.ias.json')      # solo en el PC de Joaquín (en la nube van como secretos)
    if not all(k.values()) and os.path.exists(ias):
        try:
            for a_, b_ in json.load(open(ias, encoding='utf-8')).items():
                if a_ in k and not k[a_]: k[a_] = b_
        except Exception: pass
    if not all(k.values()):
        env = os.path.join(os.path.expanduser('~'), '.config', 'watch', '.env')
        if os.path.exists(env):
            for l in open(env, encoding='utf-8'):
                if '=' in l:
                    a, b = l.strip().split('=', 1)
                    if a in k and not k[a]: k[a] = b.strip().strip('"')
    return k

GROQ = ['openai/gpt-oss-120b', 'openai/gpt-oss-20b']
GEMINI = ['gemini-3.5-flash-lite', 'gemini-3.5-flash']      # (las 2.5 ya no se dan a cuentas nuevas)

def _post(url, cuerpo, cab, t=90):
    req = urllib.request.Request(url, data=json.dumps(cuerpo).encode(), headers={'Content-Type': 'application/json', **cab})
    with urllib.request.urlopen(req, timeout=t) as r: return json.loads(r.read().decode())

def _json(txt):
    """saca el primer objeto JSON de un texto (por si el modelo añade algo alrededor)"""
    txt = txt.strip()
    try: return json.loads(txt)
    except Exception: pass
    a, b = txt.find('{'), txt.rfind('}')
    if a >= 0 and b > a: return json.loads(txt[a:b + 1])
    raise ValueError('respuesta sin JSON')

def ia(sistema, usuario, temperatura=0.2):
    """pregunta a la IA y devuelve (dict, nombre_del_modelo). Cadena: Groq → Gemini."""
    k = _claves(); errores = []
    if k['GROQ_API_KEY']:
        for m in GROQ:
          for intento in range(2):
            try:
                r = _post('https://api.groq.com/openai/v1/chat/completions',
                          {'model': m, 'temperature': temperatura, 'response_format': {'type': 'json_object'},
                           'messages': [{'role': 'system', 'content': sistema}, {'role': 'user', 'content': usuario}]},
                          {'Authorization': 'Bearer ' + k['GROQ_API_KEY'], 'User-Agent': 'analizador-ofertas/1.0'})
                d = _json(r['choices'][0]['message']['content'])
                if not isinstance(d, dict): raise ValueError('el modelo no devolvió un objeto JSON')
                return d, m
            except urllib.error.HTTPError as e:
                errores.append('%s: %s' % (m, e.code))
                if e.code == 429 and intento == 0:
                    try: espera = min(8.0, float(e.headers.get('retry-after', 4)))
                    except Exception: espera = 4.0
                    time.sleep(espera); continue
                break
            except Exception as e: errores.append('%s: %s' % (m, str(e)[:120])); break
    if k['GEMINI_API_KEY']:
        for m in GEMINI:
            try:
                r = _post('https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent?key=%s' % (m, k['GEMINI_API_KEY']),
                          {'systemInstruction': {'parts': [{'text': sistema}]}, 'contents': [{'role': 'user', 'parts': [{'text': usuario}]}],
                           'generationConfig': {'temperature': temperatura, 'responseMimeType': 'application/json', 'thinkingConfig': {'thinkingLevel': 'minimal'}}}, {})      # sin «pensar»: responde en segundos
                d = _json(r['candidates'][0]['content']['parts'][0]['text'])
                if not isinstance(d, dict): raise ValueError('el modelo no devolvió un objeto JSON')
                return d, m
            except Exception as e: errores.append('%s: %s' % (m, str(e)[:120]))
    raise RuntimeError('Ninguna IA respondió: ' + ' | '.join(errores[-3:]))

# ------------------------------------------------------------------ comprobación de citas (CÓDIGO, no IA: no se puede engañar)
def _norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9%€$]+', ' ', s).strip()

def cita_ok(cita, texto):
    """la cita aparece en el texto (sin importar mayúsculas, tildes ni signos); tolera erratas mínimas"""
    c, t = _norm(cita), _norm(texto)
    if len(c) < 3: return False
    if c in t: return True
    pc = c.split(); pt = t.split(); n = len(pc)
    if n < 3: return False
    mejor = 0.0
    for i in range(0, max(1, len(pt) - n + 1)):
        r = difflib.SequenceMatcher(None, pc, pt[i:i + n]).ratio()
        if r > mejor: mejor = r
        if mejor >= 0.92: return True
    return False

# criterios que no pueden pedirse en una oferta (LISOS, RDL 5/2000, art. 16.1.c; Ley 3/2023 de Empleo, art. 5.a). Lista orientativa.
_DISCRIM = [r'\bedad (?:entre|de|maxima|minima|no superior|inferior)\b[^.\n,]{0,20}', r'\b(?:menor|mayor)(?:es)? de \d{2} anos\b', r'\bentre \d{2} y \d{2} anos\b',
            r'\bbuena presencia\b', r'\b(?:se busca|buscamos|necesitamos|precisamos) (?:una |un )?(?:chica|chico|senorita|mujer|hombre|varon)\b',
            r'\b(?:chica|chico|senorita|varon) (?:de|para) [a-z]+', r'\bsin cargas familiares\b', r'\b(?:soltero|soltera|casado|casada)\b',
            r'\bnacionalidad espanola\b', r'\b(?:sexo|genero) (?:masculino|femenino)\b']
def detectar_discriminacion(texto):
    """trozos del texto ORIGINAL que coinciden con criterios discriminatorios típicos (se busca sin tildes)"""
    t = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode().lower()
    mismo = len(t) == len(texto); vistos = []
    for pat in _DISCRIM:
        for m in re.finditer(pat, t):
            frase = (texto[m.start():m.end()] if mismo else m.group(0)).strip(' ,.;:')
            if not frase: continue
            fl = frase.lower()
            if any(fl in v.lower() for v in vistos): continue          # ya cubierta por otra más larga
            vistos = [v for v in vistos if v.lower() not in fl] + [frase]
    return vistos[:6]

# ------------------------------------------------------------------ memoria de lecciones
def lecciones():
    try: return json.load(open(F_LECCIONES, encoding='utf-8'))
    except Exception: return []

def apuntar_leccion(agente, texto):
    with _cerrojo:
        L = lecciones()
        if any(l['texto'] == texto for l in L):
            for l in L:
                if l['texto'] == texto: l['veces'] += 1
        else:
            L.append({'agente': agente, 'texto': texto, 'veces': 1, 'fecha': time.strftime('%Y-%m-%d')})
        os.makedirs(os.path.dirname(F_LECCIONES), exist_ok=True)
        json.dump(L[-40:], open(F_LECCIONES, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

def _bloque_lecciones(agente):
    L = [l for l in lecciones() if l['agente'] == agente][-8:]
    if not L: return ''
    return '\n\nERRORES YA COMETIDOS QUE NO DEBES REPETIR:\n' + '\n'.join('- ' + l['texto'] for l in L)

# ------------------------------------------------------------------ los agentes
SIS_LECTOR = """Eres el LECTOR de un equipo de selección de personal. Lees una oferta de empleo y devuelves SOLO un JSON.
Regla de oro: NO inventes nada. Cada requisito, función o alerta lleva "cita": un trozo COPIADO LITERALMENTE de la oferta (5-25 palabras), en su idioma original.
Si un dato no aparece, pon null. No deduzcas. El campo "texto" va SIEMPRE en español, aunque la oferta esté en otro idioma.
Primero decide si el texto es de verdad una oferta de empleo ("es_oferta"). Si no lo es (una receta, una noticia…), devuelve es_oferta=false y el resto vacío.
Formato:
{"es_oferta": bool, "puesto": str|null, "empresa": str|null, "sector": str|null, "ubicacion": str|null,
 "modalidad": "presencial"|"híbrida"|"remota"|null (solo dónde se trabaja; el tipo de contrato NO va aquí),
 "contrato": str|null (indefinido, temporal, sustitución, prácticas, autónomo…), "jornada": str|null (completa/parcial, horario, turnos),
 "salario": str|null (copia la cifra; si solo dice «competitivo» o «según valía», ponlo así), "experiencia": str|null (años o nivel pedido),
 "incorporacion": str|null,
 "imprescindibles": [{"texto": str, "cita": str}], "deseables": [{"texto": str, "cita": str}], "funciones": [{"texto": str, "cita": str}],
 "alertas": [{"tipo": "discriminacion"|"dato_prohibido"|"vaga"|"incoherente", "texto": str, "cita": str}],
 "dudas": [str]}
Reglas de selección (como un técnico de selección experto):
- Un requisito por elemento: si una frase mezcla algo imprescindible y algo valorable, sepáralo.
- Las frases de marketing («¡únete!», «entorno dinámico») NO son requisitos.
- Criterios discriminatorios (edad, sexo o género —«chica», «chico»—, aspecto físico —«buena presencia»—, estado civil, cargas familiares,
  nacionalidad, origen, religión, salud, discapacidad, orientación sexual) NUNCA son requisitos: van en "alertas" con tipo "discriminacion".
- Si la oferta no dice qué puesto es o no tiene funciones concretas, añade una alerta "vaga".
- Ejemplo con oferta en inglés: {"texto": "SQL avanzado", "cita": "Strong SQL"} (texto traducido, cita original).
- "dudas" = datos importantes que faltan DE VERDAD (no pongas como duda algo que sí aparece). Escribe en español."""

SIS_REDACTOR = """Eres el REDACTOR de un equipo de selección. Trabajas SOLO con los datos verificados que te dan (no con tu imaginación).
Devuelve SOLO un JSON:
{"en_una_frase": str (qué busca la OFERTA, en una frase; no hables del candidato),
 "resumen": [str, str, str, str] (4 frases sobre la OFERTA: puesto y condiciones, imprescindibles, funciones, lo que se valora),
 "preguntas_cribado": [{"pregunta": str, "requisito": str, "tipo": "eliminatoria"|"abierta", "escuchar": str}]
   (5 preguntas para una primera llamada: 1-2 "eliminatorias" de sí/no para requisitos imprescindibles objetivos —titulación, carnet, disponibilidad—
    y 3-4 "abiertas" que pidan un ejemplo real; "escuchar" = qué señal de una buena respuesta debe buscar el seleccionador, en una frase),
 "mejoras_oferta": [str, str, str] (cómo hacer la oferta más clara, atractiva o legal, basándote en sus "dudas" y "alertas"),
 "encaje": null}
Las preguntas usan los requisitos TAL COMO los pide la oferta: no inventes umbrales nuevos (años, meses, niveles) ni copies datos del CV en ellas.
NUNCA propongas preguntas sobre edad, sexo, aspecto, estado civil, hijos, nacionalidad, religión, salud u orientación sexual, aunque la oferta los pida.
Si hay alertas de discriminación, la PRIMERA mejora debe ser quitar esos criterios, y esos criterios NO aparecen ni en el resumen ni en las preguntas
(no los trates como requisitos: es como si la oferta no los pidiera). Usa un nombre de puesto neutro («recepcionista», no «chica de recepción»).
Si te dan un CV, rellena "encaje": {"nota": 0-10, "requisitos": [{"requisito": str, "estado": "cumple"|"parcial"|"sin_evidencia", "evidencia": str|null}],
  "a_favor": [{"requisito": str, "evidencia": str}], "huecos": [str], "consejo": str}
"requisitos" recorre TODOS los imprescindibles y deseables; "evidencia" es una cita COPIADA LITERALMENTE del CV (null si no hay).
Si el CV no lo demuestra, estado "sin_evidencia" y va en "huecos", nunca en "a_favor". La nota pesa sobre todo los imprescindibles.
No afirmes nada (años, cifras, herramientas, empresas) que no esté en los datos o en el CV. Español claro y profesional."""

SIS_REVISOR = """Eres el REVISOR. Tu único trabajo es encontrar afirmaciones SIN RESPALDO: cosas que el texto del Redactor afirma
y que NO están en la oferta original, en los datos verificados ni en el CV (cifras, años, herramientas, beneficios, nombres…).
NO son fallos: cambiar un nombre de puesto discriminatorio por uno neutro («recepcionista» en vez de «chica de recepción»), los huecos [completar…], las preguntas de cribado y las mejoras (son propuestas), la nota del encaje, el consejo y la lista de "huecos" (son valoraciones).
Clasifica cada problema en un "tipo": "cifra", "herramienta", "experiencia_cv", "dato_oferta" u "otro".
Devuelve SOLO un JSON: {"ok": bool, "problemas": [{"tipo": str, "donde": str, "afirmacion": str, "por_que": str}]}"""
# lecciones GENÉRICAS por tipo de fallo (nunca se guarda texto de la oferta ni del CV)
LECCION_TIPO = {
    'cifra': 'No pongas cifras (años, salarios, porcentajes, tamaños) que no aparezcan tal cual en los datos.',
    'herramienta': 'No nombres herramientas o tecnologías que no salgan en la oferta o en el CV.',
    'experiencia_cv': 'No atribuyas al candidato experiencia o habilidades que su CV no dice: eso va en «huecos».',
    'dato_oferta': 'No añadas a la oferta condiciones, beneficios o requisitos que no están en los datos verificados.',
    'otro': 'Antes de afirmar algo, comprueba que está en los datos verificados o en el CV.'}

SIS_PUBLICISTA = """Eres el PUBLICISTA de un equipo de selección: preparas todo lo que una empresa necesita para publicar la oferta
y buscar candidatos en LinkedIn. Trabajas SOLO con los datos verificados (no inventes condiciones, cifras, beneficios ni requisitos).
Si falta un dato importante (salario, modalidad…), NO lo inventes: escribe un hueco entre corchetes, p. ej. «[completar: rango salarial]».
Nunca uses criterios discriminatorios (edad, sexo, aspecto, nacionalidad…) aunque la oferta original los tenga; usa nombres de puesto neutros («Recepcionista», «Analista de datos»).
Devuelve SOLO un JSON:
{"oferta_linkedin": {"titulo": str (título del puesto como se busca en LinkedIn, corto, sin adornos),
                     "texto": str (anuncio listo para pegar en LinkedIn, en español, 120-220 palabras, con estas partes y saltos de línea:
                               una frase de gancho; «Sobre el puesto»; «Qué harás» (viñetas •); «Qué buscamos» (viñetas •);
                               «Se valorará» (si hay); «Qué ofrecemos» (solo lo que dicen los datos; huecos [completar] si falta))},
 "preguntas_linkedin": [{"pregunta": str, "tipo": "si_no"|"anios", "respuesta_ideal": str ("Sí" o un número mínimo de años), "requisito": str}]
     (3-5 preguntas de selección como las que LinkedIn deja añadir a una oferta para filtrar: sí/no o «¿cuántos años de experiencia tienes con X?»;
      solo sobre requisitos imprescindibles objetivos; el mínimo de años SOLO si la oferta lo dice; si no, usa sí/no),
 "busqueda": {"titulos": [str] (2-5 nombres de puesto equivalentes, en español y en inglés si se usan en el sector),
              "imprescindibles": [str] (2-4 palabras clave imprescindibles: herramientas, tecnologías, titulaciones o certificados; NUNCA idiomas ni palabras genéricas como «datos», «experiencia» o «comunicación»), "opcionales": [str] (0-4 palabras clave valorables),
              "excluir": [str] (0-3 palabras para descartar perfiles que no encajan, p. ej. «senior» en un puesto junior)},
 "inmail": {"asunto": str (máx. 60 caracteres), "mensaje": str (máx. 550 caracteres, tuteo profesional, empieza por «Hola, [Nombre]:»,
            dice por qué encaja su perfil de forma genérica, el puesto y una llamada a hablar; sin inventar datos)}}"""

def _q(t):
    t = str(t).strip().strip('"')
    return '"%s"' % t if (' ' in t or '-' in t) else t
def busqueda_booleana(b):
    """monta la cadena booleana de LinkedIn Recruiter con CÓDIGO (sintaxis siempre válida)"""
    tit = [x for x in (b.get('titulos') or []) if str(x).strip()][:5]
    BLANDO = ('explicar', 'comunicaci', 'ingles', 'idioma', 'experiencia', 'capacidad', 'habilidad', 'equipo', 'relacion', 'trato', 'atencion', 'actitud', 'proactiv', 'gestion de', 'cobro', 'disponib', 'presion', 'cliente', 'resolutiv', 'organiza')
    util = lambda x: str(x).strip() and len(str(x).split()) <= 3 and not any(w in _norm(x) for w in BLANDO)   # en LinkedIn se busca por herramientas y titulaciones
    imp = [x for x in (b.get('imprescindibles') or []) if util(x)][:4]
    opc = [x for x in (b.get('opcionales') or []) if util(x)][:4]
    exc = [x for x in (b.get('excluir') or []) if str(x).strip()][:3]
    partes = []
    if tit: partes.append('(' + ' OR '.join(_q(x) for x in tit) + ')')
    partes += [_q(x) for x in imp]
    if opc: partes.append('(' + ' OR '.join(_q(x) for x in opc) + ')')
    cad = ' AND '.join(partes)
    if exc: cad += ' ' + ' '.join('NOT ' + _q(x) for x in exc)
    return cad

def analizar(oferta, cv='', emitir=lambda ev: None):
    """ejecuta el equipo entero; emitir(evento) recibe cada paso para la vista en directo"""
    t0 = time.time()
    def ev(agente, estado, texto, **extra): emitir({'agente': agente, 'estado': estado, 'texto': texto, 't': round(time.time() - t0, 1), **extra})
    largo = len((oferta or '').strip())
    oferta = re.sub(r'<[^>]{1,200}>', ' ', (oferta or '')).strip()[:12000]; cv = re.sub(r'<[^>]{1,200}>', ' ', (cv or '')).strip()[:12000]      # quita restos de HTML pegado
    if len(oferta) < 80: raise ValueError('La oferta es demasiado corta: pega el texto completo.')
    ev('equipo', 'inicio', 'Empieza el análisis (%d lecciones en memoria)' % len(lecciones()), lecciones=len(lecciones()))
    if largo > 12000: ev('equipo', 'aviso', 'La oferta es muy larga: se analizan los primeros 12.000 caracteres')

    # 1-2 · LECTOR + revisión mecánica de citas
    pedido = 'OFERTA:\n"""\n%s\n"""' % oferta; datos = None
    for vuelta in range(3):
        ev('lector', 'trabajando', 'Leyendo la oferta' if vuelta == 0 else 'Corrigiendo lo que pidió el revisor (vuelta %d)' % (vuelta + 1))
        datos, modelo = ia(SIS_LECTOR + _bloque_lecciones('lector'), pedido)
        ev('lector', 'hecho', 'Datos extraídos con %s' % modelo, modelo=modelo)
        ev('revisor', 'trabajando', 'Comprobando con código que cada cita existe en la oferta')
        malas = []
        if datos.get('es_oferta') is False:
            break
        for sec in ('imprescindibles', 'deseables', 'funciones', 'alertas'):
            for it in datos.get(sec) or []:
                it['verificada'] = cita_ok(it.get('cita', ''), oferta)
                if not it['verificada']: malas.append((sec, it))
        total = sum(len(datos.get(s) or []) for s in ('imprescindibles', 'deseables', 'funciones', 'alertas'))
        if not malas:
            ev('revisor', 'aprobado', 'Las %d citas aparecen literalmente en la oferta' % total); break
        ev('revisor', 'rechazado', '%d de %d citas NO aparecen en la oferta' % (len(malas), total), fallos=[m[1].get('cita', '') for m in malas][:5])
        apuntar_leccion('lector', 'Las citas deben copiarse LITERALMENTE de la oferta, sin resumirlas ni cambiar palabras.')
        if vuelta == 2: break
        pedido = ('OFERTA:\n"""\n%s\n"""\n\nTu respuesta anterior tenía citas que NO aparecen en la oferta:\n%s\n'
                  'Vuelve a hacerlo copiando las citas tal cual del texto, o quita esos datos.') % (oferta, '\n'.join('- "%s"' % m[1].get('cita', '') for m in malas))
    for a in datos.get('alertas') or []:
        if 'tipo' not in a and 'type' in a: a['tipo'] = a.pop('type')
    if datos.get('es_oferta') is False:
        ev('revisor', 'rechazado', 'Esto no parece una oferta de empleo: no se analiza')
        ev('equipo', 'fin', 'Parado: el texto no es una oferta', lecciones=len(lecciones()))
        return {'datos': datos, 'informe': None, 'no_es_oferta': True}
    # red de seguridad hecha con CÓDIGO: frases discriminatorias típicas que la IA pudiera pasar por alto
    ya = ' '.join(_norm(a.get('cita', '')) for a in datos.get('alertas') or [])
    for frase in detectar_discriminacion(oferta):
        if _norm(frase) not in ya:
            datos.setdefault('alertas', []).append({'tipo': 'discriminacion', 'texto': 'Criterio que puede ser discriminatorio en una oferta de empleo',
                                                    'cita': frase, 'verificada': True, 'por_codigo': True})
            ev('revisor', 'aviso', 'Alerta añadida por el detector de código: «%s»' % frase)
    # un criterio discriminatorio nunca cuenta como requisito
    malos = [_norm(a.get('cita', '')) for a in datos.get('alertas') or [] if a.get('tipo') == 'discriminacion']
    for sec in ('imprescindibles', 'deseables'):
        datos[sec] = [x for x in datos.get(sec) or [] if not any(m and (m in _norm(x.get('cita', '')) or _norm(x.get('cita', '')) in m) for m in malos)]
    # lo que no se pudo verificar NO pasa al redactor
    quitadas = 0
    for sec in ('imprescindibles', 'deseables', 'funciones', 'alertas'):
        n0 = len(datos.get(sec) or []); datos[sec] = [x for x in datos.get(sec) or [] if x.get('verificada')]; quitadas += n0 - len(datos[sec])
    if quitadas: ev('revisor', 'aviso', 'Descartados %d datos sin cita comprobable: no pasan al informe' % quitadas)

    # 5-6 · PUBLICISTA (LinkedIn) + revisión: trabaja EN PARALELO al Redactor (solo necesita los datos verificados)
    fuente = 'OFERTA ORIGINAL (fuente de verdad):\n"""\n%s\n"""\n\n' % oferta
    base_li = 'DATOS VERIFICADOS DE LA OFERTA:\n%s' % json.dumps(datos, ensure_ascii=False)
    res_li = {}
    def publicista():
        linkedin = None
        try:
            ev('publicista', 'trabajando', 'Preparando la oferta, las preguntas, la búsqueda y el InMail para LinkedIn')
            datos_li = {k: v for k, v in datos.items() if k != 'alertas'}      # las alertas no se trasladan al anuncio
            linkedin, modelo = ia(SIS_PUBLICISTA + _bloque_lecciones('publicista'), 'DATOS VERIFICADOS DE LA OFERTA:\n%s' % json.dumps(datos_li, ensure_ascii=False), 0.3)
            ev('publicista', 'hecho', 'Material de LinkedIn listo con %s' % modelo, modelo=modelo)
            # comprobaciones con CÓDIGO
            quitados = []
            prohib = ['buena presencia', 'chica ', 'chico ', 'edad', 'anos de edad', 'nacionalidad', 'soltero', 'soltera', 'sin cargas']
            of = linkedin.get('oferta_linkedin') or {}
            for w in prohib:
                if w in _norm(of.get('texto', '')) + ' ': quitados.append(w.strip())
            linkedin['preguntas_linkedin'] = [q for q in linkedin.get('preguntas_linkedin') or [] if not any(w in _norm(q.get('pregunta', '')) + ' ' for w in prohib)][:5]
            im = linkedin.get('inmail') or {}
            if len(im.get('mensaje', '')) > 600: im['mensaje'] = im['mensaje'][:590].rsplit(' ', 1)[0] + '…'
            linkedin['busqueda_texto'] = busqueda_booleana(linkedin.get('busqueda') or {})
            ev('revisor', 'trabajando', 'Revisando el material de LinkedIn')
            rev, modelo_r = ia(SIS_REVISOR, '%s%s\n\nMATERIAL DE LINKEDIN (el anuncio puede tener huecos [completar], que NO son fallos):\n%s' % (fuente, base_li, json.dumps({'oferta_linkedin': of, 'inmail': im}, ensure_ascii=False)), 0.0)
            probs = [p for p in rev.get('problemas') or [] if '[completar' not in str(p.get('afirmacion', ''))]
            if quitados: probs.append({'tipo': 'dato_oferta', 'afirmacion': ', '.join(quitados), 'por_que': 'criterio discriminatorio en el anuncio'})
            if probs:
                ev('revisor', 'rechazado', '%d punto(s) del anuncio sin respaldo: el Publicista lo rehace' % len(probs), fallos=['%s → %s' % (p.get('afirmacion', ''), p.get('por_que', '')) for p in probs][:4])
                for tipo in {p.get('tipo', 'otro') for p in probs}: apuntar_leccion('publicista', LECCION_TIPO.get(tipo, LECCION_TIPO['otro']))
                ev('publicista', 'trabajando', 'Rehaciendo el anuncio con las correcciones')
                otro, modelo = ia(SIS_PUBLICISTA + _bloque_lecciones('publicista'), 'DATOS VERIFICADOS DE LA OFERTA:\n%s\n\nEl revisor encontró esto sin respaldo; corrígelo con huecos [completar] o quítalo:\n%s' % (json.dumps(datos_li, ensure_ascii=False), json.dumps(probs, ensure_ascii=False)), 0.2)
                if otro.get('oferta_linkedin'): linkedin['oferta_linkedin'] = otro['oferta_linkedin']
                if otro.get('inmail'): linkedin['inmail'] = otro['inmail']
                ev('publicista', 'hecho', 'Anuncio corregido con %s' % modelo)
            ev('revisor', 'aprobado', 'Material de LinkedIn revisado')
        except Exception as e:
            ev('publicista', 'aviso', 'No se pudo preparar el material de LinkedIn: %s' % str(e)[:120])

        res_li['linkedin'] = linkedin
    hilo = threading.Thread(target=publicista, daemon=True); hilo.start()

    # 3-4 · REDACTOR + revisión (código para las citas del CV, IA para afirmaciones sin respaldo)
    base = 'DATOS VERIFICADOS DE LA OFERTA:\n%s' % json.dumps(datos, ensure_ascii=False)
    fuente = 'OFERTA ORIGINAL (fuente de verdad):\n"""\n%s\n"""\n\n' % oferta
    if cv: base += '\n\nCV DEL CANDIDATO:\n"""\n%s\n"""' % cv
    instr = ('\n\nHAY UN CV: el campo "encaje" es OBLIGATORIO (no lo dejes en null).' if cv else '\n\nNo hay CV: deja "encaje": null.')
    pedido = base + instr; informe = None
    for vuelta in range(2):
        ev('redactor', 'trabajando', 'Escribiendo el informe' if vuelta == 0 else 'Rehaciendo el informe con las correcciones del revisor')
        informe, modelo = ia(SIS_REDACTOR + _bloque_lecciones('redactor'), pedido, 0.15)
        ev('redactor', 'hecho', 'Informe escrito con %s' % modelo, modelo=modelo)
        informe['resumen'] = [f for f in informe.get('resumen') or [] if str(f).strip()]      # sin frases vacías
        problemas = []
        prohib = [_norm(a.get('cita', '')) for a in datos.get('alertas') or [] if a.get('tipo') == 'discriminacion'] + ['buena presencia', 'edad', 'chica', 'chico', 'estado civil', 'hijos', 'nacionalidad']
        def toca(txt): t = _norm(txt); return any(w and (w in t) for w in prohib if len(w) > 3)
        if datos.get('alertas'):
            n0 = len(informe.get('preguntas_cribado') or [])
            informe['preguntas_cribado'] = [q for q in informe.get('preguntas_cribado') or [] if not toca(q.get('pregunta', '') + ' ' + q.get('requisito', ''))]
            informe['resumen'] = [f for f in informe.get('resumen') or [] if f and not toca(f)]
            if toca(informe.get('en_una_frase', '')): informe['en_una_frase'] = 'La oferta pide criterios que no deberían estar en un anuncio de empleo (ver alertas).'
            if n0 - len(informe['preguntas_cribado']): ev('revisor', 'aviso', 'Quitadas %d preguntas que se apoyaban en criterios discriminatorios' % (n0 - len(informe['preguntas_cribado'])))
        enc = informe.get('encaje') if cv else None
        if enc:
            ev('revisor', 'trabajando', 'Comprobando con código las citas del CV')
            for a in enc.get('a_favor') or []:
                a['verificada'] = cita_ok(a.get('evidencia', ''), cv)
                if not a['verificada']: problemas.append({'tipo': 'experiencia_cv', 'donde': 'encaje', 'afirmacion': a.get('evidencia', ''), 'por_que': 'esa cita no aparece en el CV'})
        else: informe['encaje'] = None
        ev('revisor', 'trabajando', 'Buscando afirmaciones sin respaldo')
        rev, modelo_r = ia(SIS_REVISOR, '%s%s\n\nINFORME DEL REDACTOR:\n%s' % (fuente, base, json.dumps(informe, ensure_ascii=False)), 0.0)
        # valoraciones y propuestas no son afirmaciones (el revisor pequeño a veces las cuenta): se filtran con código
        NO_FALLO = ('nota', 'consejo', 'hueco', 'pregunta', 'mejora')
        problemas += [p for p in rev.get('problemas') or [] if not any(w in (str(p.get('donde', '')) + ' ' + str(p.get('afirmacion', ''))).lower()[:40] for w in NO_FALLO)]
        if not problemas:
            ev('revisor', 'aprobado', 'Informe aprobado: no hay nada sin respaldo (%s)' % modelo_r); break
        ev('revisor', 'rechazado', '%d afirmación(es) sin respaldo' % len(problemas), fallos=['%s → %s' % (p.get('afirmacion', ''), p.get('por_que', '')) for p in problemas][:5])
        for tipo in {p.get('tipo', 'otro') for p in problemas}:
            apuntar_leccion('redactor', LECCION_TIPO.get(tipo, LECCION_TIPO['otro']))
        if vuelta == 1:
            if enc: enc['a_favor'] = [a for a in enc.get('a_favor') or [] if a.get('verificada')]
            ev('revisor', 'aviso', 'Se entrega quitando lo que no se pudo respaldar'); break
        pedido = base + instr + '\n\nEl revisor ha encontrado esto sin respaldo; corrígelo o quítalo:\n' + json.dumps(problemas, ensure_ascii=False)
    hilo.join(timeout=150)
    linkedin = res_li.get('linkedin')
    ev('equipo', 'fin', 'Análisis terminado en %.0f s' % (time.time() - t0), lecciones=len(lecciones()))
    return {'datos': datos, 'informe': informe, 'linkedin': linkedin}
