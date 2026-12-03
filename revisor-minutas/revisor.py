"""Núcleo del revisor de minutas. 100% local: habla solo con Ollama en 127.0.0.1."""
import json
import re
import urllib.request
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
NORMAS_DIR = BASE / "normas"
INFORMES_DIR = BASE / "informes"
CONFIG = BASE / "config.json"
HOST = "http://127.0.0.1:11434"
MAX_CHARS = 6000          # tamaño de cada trozo de minuta enviado al modelo

SISTEMA = """Eres un revisor de minutas. Verificas si una minuta cumple UNA norma específica.
Reglas estrictas:
- Basa tu análisis SOLO en el texto de la minuta y en la norma entregada. No inventes.
- Cita textualmente (entre comillas) el fragmento de la minuta que respalda cada hallazgo.
- Si la minuta no contiene lo que la norma exige, indícalo como incumplimiento.
- Responde en español, de forma breve y concreta.
Formato obligatorio:
VEREDICTO: CUMPLE | NO CUMPLE | NO APLICA | PARCIAL
HALLAZGOS:
- (lista de hallazgos con cita y qué parte de la norma se incumple)
RECOMENDACIÓN:
- (cómo corregirlo)"""


# ---------- configuración ----------
def cargar_config():
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return {"modelo": "", "instrucciones": ""}


def guardar_config(cfg):
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- normas ----------
def _seguro(nombre):
    n = re.sub(r"[^\w\- áéíóúñÁÉÍÓÚÑ]", "", nombre).strip()
    if not n:
        raise ValueError("Nombre de norma inválido")
    return n


def listar_normas():
    NORMAS_DIR.mkdir(exist_ok=True)
    return sorted(p.stem for p in NORMAS_DIR.glob("*.txt"))


def leer_norma(nombre):
    return (NORMAS_DIR / f"{_seguro(nombre)}.txt").read_text(encoding="utf-8")


def guardar_norma(nombre, texto):
    NORMAS_DIR.mkdir(exist_ok=True)
    (NORMAS_DIR / f"{_seguro(nombre)}.txt").write_text(texto, encoding="utf-8")


def borrar_norma(nombre):
    (NORMAS_DIR / f"{_seguro(nombre)}.txt").unlink(missing_ok=True)


# ---------- lectura de minutas ----------
def leer_documento(ruta):
    p = Path(ruta)
    ext = p.suffix.lower()
    if ext in (".txt", ".md"):
        for enc in ("utf-8", "cp1252", "latin-1"):
            try:
                return p.read_text(encoding=enc)
            except UnicodeDecodeError:
                continue
    if ext == ".docx":
        import docx  # python-docx
        d = docx.Document(str(p))
        partes = [x.text for x in d.paragraphs]
        for t in d.tables:
            for fila in t.rows:
                partes.append(" | ".join(c.text.strip() for c in fila.cells))
        return "\n".join(partes)
    if ext == ".pdf":
        from pypdf import PdfReader
        return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages)
    raise ValueError(f"Formato no soportado: {ext} (usa .docx, .pdf, .txt o .md)")


# ---------- Ollama (solo localhost) ----------
def _post(ruta, datos, timeout=600):
    req = urllib.request.Request(HOST + ruta, json.dumps(datos).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def modelos_disponibles():
    with urllib.request.urlopen(HOST + "/api/tags", timeout=5) as r:
        return [m["name"] for m in json.loads(r.read()).get("models", [])]


def consultar(modelo, usuario):
    r = _post("/api/chat", {
        "model": modelo, "stream": False,
        "options": {"temperature": 0, "num_ctx": 8192},
        "messages": [{"role": "system", "content": SISTEMA},
                     {"role": "user", "content": usuario}]})
    return r["message"]["content"].strip()


def dividir(texto, max_chars=MAX_CHARS):
    trozos, actual = [], ""
    for par in texto.splitlines(keepends=True):
        if len(actual) + len(par) > max_chars and actual:
            trozos.append(actual)
            actual = ""
        actual += par
    if actual.strip():
        trozos.append(actual)
    return trozos or [texto]


def _veredicto(txt):
    m = re.search(r"VEREDICTO:\s*\**\s*(NO CUMPLE|CUMPLE|NO APLICA|PARCIAL)", txt.upper())
    return m.group(1) if m else "REVISAR"


_PESO = {"NO CUMPLE": 4, "PARCIAL": 3, "REVISAR": 2, "CUMPLE": 1, "NO APLICA": 0}


def revisar(texto, normas, modelo, extra="", progreso=lambda m: None, cancelar=lambda: False):
    """normas: lista de nombres. Devuelve el informe en Markdown."""
    trozos = dividir(texto)
    resultados = []
    total = len(normas) * len(trozos)
    hecho = 0
    for nombre in normas:
        norma = leer_norma(nombre)
        salidas = []
        for i, trozo in enumerate(trozos, 1):
            if cancelar():
                raise InterruptedError("Revisión cancelada")
            progreso(f"[{hecho + 1}/{total}] Norma «{nombre}» (parte {i}/{len(trozos)})…")
            prompt = f"NORMA A VERIFICAR ({nombre}):\n{norma}\n\n"
            if extra.strip():
                prompt += f"INSTRUCCIONES ADICIONALES DEL USUARIO:\n{extra}\n\n"
            prompt += f"MINUTA (parte {i} de {len(trozos)}):\n\"\"\"\n{trozo}\n\"\"\""
            salidas.append(consultar(modelo, prompt))
            hecho += 1
        veredicto = max((_veredicto(s) for s in salidas), key=lambda v: _PESO[v])
        detalle = "\n\n".join(s if len(salidas) == 1 else f"*(parte {i})*\n{s}"
                              for i, s in enumerate(salidas, 1))
        resultados.append((nombre, veredicto, detalle))

    ahora = datetime.now().strftime("%d-%m-%Y %H:%M")
    out = [f"# Informe de revisión de minuta\n", f"Fecha: {ahora} · Modelo local: `{modelo}`\n",
           "## Resumen\n", "| Norma | Resultado |", "|---|---|"]
    out += [f"| {n} | **{v}** |" for n, v, _ in resultados]
    out.append("\n## Detalle\n")
    for n, v, d in resultados:
        out.append(f"### {n} — {v}\n\n{d}\n")
    out.append("\n> Revisión asistida por IA local. Debe ser validada por una persona.")
    return "\n".join(out)


def guardar_informe(contenido, nombre_base):
    INFORMES_DIR.mkdir(exist_ok=True)
    ruta = INFORMES_DIR / f"{Path(nombre_base).stem}_{datetime.now():%Y%m%d_%H%M%S}.md"
    ruta.write_text(contenido, encoding="utf-8")
    return ruta
