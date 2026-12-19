"""
RANKING SEMANAL DE MÁS VENDIDOS (con fuente y fecha)
====================================================
Una vez por semana y categoría: busca en internet (Tavily) listas de «más vendidos» en España, le pide a Gemini que SOLO copie
el orden que aparece en el texto (nunca de memoria) y guarda en data/ventas.json en qué puesto está cada uno de TUS productos,
junto con la fuente y la fecha. Las páginas «más vendidos» (regla con "ventas") se ordenan con ese archivo y enseñan la fuente.
Gasto: 2 créditos de Tavily y 1 llamada a Gemini por categoría y semana. Si no se encuentra un ranking fiable, no cambia nada.
Variables: VENTAS_CATEGORIAS (por defecto: las de data/categorias.json), FORZAR_VENTAS=si (ignora el plazo de 6 días).
"""
import os
import re, sys
from datetime import date, timedelta

import descubrir_catalogo as dc
from google.genai import types

RUTA_VENTAS = os.path.join(dc.CARPETA_DATOS, "ventas.json")
FORZAR = os.environ.get("FORZAR_VENTAS", "").strip().lower() == "si"
VARIANTES = {"pro", "plus", "ultra", "max", "mini", "xl", "fe", "lite", "se", "fold", "flip", "air", "neo", "gt", "turbo", "prime", "active", "classic", "ultimate", "smart"}


def tokens(t):
    return [x for x in dc.slugify(t).split("-") if x]


def emparejar(nombre, registro, categoria):
    """Producto tuyo (clave del registro) que corresponde al nombre del ranking: todas sus palabras aparecen y el nombre
    del ranking no añade variantes (Pro, XL, Ultra...). Gana el más específico."""
    tn = set(tokens(nombre))
    mejor, largo = None, 0
    for clave, r in registro.items():
        if not isinstance(r, dict) or not r.get("post_id") or str(r.get("categoria", "")).lower() != categoria:
            continue
        tr = tokens(f"{r.get('marca', '')} {r.get('modelo', '')}")
        if not tr or not all(x in tn for x in tr):
            continue
        extra = [x for x in tn if x not in tr]
        if any(x in VARIANTES for x in extra):
            continue
        if len(tr) > largo:
            mejor, largo = clave, len(tr)
    return mejor



MARCAS_FIABLES = {"samsung", "apple", "iphone", "ipad", "xiaomi", "redmi", "poco", "honor", "huawei", "oppo", "realme", "motorola", "google", "pixel", "oneplus",
                  "nothing", "vivo", "tcl", "lenovo", "asus", "sony", "nokia", "hmd", "zte", "amazfit", "garmin", "fitbit", "withings", "blackview", "ulefone",
                  "doogee", "cubot", "oukitel", "teclast", "alldocube", "boox", "redmagic", "amazon", "polar", "suunto", "coros", "mibro", "ticwatch", "fossil"}


def anadir_deseados(cat, nombres):
    """Los más vendidos que NO tienes aún se apuntan en data/modelos_deseados.txt: el robot los irá creando (3 por ejecución),
    y así el Top de «más vendidos» se va completando solo."""
    ruta = os.path.join(dc.CARPETA_DATOS, "modelos_deseados.txt")
    try:
        actual = open(ruta, encoding="utf-8").read()
    except OSError:
        actual = ""
    conocido = " ".join(dc.slugify(l) for l in actual.splitlines())
    nuevas = []
    for n in nombres:
        n = re.sub(r"\s+", " ", n).strip()
        n = re.sub(r"\b\d+\s?(GB|TB)\b|\(.*?\)|\b[45]G\b|\bLTE\b|\bWi-?Fi\b", "", n, flags=re.I)   # sin memoria, red ni paréntesis
        n = re.sub(r"\s+", " ", n).strip()
        n = re.sub(r"\b\d+\s?\+(?=\s|$)|\b(Inch|Pulgadas)\b", "", n, flags=re.I)   # «4+128», «11 Inch»: configuraciones, no el nombre del modelo
        n = re.sub(r"\s+", " ", n).strip()
        if len(n.split()) < 2 or not re.search(r"\d", n) or dc.slugify(n) in conocido or len(nuevas) >= 8:
            continue
        if n.split()[0].lower() not in MARCAS_FIABLES:
            continue   # marcas desconocidas o genéricas: no se crean entradas
        nuevas.append(n)
        conocido += " " + dc.slugify(n)
    if nuevas:
        with open(ruta, "a", encoding="utf-8") as fh:
            if actual and not actual.endswith("\n"):
                fh.write("\n")
            fh.write(f"# --- más vendidos detectados el {date.today():%d/%m/%Y} ---\n" + "".join(f"{cat} | {n} |\n" for n in nuevas))
        print(f"   ➕ {len(nuevas)} modelos del ranking que aún no tienes se han apuntado en modelos_deseados.txt.")

