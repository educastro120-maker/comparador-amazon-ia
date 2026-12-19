"""
SEMILLAS POR ETIQUETA
=====================
Para cada etiqueta (Top) de cada categoría, busca en internet (Tavily) artículos ACTUALES sobre ese tema, le pide a Gemini que
extraiga SOLO de ese texto los modelos concretos que aparecen (hasta 20) y los apunta en data/modelos_deseados.txt con la etiqueta
al final (cuando la etiqueta no sale sola por la ficha). A partir de ahí el robot los va creando como borradores, ya bien etiquetados.
  - Gemini no usa su memoria: solo lo que dicen los artículos encontrados. Así no inventa modelos ni usa datos viejos.
  - Cada etiqueta se repasa cada SEMILLAS_DIAS días (por defecto 30) y por ejecución se tratan SEMILLAS_POR_EJECUCION etiquetas (por defecto 3).
  - Si en modelos_deseados.txt ya hay muchas líneas sin crear (SEMILLAS_MAX_PENDIENTES, por defecto 60), no añade más.
Estado: data/semillas.json
"""
import os, re, sys
from datetime import date, timedelta

import descubrir_catalogo as dc
import etiquetado
from ventas_semanales import emparejar, MARCAS_FIABLES
from google.genai import types

RUTA = os.path.join(dc.CARPETA_DATOS, "semillas.json")
RUTA_DESEADOS = os.path.join(dc.CARPETA_DATOS, "modelos_deseados.txt")
POR_EJECUCION = int(os.environ.get("SEMILLAS_POR_EJECUCION", "3") or 0)
DIAS = int(os.environ.get("SEMILLAS_DIAS", "30") or 30)
MAX_PENDIENTES = int(os.environ.get("SEMILLAS_MAX_PENDIENTES", "60") or 60)
POR_ETIQUETA = 20
VACIAS = {"top", "10", "mejores", "mejor", "tablets", "tablet", "smartphones", "smartphone", "smartwatches", "smartwatch", "para", "con", "de", "del",
          "los", "las", "en", "y", "o", "el", "la", "un", "una", "novedades", "relojes", "moviles", "móviles", "que", "por", "mas", "más"}


def limpiar_nombre(n):
    n = re.sub(r"\s+", " ", str(n)).strip()
    n = re.sub(r"\b\d+\s?(GB|TB)\b|\(.*?\)|\b[45]G\b|\bLTE\b|\bWi-?Fi\b", "", n, flags=re.I)
    n = re.sub(r"\b\d+\s?\+(?=\s|$)|\b(Inch|Pulgadas)\b", "", n, flags=re.I)
    return re.sub(r"\s+", " ", n).strip(" -–,.")


def palabra_clave(e):
    """Una palabra del nombre de la etiqueta con la que etiquetado.por_palabras la encuentre de forma única."""
    for w in re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{4,}", e["nombre"]):
        if w.lower() in VACIAS:
            continue
        hallada = etiquetado.por_palabras(e["categoria"], w)
        if hallada == [e["nombre"]] or (hallada and e["nombre"] in hallada and len(hallada) == 1):
            return w.lower()
    return ""


def tema(e):
    t = re.sub(r"\(.*?\)", "", e["nombre"])
    t = re.sub(r"^\s*(Top|Todos)\s+(\d+\s+)?", "", t, flags=re.I).strip()
    return t


def pedir_modelos(descripcion, tema_txt, contexto):
    hoy = date.today().strftime("%d/%m/%Y")
    limite = (date.today().replace(day=1) - __import__("datetime").timedelta(days=396)).strftime("%Y-%m")
    prompt = f"""Hoy es {hoy}. Tienes TEXTO ENCONTRADO EN INTERNET sobre: «{tema_txt}» ({descripcion}).
Usa EXCLUSIVAMENTE ese texto; no uses tu memoria. Extrae los modelos CONCRETOS (marca + modelo con su número o versión exacta, sin memoria ni color)
que los artículos recomiendan o destacan para ese tema, a la venta en España, sin duplicados, máximo {POR_ETIQUETA}.
Para cada uno indica su fecha de lanzamiento (AAAA-MM) según el texto; si el texto no la da, pon la que conozcas con seguridad o "" si dudas.
Solo interesan modelos lanzados desde {limite}. No pongas líneas genéricas sin modelo (p. ej. «Nothing Phone»). Si no hay modelos concretos, lista vacía.

Responde ÚNICAMENTE con JSON: {{"modelos": [{{"modelo": "Marca Modelo", "lanzamiento": "AAAA-MM"}}]}}

TEXTO ENCONTRADO:
{contexto}"""
    for modelo in dc.MODELOS:
        try:
            r = dc.client.models.generate_content(model=modelo, contents=prompt,
                                                  config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.0, max_output_tokens=4096))
            d = dc.json_desde_texto(r.text)
            if isinstance(d, dict):
                out = []
                for x in d.get("modelos", []):
                    nombre, fecha = (x.get("modelo"), str(x.get("lanzamiento", ""))[:7]) if isinstance(x, dict) else (x, "")
                    if not nombre:
                        continue
                    if not re.match(r"^\d{4}-\d{2}$", fecha) or fecha < limite:   # sin fecha fiable o anterior al límite: fuera
                        print(f"   ⏭️ Descartado «{nombre}»: lanzamiento {fecha or 'desconocido'} (solo desde {limite}).")
                        continue
                    out.append(str(nombre))
                return out
        except Exception as err:
            print(f"   ⚠️ Fallo con {modelo}: {type(err).__name__} -> {str(err)[:140]}")
    return []


