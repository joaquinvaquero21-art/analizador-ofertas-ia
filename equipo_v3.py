# -*- coding: utf-8 -*-
"""v3: varios CV (ranking), nota explicable calculada con código y calidad de la oferta (0-100).
Mejoras frente a la competencia (Jobscan, Textio, el asistente de LinkedIn, Reepl):
todo en uno, gratis, cada dato con su cita comprobada, avisos legales de España, ranking de varios CV y nota que se puede explicar."""
import json, time, threading
from agentes import ia, cita_ok, _bloque_lecciones, apuntar_leccion, LECCION_TIPO, _norm, analizar, lecciones

SIS_ENCAJE = """Eres el EVALUADOR de un equipo de selección. Comparas UN currículum con los requisitos VERIFICADOS de una oferta.
Devuelve SOLO un JSON:
{"nombre": str|null (nombre del candidato tal como aparece en el CV; null si no aparece),
 "titular": str (en 6-10 palabras, qué perfil es, sin inventar),
 "requisitos": [{"requisito": str (copia el texto del requisito), "tipo": "imprescindible"|"deseable", "estado": "cumple"|"parcial"|"sin_evidencia",
                 "evidencia": str|null (cita COPIADA LITERALMENTE del CV, 5-25 palabras; null si no hay)}],
 "puntos_fuertes": [str] (máx. 3, solo lo que el CV demuestra), "preguntar": [str] (máx. 3 cosas a comprobar en la entrevista)}
Recorre TODOS los imprescindibles y deseables. Si el CV no lo demuestra con una frase concreta, "sin_evidencia".
Nunca valores edad, sexo, aspecto, nacionalidad ni datos personales. Español."""

def nota_encaje(reqs):
    """nota 0-10 calculada con CÓDIGO: imprescindible pesa 2, deseable 1; cumple = 1, parcial = 0,5"""
    tot = got = 0.0
    for r in reqs:
        w = 2.0 if r.get('tipo') == 'imprescindible' else 1.0
        tot += w; got += w * {'cumple': 1.0, 'parcial': 0.5}.get(r.get('estado'), 0.0)
    return round(10 * got / tot, 1) if tot else 0.0

def encajar(datos, cv, n):
    reqs = [{'texto': x['texto'], 'tipo': 'imprescindible'} for x in datos.get('imprescindibles') or []] + \
           [{'texto': x['texto'], 'tipo': 'deseable'} for x in datos.get('deseables') or []]
    if not reqs: return None
    r, modelo = ia(SIS_ENCAJE + _bloque_lecciones('evaluador'),
                   'REQUISITOS VERIFICADOS:\n%s\n\nCV:\n"""\n%s\n"""' % (json.dumps(reqs, ensure_ascii=False), cv), 0.1)
    malas = 0
    for q in r.get('requisitos') or []:
        if q.get('evidencia'):
            if not cita_ok(q['evidencia'], cv): q['evidencia'] = None; q['estado'] = 'sin_evidencia'; malas += 1
        elif q.get('estado') in ('cumple', 'parcial'):
            q['estado'] = 'sin_evidencia'; malas += 1
    if malas: apuntar_leccion('evaluador', LECCION_TIPO['experiencia_cv'])
    if r.get('nombre') and not cita_ok(r['nombre'], cv): r['nombre'] = None
    r.update({'nota': nota_encaje(r.get('requisitos') or []), 'cv_n': n, 'citas_quitadas': malas, 'modelo': modelo})
    return r

def calidad_oferta(datos):
    """puntuación 0-100 de la OFERTA, con código: lo que más miran los candidatos en LinkedIn"""
    al = datos.get('alertas') or []; sal = _norm(datos.get('salario') or '')
    reglas = [
        ('Salario indicado', 20, bool(sal) and not any(w in sal for w in ('valia', 'competitivo', 'negociable')), 'Pon un rango salarial: es lo primero que mira un candidato (y la Ley 3/2023 de Empleo pide transparencia salarial).'),
        ('Modalidad clara', 10, bool(datos.get('modalidad')), 'Di si es presencial, híbrido o en remoto.'),
        ('Tipo de contrato', 10, bool(datos.get('contrato')), 'Indica el tipo de contrato.'),
        ('Jornada u horario', 5, bool(datos.get('jornada')), 'Indica la jornada y el horario.'),
        ('Funciones concretas', 15, len(datos.get('funciones') or []) >= 3, 'Describe al menos 3 funciones concretas.'),
        ('Requisitos acotados', 10, 1 <= len(datos.get('imprescindibles') or []) <= 6, 'Entre 1 y 6 imprescindibles: más que eso espanta a buenos candidatos.'),
        ('Empresa identificada', 10, bool(datos.get('empresa')), 'Di quién contrata.'),
        ('Lenguaje sin discriminación', 20, not any(a.get('tipo') in ('discriminacion', 'dato_prohibido') for a in al), 'Quita los criterios marcados en rojo.')]
    return {'puntos': sum(p for _, p, ok, _m in reglas if ok),
            'reglas': [{'regla': n, 'puntos': p, 'ok': ok, 'consejo': m} for n, p, ok, m in reglas]}

def analizar_todo(oferta, cvs=(), emitir=lambda e: None):
    t0 = time.time()
    def em(e):
        e.setdefault('t', 0)
        if not e['t']: e['t'] = round(time.time() - t0, 1)
        emitir(e)
    cvs = [c.strip()[:12000] for c in (cvs or []) if c and c.strip()][:6]
    def filtro(e):
        if cvs and e.get('agente') == 'equipo' and e.get('estado') == 'fin': return
        emitir(e)
    res = analizar(oferta, '', filtro)
    if res.get('no_es_oferta'): return res
    res['calidad'] = calidad_oferta(res['datos'])
    em({'agente': 'revisor', 'estado': 'hecho', 'texto': 'Calidad de la oferta: %d/100' % res['calidad']['puntos']})
    cands = [None] * len(cvs)
    def uno(i):
        em({'agente': 'evaluador', 'estado': 'trabajando', 'texto': 'Evaluando el CV %d de %d' % (i + 1, len(cvs))})
        try:
            cands[i] = encajar(res['datos'], cvs[i], i + 1); c = cands[i] or {}
            extra = ' (%d citas sin respaldo descartadas)' % c['citas_quitadas'] if c.get('citas_quitadas') else ''
            em({'agente': 'evaluador', 'estado': 'hecho', 'texto': 'CV %d · %s → %s/10%s' % (i + 1, c.get('nombre') or 'candidato', c.get('nota'), extra)})
        except Exception as e:
            em({'agente': 'evaluador', 'estado': 'aviso', 'texto': 'CV %d: no se pudo evaluar (%s)' % (i + 1, str(e)[:80])})
    for k in range(0, len(cvs), 2):            # de 2 en 2 (cupo de la IA gratuita)
        hs = [threading.Thread(target=uno, args=(i,), daemon=True) for i in range(k, min(k + 2, len(cvs)))]
        for h in hs: h.start()
        for h in hs: h.join(120)
    res['candidatos'] = sorted([c for c in cands if c], key=lambda c: -c['nota'])
    if cvs: em({'agente': 'equipo', 'estado': 'fin', 'texto': 'Análisis terminado: oferta + %d candidato(s)' % len(res['candidatos'])})
    return res