DOMINIOS_ES = ["amazon.es", "pccomponentes.com", "mediamarkt.es", "elcorteingles.es", "fnac.es", "idealo.es", "xataka.com", "xatakamovil.com",
               "andro4all.com", "adslzone.net", "androidayuda.com", "movilzona.es", "hardzone.es", "geeknetic.es", "kimovil.com", "elespanol.com",
               "20minutos.es", "elpais.com", "as.com", "computerhoy.com", "muycomputer.com", "tecnologia.elpais.com", "profesionalreview.com",
               "smartwatches.es", "tabletzona.es", "mundomovil.es", "reviews.com.es"]
RUTA_MANUAL = os.path.join(os.path.dirname(dc.RUTA_PUBLICADOS), "ventas_manual.txt")


def leer_manual(cat):
    """data/ventas_manual.txt: líneas «categoria | Marca Modelo» en orden de más a menos vendido. Si hay líneas de esta categoría, mandan sobre la búsqueda."""
    if not os.path.exists(RUTA_MANUAL):
        return []
    out = []
    for linea in open(RUTA_MANUAL, encoding="utf-8"):
        if linea.strip().startswith("#") or "|" not in linea:
            continue
        c, n = [x.strip() for x in linea.split("|")[:2]]
        if c.lower() == cat and n:
            out.append(n)
    return out


def pedir_ranking(descripcion, contexto):
    hoy = date.today().strftime("%d/%m/%Y")
    prompt = f"""Hoy es {hoy}. Tienes TEXTO ENCONTRADO EN INTERNET sobre los {descripcion} MÁS VENDIDOS en España (Amazon.es u otras fuentes).
Usa EXCLUSIVAMENTE ese texto; no uses nada de memoria. Copia el orden de ventas que aparezca. Si el texto no contiene una lista ordenada de más
vendidos (por ventas, no por «mejores» ni «recomendados»), devuelve la lista vacía.

Responde ÚNICAMENTE con JSON: {{"fuente": "nombre de la fuente principal", "url": "...", "fecha": "AAAA-MM-DD o vacío si no consta",
"ranking": [{{"pos": 1, "nombre": "Marca Modelo"}}]}}   (máximo 25 puestos, sin marcas genéricas, ordenados del más vendido al menos).

TEXTO ENCONTRADO:
{contexto}"""
    for modelo in dc.MODELOS:
        try:
            print(f"   🤖 Leyendo el ranking con {modelo}...")
            r = dc.client.models.generate_content(model=modelo, contents=prompt,
                                                  config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.0, max_output_tokens=4096))
            d = dc.json_desde_texto(r.text)
            return d if isinstance(d, dict) else None
        except Exception as e:
            print(f"   ⚠️ Fallo con {modelo}: {type(e).__name__} -> {str(e)[:160]}")
    return None


