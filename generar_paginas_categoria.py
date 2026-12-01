"""
PÁGINAS DE CATEGORÍA (Smartwatches, Smartphones...)
===================================================
Para cada categoría de data/paginas_categoria.json crea/actualiza UNA página con dos bloques:
  1) Arriba: tus páginas Top PUBLICADAS de esa categoría, agrupadas ("Por precio", "Por uso y necesidad", "Los más vendidos", "Novedades"),
     en tarjetas grandes (usa la imagen destacada de cada página Top).
  2) Debajo: "Todos los análisis", una tarjeta por entrada publicada de la categoría. Se ven las primeras N y el resto
     queda dentro de un desplegable "Ver los X restantes" (HTML puro, sin JavaScript; Google lo lee entero).
  Un enlace "Ver todos los análisis ↓" salta al segundo bloque.
La página se crea como BORRADOR; cuando la publiques, el robot sigue actualizando su contenido (no cambia el estado).
Sin IA ni gasto de cuota. Asigna el icono de la categoría al enlace de esa página.
"""
import os, re, sys, html, json
import requests

import generar_rankings as gr
import etiquetado
import categorias
from generar_paginas_etiqueta import paginar, fila_de_post

WP, AUTH = gr.WP_URL, (gr.WP_USER, gr.WP_APP_PASSWORD)
RUTA_CFG = os.path.join(gr.CARPETA_DATOS, "paginas_categoria.json")
DISENO_CAT = "2"
MARCA = "<!-- tc-cat:{} -->"
ORDEN_GRUPOS = ["Por precio", "Por uso y necesidad", "Los más vendidos", "Novedades"]
esc = gr.esc

CFG_POR_DEFECTO = [
    {"categoria": "smartwatch", "titulo": "Smartwatches: los mejores Top y todos los análisis", "slug": "smartwatches-top-y-analisis",
     "intro": "Encuentra tu **smartwatch** ideal: empieza por nuestros **Top** (por precio, por uso y novedades) o consulta **todos los análisis** de relojes inteligentes y pulseras de actividad que hemos revisado.",
     "orden": "puntuacion", "visibles": 12},
    {"categoria": "smartphone", "titulo": "Smartphones: los mejores Top y todos los análisis", "slug": "smartphones-top-y-analisis",
     "intro": "Encuentra tu **smartphone** ideal: empieza por nuestros **Top** (por precio, por uso y novedades) o consulta **todos los análisis** de móviles que hemos revisado.",
     "orden": "puntuacion", "visibles": 12},
]


def cargar_cfg():
    try:
        with open(RUTA_CFG, encoding="utf-8") as fh:
            datos = [c for c in json.load(fh) if isinstance(c, dict) and c.get("categoria")]
            if datos:
                return datos
    except (OSError, json.JSONDecodeError):
        pass
    return CFG_POR_DEFECTO


def grupo_de(nombre, e):
    if e.get("grupo"):
        return e["grupo"]
    if e.get("novedad_meses") or "novedades" in nombre.lower():
        return "Novedades"
    if "vendidos" in nombre.lower():
        return "Los más vendidos"
    if e.get("tipo") == "precio":
        return "Por precio"
    return "Por uso y necesidad"


def leer_paginas():
    return paginar("pages", {"status": "publish,draft,pending,private,future", "context": "edit",
                             "_fields": "id,slug,status,title,link,featured_media"})


def tops_de(cat, paginas):
    """[(grupo, titulo, descripcion, pagina)] de las páginas Top publicadas de la categoría."""
    por_slug = {p["slug"]: p for p in paginas}
    por_titulo = {gr.slugify((p.get("title") or {}).get("raw", "")): p for p in paginas}
    por_id = {p["id"]: p for p in paginas}
    out, vistos = [], set()

    def anadir(grupo, desc, pagina):
        if not pagina or pagina["status"] != "publish" or pagina["id"] in vistos:
            return
        vistos.add(pagina["id"])
        out.append((grupo, html.unescape((pagina.get("title") or {}).get("raw", "")), desc, pagina))

    for e in etiquetado.cargar(con_paginas_extra=True):
        if e.get("categoria", "").lower() != cat or e.get("pagina") not in ("auto", "manual") or e.get("sin_categoria"):
            continue
        titulo = e.get("titulo_pagina") or e["nombre"]
        pagina = por_id.get(e.get("pagina_id")) or por_slug.get(gr.slugify(titulo)) or por_titulo.get(gr.slugify(titulo)) \
            or por_titulo.get(gr.slugify(e["nombre"]))
        anadir(grupo_de(e["nombre"], e), e.get("criterio", ""), pagina)
    for rk in gr.cargar_json(gr.RUTA_RANKINGS, []):
        if (rk.get("categoria") or "").lower() != cat:
            continue
        pagina = por_id.get(rk.get("pagina_id")) or por_slug.get(rk.get("slug", "")) or por_titulo.get(gr.slugify(rk.get("titulo", "")))
        anadir(grupo_de(rk.get("titulo", ""), rk), rk.get("lema") or rk.get("criterio", ""), pagina)
    return out