def lineas_pendientes():
    try:
        return [l for l in open(RUTA_DESEADOS, encoding="utf-8").read().splitlines() if l.strip() and not l.lstrip().startswith("#")]
    except OSError:
        return []


def main():
    if POR_EJECUCION <= 0:
        print("⏭️ Semillas desactivadas (SEMILLAS_POR_EJECUCION=0).")
        return
    pend = lineas_pendientes()
    if len(pend) >= MAX_PENDIENTES:
        print(f"⏭️ Ya hay {len(pend)} modelos sin crear en modelos_deseados.txt (tope {MAX_PENDIENTES}): no se añaden más por ahora.")
        return
    estado = dc.cargar_json(dc.RUTA_ESTADO, {})
    registro = dc.cargar_json(dc.RUTA_PUBLICADOS, {})
    semillas = dc.cargar_json(RUTA, {})
    activas = {k for k, v in dc.categorias.cargar().items() if v.get("activa", True)}
    hoy = date.today()

    toca = []
    for e in etiquetado.cargar():
        cat = e.get("categoria", "").lower()
        if cat not in activas or e.get("tipo") == "manual" or "más vendidos" in e["nombre"].lower():
            continue
        ult = semillas.get(e["nombre"], {}).get("fecha", "2000-01-01")
        try:
            antiguedad = (hoy - date.fromisoformat(ult)).days
        except ValueError:
            antiguedad = 9999
        if antiguedad >= DIAS:
            toca.append((antiguedad, e))
    toca.sort(key=lambda x: -x[0])
    if not toca:
        print("✅ Todas las etiquetas están repasadas (se vuelven a mirar cada", DIAS, "días).")
        return

    conocido = " ".join(dc.slugify(l) for l in open(RUTA_DESEADOS, encoding="utf-8").read().splitlines()) if os.path.exists(RUTA_DESEADOS) else ""
    nuevas_lineas = []
    for _, e in toca[:POR_EJECUCION]:
        cat = e["categoria"].lower()
        cfg = dc.categorias.info(cat)
        t = tema(e)
        print(f"\n🌱 [{cat}] {e['nombre']}")
        try:
            res = dc.buscar_tavily(f"mejores {t} {cfg['descripcion']} {hoy.strftime('%B %Y')} análisis recomendados España", estado)
        except dc.SinCupo as err:
            print(f"🛑 {err}")
            break
        dc.guardar_json(dc.RUTA_ESTADO, estado)
        if not res:
            print("   ⚠️ Sin resultados.")
            continue
        modelos = pedir_modelos(cfg["descripcion"], t, dc.construir_contexto(res))
        kw = palabra_clave(e) if e.get("tipo") == "criterio" and not (e.get("regla") or {}).get("universo") == "categoria" else ""
        añadidas = 0
        for m in modelos:
            n = limpiar_nombre(m)
            if len(n.split()) < 2 or not re.search(r"\d", n) or n.split()[0].lower() not in MARCAS_FIABLES or añadidas >= POR_ETIQUETA:
                continue
            if emparejar(n, registro, cat) or dc.slugify(n) in conocido:
                continue
            nuevas_lineas.append(f"{cat} | {n} | {kw}")
            conocido += " " + dc.slugify(n)
            añadidas += 1
        semillas[e["nombre"]] = {"fecha": hoy.isoformat(), "modelos_leidos": len(modelos), "añadidos": añadidas}
        print(f"   📋 {len(modelos)} modelos leídos en los artículos; {añadidas} nuevos apuntados" + (f" con la etiqueta «{kw}»" if kw else ""))
    dc.guardar_json(RUTA, semillas)
    if nuevas_lineas:
        actual = open(RUTA_DESEADOS, encoding="utf-8").read() if os.path.exists(RUTA_DESEADOS) else ""
        with open(RUTA_DESEADOS, "a", encoding="utf-8") as fh:
            if actual and not actual.endswith("\n"):
                fh.write("\n")
            fh.write(f"# --- semillas por etiqueta {hoy:%d/%m/%Y} ---\n" + "\n".join(nuevas_lineas) + "\n")
        print(f"\n➕ {len(nuevas_lineas)} modelos nuevos apuntados en modelos_deseados.txt")


if __name__ == "__main__":
    main()