def main():
    ventas = dc.cargar_json(RUTA_VENTAS, {})
    registro = dc.cargar_json(dc.RUTA_PUBLICADOS, {})
    estado = dc.cargar_json(dc.RUTA_ESTADO, {})
    hoy = date.today()
    pedidas = [c.strip().lower() for c in os.environ.get("VENTAS_CATEGORIAS", "").split(",") if c.strip()]
    cats = pedidas or [k for k, v in dc.categorias.cargar().items() if v.get("activa", True)]
    for cat in cats:
        cfg = dc.categorias.info(cat)
        previo = ventas.get(cat, {})
        try:
            ultima = date.fromisoformat(previo.get("actualizado", "2000-01-01"))
        except ValueError:
            ultima = date(2000, 1, 1)
        d = cfg["descripcion"]
        manual = leer_manual(cat)
        if manual:
            print(f"\n📈 [{cat}] Usando tu ranking manual (data/ventas_manual.txt): {len(manual)} puestos.")
            pos = {}
            for i, nombre in enumerate(manual, 1):
                clave = emparejar(nombre, registro, cat)
                if clave and clave not in pos:
                    pos[clave] = i
            print(f"   📋 coinciden con tus entradas: {len(pos)}.")
            anadir_deseados(cat, [n for n in manual if emparejar(n, registro, cat) is None])
            if pos:
                ventas[cat] = {"actualizado": hoy.isoformat(), "fuente": "Amazon.es (ranking manual)", "url": "", "fecha": hoy.isoformat(), "posiciones": pos}
                dc.guardar_json(RUTA_VENTAS, ventas)
                print(f"   ✅ [{cat}] guardado.")
            continue
        if not FORZAR and hoy - ultima < timedelta(days=6):
            print(f"⏭️ [{cat}] ranking de ventas actualizado el {ultima:%d/%m/%Y}: no toca todavía.")
            continue
        if sum(1 for r in registro.values() if isinstance(r, dict) and str(r.get("categoria", "")).lower() == cat and r.get("post_id")) < 3:
            print(f"⏭️ [{cat}] todavía hay muy pocas entradas.")
            continue
        d = cfg["descripcion"]
        print(f"\n📈 [{cat}] Buscando el ranking de más vendidos de {d}...")
        textos = []
        try:
            for q in (f"{d} más vendidos Amazon.es ranking {hoy.strftime('%B %Y')}", f"los {d} más vendidos en España {hoy.year} lista",
                      f"top ventas {d} España {hoy.year} Amazon más vendido", f"{d} best sellers Amazon España semana"):
                res = dc.buscar_tavily(q, estado, reciente="month", dominios=DOMINIOS_ES)
                if res:
                    print(f"   🌐 {len(res)} resultados: " + ", ".join(sorted({re.sub(r'^https?://(www\.)?', '', r.get('url', '')).split('/')[0] for r in res})))
                    textos.append(dc.construir_contexto(res))
        except dc.SinCupo as e:
            print(f"🛑 {e}")
            break
        dc.guardar_json(dc.RUTA_ESTADO, estado)
        if not textos:
            print(f"   ⚠️ [{cat}] sin resultados: se mantiene el ranking anterior.")
            continue
        r = pedir_ranking(d, "\n\n".join(textos)[:dc.MAX_CONTEXTO * 3])
        lista = (r or {}).get("ranking") or []
        try:   # solo rankings RECIENTES (último mes y medio): un ranking histórico no sirve
            f_r = date.fromisoformat(str((r or {}).get("fecha", ""))[:10])
            if (hoy - f_r).days > 45:
                print(f"   ⚠️ [{cat}] el ranking encontrado es del {f_r:%d/%m/%Y} (demasiado antiguo): se descarta.")
                lista = []
        except ValueError:
            pass
        pos = {}
        for it in lista:
            try:
                n, nombre = int(it.get("pos")), str(it.get("nombre", ""))
            except (TypeError, ValueError):
                continue
            clave = emparejar(nombre, registro, cat)
            if clave and clave not in pos:
                pos[clave] = n
        print(f"   📋 Ranking leído: {len(lista)} puestos; coinciden con tus entradas: {len(pos)}.")
        anadir_deseados(cat, [str(it.get("nombre", "")) for it in lista if emparejar(str(it.get("nombre", "")), registro, cat) is None])
        if len(pos) < 3:
            print(f"   ⚠️ [{cat}] muy pocas coincidencias con tus productos: se mantiene el ranking anterior.")
            continue
        ventas[cat] = {"actualizado": hoy.isoformat(), "fuente": (r or {}).get("fuente", "") or "listas de más vendidos", "url": (r or {}).get("url", ""),
                       "fecha": (r or {}).get("fecha", ""), "posiciones": pos}
        dc.guardar_json(RUTA_VENTAS, ventas)
        print(f"   ✅ [{cat}] guardado ({ventas[cat]['fuente']}).")


if __name__ == "__main__":
    main()