def medios_de(ids):
    medios, ids = {}, sorted({i for i in ids if i})
    for i in range(0, len(ids), 50):
        r = requests.get(f"{WP}/wp-json/wp/v2/media", params={"include": ",".join(map(str, ids[i:i + 50])), "per_page": 100, "_fields": "id,source_url"},
                         auth=AUTH, timeout=30)
        if r.status_code == 200:
            medios.update({m["id"]: m.get("source_url", "") for m in r.json()})
    return medios


def tarjeta_top(titulo, desc, pagina, medios):
    """Tarjeta compacta. Los enlaces son inline (imagen y título por separado): un <a> que envuelve <div> lo rompe el editor de WordPress."""
    img = medios.get(pagina.get("featured_media"), "")
    href = esc(pagina["link"])
    imagen = (f'<a href="{href}" style="display:block;line-height:0;"><img src="{esc(img)}" alt="{esc(titulo)}" loading="lazy" '
              f'style="width:100%;height:92px;object-fit:cover;border-radius:7px 7px 0 0;display:block;margin:0;"></a>'
              if img else f'<a href="{href}" style="display:block;height:92px;background:linear-gradient(135deg,#0f172a,#334155);border-radius:7px 7px 0 0;"></a>')
    texto = gr.recortar_frase(desc, 95) if desc else ""
    desc_h = f'<p style="margin:0;font-size:.78em;color:#475569;line-height:1.35;">{esc(texto)}</p>' if texto else ""
    return (f'<div style="border:1px solid #e2e8f0;border-radius:8px;background:#fff;overflow:hidden;display:flex;flex-direction:column;">{imagen}'
            f'<div style="padding:8px 10px 10px;display:flex;flex-direction:column;gap:4px;flex:1;">'
            f'<a href="{href}" style="font-weight:700;font-size:.88em;line-height:1.25;color:#0f172a;text-decoration:none;">{esc(titulo)}</a>{desc_h}'
            f'<a href="{href}" style="margin-top:auto;font-weight:700;color:#0284c7;font-size:.78em;text-decoration:none;">Ver el Top →</a></div></div>')


def tarjeta_analisis(f):
    href = esc(f["analisis"])
    img = (f'<a href="{href}" style="display:block;text-align:center;line-height:0;"><img src="{esc(f["imagen"])}" alt="{esc(f["nombre"])}" loading="lazy" '
           f'referrerpolicy="no-referrer" style="height:84px;max-width:100%;object-fit:contain;margin:0 auto;display:inline-block;"></a>') if f.get("imagen") else ""
    precio = (f'<span style="font-size:.78em;color:#b12704;font-weight:700;">{esc(f["precio"])}</span>') if f.get("precio") else ""
    return (f'<div style="border:1px solid #e2e8f0;border-radius:8px;padding:8px 10px;background:#fff;display:flex;flex-direction:column;gap:4px;">{img}'
            f'<a href="{href}" style="font-weight:700;font-size:.82em;line-height:1.25;color:#0f172a;text-decoration:none;">{esc(f["nombre"])}</a>'
            f'<div style="margin-top:auto;display:flex;justify-content:space-between;align-items:baseline;gap:6px;">{precio}'
            f'<a href="{href}" style="font-weight:700;color:#0284c7;font-size:.76em;text-decoration:none;white-space:nowrap;">Análisis →</a></div></div>')


def construir(c, tops, analisis, medios, nombre_cat):
    slug = c.get("slug") or gr.slugify(c["titulo"])
    grid_top = "display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px;"
    grid_an = "display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:10px;"
    h = [MARCA.format(slug) + f"<!-- tc-cat-diseno:{DISENO_CAT} -->",
         '<div style="max-width:1100px;margin:0 auto;font-family:system-ui,-apple-system,sans-serif;color:#1e293b;">',
         f'<p style="font-size:1em;line-height:1.6;margin:0 0 8px;">{gr.negritas(c.get("intro", ""))}</p>',
         f'<p style="margin:0 0 6px;"><a href="#todos" style="font-weight:bold;font-size:.9em;">Ver todos los análisis de {esc(nombre_cat.lower())} ↓</a></p>']
    grupos = {}
    for grupo, titulo, desc, pagina in tops:
        grupos.setdefault(grupo, []).append((titulo, desc, pagina))
    for grupo in ORDEN_GRUPOS + sorted(g for g in grupos if g not in ORDEN_GRUPOS):
        if grupo not in grupos:
            continue
        h.append(f'<h2 style="margin:22px 0 10px;font-size:1.2em;">{esc(grupo)}</h2><div style="{grid_top}">')
        h += [tarjeta_top(t, d, p, medios) for t, d, p in sorted(grupos[grupo], key=lambda x: x[0].lower())]
        h.append("</div>")
    if not tops:
        h.append('<p style="color:#64748b;">Estamos preparando nuestros Top de esta categoría. Mientras tanto, consulta todos los análisis más abajo.</p>')
    visibles = int(c.get("visibles") or 12)
    h.append(f'<h2 id="todos" style="margin:28px 0 10px;font-size:1.2em;">Todos los análisis de {esc(nombre_cat.lower())}</h2>')
    h.append(f'<div style="{grid_an}">' + "".join(tarjeta_analisis(f) for f in analisis[:visibles]) + "</div>")
    if len(analisis) > visibles:
        resto = analisis[visibles:]
        h.append(f'<details style="margin-top:10px;"><summary style="cursor:pointer;font-weight:bold;padding:6px 0;color:#0284c7;font-size:.9em;">'
                 f'Ver los {len(resto)} análisis restantes</summary><div style="{grid_an}margin-top:8px;">'
                 + "".join(tarjeta_analisis(f) for f in resto) + "</div></details>")
    h.append("</div>")
    return "".join(h)


