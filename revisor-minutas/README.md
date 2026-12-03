# Revisor de minutas local

Revisa minutas contra tus normas con una IA que corre **en tu PC** (Ollama). Nada sale a internet:
`offline_guard.py` bloquea por código cualquier conexión que no sea a `127.0.0.1`.

## Instalación (Windows 11, una vez)
1. Instala Python 3.11+ (python.org) y Ollama (ollama.com).
2. Con internet, solo para bajar el modelo (después puedes desconectar el PC):
   `ollama pull qwen2.5:7b`  (o `llama3.1:8b`; con poca RAM: `qwen2.5:3b`).
3. Doble clic en `iniciar.bat` (crea el entorno e instala `python-docx` y `pypdf` la primera vez).

## Uso
- Elige la minuta (.docx, .pdf con texto, .txt, .md), marca las normas, escribe instrucciones extra si quieres y pulsa **REVISAR**.
- **Normas nuevas:** botón *Nueva norma*, o deja un `.txt` en la carpeta `normas/`. Cada archivo = una norma; se revisa una por una.
- El informe se guarda en `informes/` (resumen CUMPLE / NO CUMPLE / PARCIAL por norma + hallazgos con cita).

## Límites reales
- La IA local puede equivocarse: el informe es apoyo, no reemplaza revisión humana. Los modelos más grandes aciertan más.
- PDF escaneados (imagen) no se leen; necesitan OCR previo.
- Para clasificada: el bloqueo cubre este programa; Ollama también corre local, pero revisa su configuración con TI si hay políticas internas.
