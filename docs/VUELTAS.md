# Vueltas de mejora (revisión como seleccionador experto) · 2-dic-2026
Banco de pruebas: `..\banco.py` con las ofertas de `..\pruebas\` (ejemplo, enfermería, datos en inglés + CV, oferta sesgada, oferta vaga, receta). Prueba en navegador: `..\prueba_web2.py`.

1. **Diagnóstico:** la oferta sesgada («chica», «20-30 años», «buena presencia») se trataba como requisitos normales y proponía preguntar la edad; una receta se analizaba como oferta; «contrato de sustitución» acababa en «modalidad»; los requisitos en inglés no se traducían; el revisor no veía la oferta original (falsos rechazos).
2. **Datos más precisos:** campos nuevos contrato, jornada, incorporación y sector; modalidad solo presencial/híbrida/remota; un requisito por elemento (separa imprescindible y valorable); el marketing no cuenta como requisito.
3. **Revisor con la oferta original** como fuente de verdad; claves raras del modelo normalizadas.
4. **Alertas legales:** el Lector marca criterios discriminatorios y, además, un **detector hecho con código** (no IA) los encuentra; nunca pasan como requisito. Base comprobada en el BOE: LISOS (RDL 5/2000) art. 16.1.c y Ley 3/2023 de Empleo art. 5.a. Aviso orientativo en la web.
5. **Preguntas de seleccionador:** eliminatorias (sí/no) + abiertas con «qué escuchar»; nunca sobre edad, sexo, aspecto…; se filtran con código las que se apoyen en criterios discriminatorios; nombre de puesto neutro.
6. **Encaje requisito a requisito** (cumple / en parte / sin evidencia) con la cita del CV; la nota pesa los imprescindibles.
7. **Casos raros:** «no es una oferta» se para en 1 s sin gastar más IA; texto muy largo avisa y analiza 12.000 caracteres; se quitan restos de HTML pegado; traducción forzada (texto en español, cita en el idioma original).
8. **Copiar y descargar el informe** en texto (para pegarlo en un correo o en el ATS).
9. **Velocidad y cupos:** Groq reintenta tras un 429; Gemini 3.5 flash-lite sin «pensar» de respaldo (las 2.5 ya no se dan a cuentas nuevas); lecciones genéricas por tipo de fallo (sin datos personales); las preguntas no inventan umbrales.
10. **Revisión final en navegador** (escritorio y móvil) con la oferta sesgada, la de inglés con CV y la receta: todo correcto. 15-30 s por análisis.