def main():
    cfgs = cargar_cfg()
    paginas = leer_paginas()
    cats_wp = paginar("categories", {"_fields": "id,name"})
    posts = paginar("posts", {"status": "publish", "context": "edit", "_fields": "id,title,status,categories,link,content,featured_media,date"})
    if paginas is None or cats_wp is None or posts is None:
        print("🛑 No se pudo leer WordPress: no se toca nada.")
        return 1
    registro = gr.cargar_json(gr.RUTA_PUBLICADOS, {})
    por_post = {r["post_id"]: r for r in registro.values() if isinstance(r, dict) and r.get("post_id")}
    errores = 0
    for c in cfgs:
        cat = c["categoria"].lower()
        nombre_cat = categorias.nombre_wp(cat)
        ids_cat = {x["id"] for x in cats_wp if html.unescape(x["name"]).strip().lower() in (nombre_cat.lower(), cat)
                   or cat in html.unescape(x["name"]).lower()}
        mias = [p for p in posts if set(p.get("categories", [])) & ids_cat]
        tops = tops_de(cat, paginas)
        medios = medios_de([p["featured_media"] for _, _, _, p in tops] + [p.get("featured_media") for p in mias])
        filas = []
        for p in mias:
            f = fila_de_post(p, por_post.get(p["id"]), medios)
            f["fecha"] = p.get("date", "")
            filas.append(f)
        if c.get("orden") == "fecha":
            filas.sort(key=lambda f: f["fecha"], reverse=True)
        else:
            filas.sort(key=lambda f: (-f["puntos"], f["nombre"]))
        contenido = construir(c, tops, filas, medios, nombre_cat)
        slug = c.get("slug") or gr.slugify(c["titulo"])
        existente = next((p for p in paginas if p["id"] == c.get("pagina_id")), None) or next((p for p in paginas if p["slug"] == slug), None)
        if existente:
            r0 = requests.get(f"{WP}/wp-json/wp/v2/pages/{existente['id']}", params={"context": "edit", "_fields": "content"}, auth=AUTH, timeout=30)
            previo = (r0.json().get("content") or {}).get("raw", "") if r0.status_code == 200 else ""
            if MARCA.format(slug) not in previo:
                if not c.get("pagina_id"):
                    print(f"⏭️ {c['titulo']}: ya existe una página tuya con ese slug (ID {existente['id']}). No se toca. "
                          f"Si quieres que la rehaga el robot, pon \"pagina_id\": {existente['id']} en data/paginas_categoria.json.")
                    continue
                os.makedirs(gr.CARPETA_COPIAS_PAG, exist_ok=True)
                ruta = os.path.join(gr.CARPETA_COPIAS_PAG, f"{existente['id']}.html")
                if not os.path.exists(ruta):
                    with open(ruta, "w", encoding="utf-8") as fh:
                        fh.write(previo)
            r = requests.post(f"{WP}/wp-json/wp/v2/pages/{existente['id']}", json={"content": contenido}, auth=AUTH, timeout=60)
            ok, accion, estado, link = r.status_code == 200, "actualizada", existente["status"], existente.get("link", "")
        else:
            r = requests.post(f"{WP}/wp-json/wp/v2/pages", json={"title": c["titulo"], "content": contenido, "status": "draft", "slug": slug}, auth=AUTH, timeout=60)
            ok, accion, estado, link = r.status_code == 201, "creada", "draft", (r.json().get("link", "") if r.status_code == 201 else "")
        if not ok:
            print(f"❌ {c['titulo']}: WordPress respondió {r.status_code}: {r.text[:200]}")
            errores += 1
            continue
        print(f"✅ {c['titulo']}: página {accion} ({estado}); {len(tops)} Top y {len(filas)} análisis. {link}")
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
