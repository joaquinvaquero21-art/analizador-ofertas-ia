# Analizador de ofertas para LinkedIn · 5 agentes de IA que no se inventan nada

**▶ Pruébalo aquí: https://kim2929-analizador-ofertas.hf.space** (gratis, sin registro)

Pega una oferta de empleo (y, si quieres, un CV). Tres agentes de IA la analizan y **un revisor comprueba con código que cada dato sale de verdad del texto**: si algo no está en la oferta, no pasa al informe.

![Los agentes trabajando en directo](docs/agentes-en-directo.png)

## Qué hace
**Sube la oferta y varios currículums en PDF, Word o texto** (se leen en tu navegador).

**Para empresas y seleccionadores que buscan personal en LinkedIn:**
- **Ranking de candidatos** con nota de 0 a 10 calculada por código (imprescindible = doble que deseable), cada requisito con su cita del CV.
- **Nota de calidad de la oferta (0-100)** con consejos: salario, modalidad, contrato, funciones, lenguaje sin discriminación.
- **Botón para abrir la búsqueda directamente en LinkedIn.**
- **Anuncio optimizado para LinkedIn** (título, «Sobre el puesto», «Qué harás», «Qué buscamos»…). Lo que la oferta no dice va como **[completar]**, nunca inventado.
- **Preguntas de selección** en el formato de LinkedIn (sí/no o años de experiencia) con la respuesta ideal.
- **Búsqueda booleana** para el buscador de LinkedIn o LinkedIn Recruiter, montada con código (sintaxis siempre válida).
- **InMail** corto para contactar con candidatos.

**Y para el seleccionador:**
- **Saca los datos de la oferta**: puesto, contrato, jornada, salario, modalidad, requisitos imprescindibles y valorables, funciones… Cada dato lleva su **cita literal** y se puede ver marcada en la oferta.
- **Avisa de lo que no debería estar en un anuncio de empleo** (edad, sexo, «buena presencia»…), con un detector hecho con código además de la IA.
- **Prepara la primera llamada**: preguntas eliminatorias y abiertas, cada una con *qué escuchar* en la respuesta.
- **Propone cómo mejorar la oferta** (lo que falta, lo que confunde).
- **Compara con un CV** requisito a requisito (cumple / en parte / sin evidencia), citando el propio CV.
- **Aprende de sus errores**: cada tipo de fallo se guarda como lección genérica (sin datos de nadie) y los agentes la leen la próxima vez.

![Informe con alertas](docs/informe-alertas.png)

## Cómo funciona
1. **Lector (IA)** → extrae los datos en JSON; cada dato con una cita copiada de la oferta.
2. **Revisor (código, no IA)** → comprueba que cada cita existe en la oferta (sin importar tildes ni mayúsculas). Si no, devuelve el trabajo; lo que no se puede comprobar se descarta.
3. **Redactor (IA)** → escribe el informe usando solo los datos verificados.
3b. **Publicista (IA, en paralelo)** → prepara el material de LinkedIn; el revisor también lo comprueba.
4. **Revisor (IA + código)** → busca afirmaciones sin respaldo y comprueba las citas del CV; si falla algo, el Redactor lo rehace.

## Frente a otras herramientas
El asistente de LinkedIn y los generadores de anuncios (Textio, Workable, Indeed) escriben el anuncio; los comparadores (Jobscan, Novoresume) comparan un CV con una oferta. Esta demo lo junta todo, gratis, con ranking de varios CV, citas comprobadas y avisos legales de España.

## Técnica
- Interfaz con texturas propias generadas por código (`construir_web.py`: fibra de carbono, metal cepillado y circuito), red de agentes animada y resultados por pestañas.
- Lectura de PDF (pdf.js) y Word (mammoth.js) en el navegador.
- Python **sin dependencias** (solo biblioteca estándar): `server.py` (web + eventos en directo con Server-Sent Events) y `agentes.py` (los agentes, la comprobación de citas y la memoria).
- IA gratuita: **Groq** (`gpt-oss-120b` / `gpt-oss-20b`) y **Google Gemini** (`gemini-3.5-flash-lite`) de respaldo.
- Claves por variables de entorno: `GROQ_API_KEY`, `GEMINI_API_KEY`. Nunca van en el código.
- No guarda ninguna oferta ni CV. Límite de 8 análisis por IP y hora.
- Registro de las 10 vueltas de mejora: [docs/VUELTAS.md](docs/VUELTAS.md).

## Publicación
Funciona en Hugging Face Spaces (servidor gratuito ZeroGPU). `app_huggingface.py` arranca la app dentro de Gradio, que es lo que exige ese servidor, sin cambiar la página ni los agentes.

## Ejecutar en tu ordenador
```bash
export GROQ_API_KEY=...   # y/o GEMINI_API_KEY
python server.py          # http://127.0.0.1:7860
```

---
Hecho por **Joaquín Vaquero** trabajando con [Claude Code](https://claude.com/claude-code) (Anthropic): yo puse la idea, el criterio y las pruebas; la IA escribió el código. · [LinkedIn](https://www.linkedin.com/in/joaquin-vaquero-quintana)
