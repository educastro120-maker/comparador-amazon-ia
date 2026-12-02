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
DISENO_CAT = "4"
MARCA = "<!-- tc-cat:{} -->"
ORDEN_GRUPOS = ["Por precio", "Por uso y necesidad", "Los más vendidos", "Novedades"]
esc = gr.esc

CFG_POR_DEFECTO = [
    {"categoria": "smartwatch", "titulo": "Smartwatches: los mejores Top y todos los análisis", "slug": "smartwatches-top-y-analisis",
     "intro": "**{analisis} smartwatches analizados** y **{tops} rankings** para que no falles. Del más económico al más premium, comparamos batería, GPS, salud y precio para que encuentres el **mejor smartwatch para ti** sin perder horas buscando.",
     "orden": "puntuacion", "visibles": 15},
    {"categoria": "smartphone", "titulo": "Smartphones: los mejores Top y todos los análisis", "slug": "smartphones-top-y-analisis",
     "intro": "**{analisis} móviles analizados** y **{tops} rankings** sin rodeos. Cámara, batería, rendimiento y precio frente a frente para que encuentres el **mejor smartphone para ti**, tanto si buscas un gama alta como una ganga por menos de 200 €.",
     "orden": "puntuacion", "visibles": 15},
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
                             "_fields": "id,slug,status,title,link,featured_media,content"})


def descripcion_top(e, titulo, nombre_cat, grupo):
    """Una descripción corta SIEMPRE: la del Top si la hay y es breve; si no, una derivada del tipo de etiqueta o del título."""
    cat_l = nombre_cat.lower()
    d = (e.get("lema") or e.get("criterio") or "").strip()
    if e.get("tipo") == "precio":
        mn, mx = gr.a_numero(e.get("min")) or 0, (gr.a_numero(e.get("max")) if str(e.get("max", "")).strip() else None)
        if mx and not mn:
            return f"Los mejores {cat_l} por menos de {mx:g} €."
        if mx:
            return f"Los mejores {cat_l} entre {mn:g} y {mx:g} €."
        return f"Los mejores {cat_l} por más de {mn:g} €."
    if grupo == "Novedades":
        return f"Los últimos {cat_l} lanzados, del más nuevo al más antiguo."
    if d and not d.lower().startswith("orden editorial") and len(d) <= 140:
        return d
    if e.get("intro"):
        return gr.recortar_frase(re.sub(r"\*\*", "", e["intro"]), 110)
    limpio = re.sub(r"\s*\(\d{4}\)\s*$", "", re.sub(r"^\s*(El\s+mejor|Top)\s*\d*\s*", "", titulo, flags=re.I)).strip()
    return f"Nuestra selección de {limpio[0].lower() + limpio[1:]}." if limpio else f"Nuestra selección de {cat_l}."


def tops_de(cat, paginas, nombre_cat=""):
    """[(grupo, titulo, descripcion, pagina)] de las páginas Top publicadas de la categoría."""
    por_slug = {p["slug"]: p for p in paginas}
    por_titulo = {gr.slugify((p.get("title") or {}).get("raw", "")): p for p in paginas}
    por_id = {p["id"]: p for p in paginas}
    out, vistos = [], set()

    def anadir(grupo, e, pagina):
        if not pagina or pagina["status"] != "publish" or pagina["id"] in vistos:
            return
        vistos.add(pagina["id"])
        titulo = html.unescape((pagina.get("title") or {}).get("raw", ""))
        out.append((grupo, titulo, descripcion_top(e, titulo, nombre_cat or cat, grupo), pagina))

    for e in etiquetado.cargar(con_paginas_extra=True):
        if e.get("categoria", "").lower() != cat or e.get("pagina") not in ("auto", "manual") or e.get("sin_categoria"):
            continue
        titulo = e.get("titulo_pagina") or e["nombre"]
        pagina = por_id.get(e.get("pagina_id")) or por_slug.get(gr.slugify(titulo)) or por_titulo.get(gr.slugify(titulo)) \
            or por_titulo.get(gr.slugify(e["nombre"]))
        anadir(grupo_de(e["nombre"], e), e, pagina)
    for rk in gr.cargar_json(gr.RUTA_RANKINGS, []):
        if (rk.get("categoria") or "").lower() != cat:
            continue
        pagina = por_id.get(rk.get("pagina_id")) or por_slug.get(rk.get("slug", "")) or por_titulo.get(gr.slugify(rk.get("titulo", "")))
        anadir(grupo_de(rk.get("titulo", ""), rk), rk, pagina)
    return out


def medios_de(ids):
    medios, ids = {}, sorted({i for i in ids if i})
    for i in range(0, len(ids), 50):
        r = requests.get(f"{WP}/wp-json/wp/v2/media", params={"include": ",".join(map(str, ids[i:i + 50])), "per_page": 100, "_fields": "id,source_url"},
                         auth=AUTH, timeout=30)
        if r.status_code == 200:
            medios.update({m["id"]: m.get("source_url", "") for m in r.json()})
    return medios


ASPECTO_TOP = "3/2"   # proporción de la imagen de las tarjetas de los Top (ancho/alto). Más alta = imagen más grande: 1/1 es cuadrada, 3/2 la más baja
ESTILO = (
    "<style>"
    ".tcc-g{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;margin:0;}"
    "@media(max-width:900px){.tcc-g{grid-template-columns:repeat(3,minmax(0,1fr));}}"
    "@media(max-width:560px){.tcc-g{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;}}"
    ".tcc-c,.tcc-c *{box-sizing:border-box;}"
    ".tcc-c br,.tcc-c p:empty{display:none!important;}"
    ".tcc-c a,.tcc-c p,.tcc-c div,.tcc-c span{margin:0!important;border:0!important;letter-spacing:normal!important;text-indent:0!important;float:none!important;}"
    ".tcc-c a,.tcc-c p,.tcc-c span{padding:0!important;}"
    ".tcc-c{position:relative;border:1px solid #e2e8f0;border-radius:10px;background:#fff;overflow:hidden;display:flex;flex-direction:column;"
    "transition:box-shadow .2s ease,transform .2s ease,border-color .2s ease;}"
    ".tcc-c:hover{box-shadow:0 8px 20px rgba(15,23,42,.16);transform:translateY(-3px);border-color:#94a3b8;}"
    ".tcc-c .tcc-i{display:block!important;overflow:hidden;line-height:0!important;aspect-ratio:3/2;background:#f1f5f9;line-height:0;}"
    ".tcc-i img{width:100%!important;height:100%!important;object-fit:cover;display:block;margin:0!important;transition:transform .35s ease;}"
    ".tcc-top .tcc-i{aspect-ratio:" + ASPECTO_TOP + ";}"
    ".tcc-p .tcc-i img{object-fit:contain;padding:8px;box-sizing:border-box;}"
    ".tcc-c:hover .tcc-i img{transform:scale(1.08);}"
    ".tcc-c .tcc-b{padding:7px 10px 9px!important;display:flex;flex-direction:column;gap:0;flex:1;}"
    ".tcc-c .tcc-t{display:-webkit-box;margin:0!important;padding:0!important;font-weight:700;font-size:1em!important;line-height:1.22!important;color:#0f172a!important;text-decoration:none!important;"
    "-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;}"
    ".tcc-c .tcc-d{margin:3px 0 0!important;padding:0!important;font-size:.78em!important;line-height:1.3!important;color:#475569;"
    "display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden;}"
    ".tcc-c .tcc-f{margin-top:auto!important;padding-top:5px;display:flex;justify-content:space-between;align-items:baseline;gap:6px;}"
    ".tcc-l{font-weight:700;color:#0284c7!important;font-size:.76em;text-decoration:none!important;white-space:nowrap;}"
    ".tcc-x{font-size:.78em;font-weight:700;color:#b12704;}"
    ".tcc-c .tcc-n{position:absolute;top:6px!important;left:6px!important;background:rgba(15,23,42,.88);color:#fff;font-size:.6em;font-weight:700;letter-spacing:.05em;"
    "text-transform:uppercase;padding:2px 7px!important;border-radius:10px;line-height:1.4;z-index:1;}"
    ".tcc-h{margin:22px 0 10px!important;font-size:1.2em!important;}"
    ".tcc-hook{font-size:1.08em;line-height:1.55;margin:0 0 10px;}"
    "</style>"
)


def tarjeta_top(grupo, titulo, desc, pagina, medios):
    """Tarjeta compacta: imagen con etiqueta del nicho, título justo debajo, descripción de 2 líneas y enlace.
    Los enlaces son inline (imagen y título por separado): un <a> que envuelve <div> lo rompe el editor de WordPress."""
    img = medios.get(pagina.get("featured_media"), "") or gr.extraer_imagen((pagina.get("content") or {}).get("raw", ""))   # destacada; si no hay, la 1.ª imagen de la página
    href = esc(pagina["link"])
    titulo = re.sub(r"\s*\([^)]*\)\s*$", "", titulo) or titulo   # sin "(2026)" ni "(menos de 100€)" al final: la descripción ya lo dice
    imagen = (f'<a class="tcc-i" href="{href}"><img src="{esc(img)}" alt="{esc(titulo)}" loading="lazy"></a>' if img
              else f'<a class="tcc-i" href="{href}" style="background:linear-gradient(135deg,#0f172a,#334155);"></a>')
    return (f'<div class="tcc-c tcc-top"><span class="tcc-n">{esc(grupo)}</span>{imagen}<div class="tcc-b">'
            f'<a class="tcc-t" href="{href}">{esc(titulo)}</a><p class="tcc-d">{esc(desc)}</p>'
            f'<div class="tcc-f"><a class="tcc-l" href="{href}">Ver el Top →</a></div></div></div>')


def tarjeta_analisis(f):
    href = esc(f["analisis"])
    imagen = (f'<a class="tcc-i" href="{href}"><img src="{esc(f["imagen"])}" alt="{esc(f["nombre"])}" loading="lazy" referrerpolicy="no-referrer"></a>'
              if f.get("imagen") else f'<a class="tcc-i" href="{href}"></a>')
    desc = f.get("resumen") or f"Análisis completo de {f['nombre']}: características, precio y opinión."
    precio = f'<span class="tcc-x">{esc(f["precio"])}</span>' if f.get("precio") else "<span></span>"
    return (f'<div class="tcc-c tcc-p">{imagen}<div class="tcc-b"><a class="tcc-t" href="{href}">{esc(f["nombre"])}</a>'
            f'<p class="tcc-d">{esc(desc)}</p><div class="tcc-f">{precio}<a class="tcc-l" href="{href}">Análisis →</a></div></div></div>')


def construir(c, tops, analisis, medios, nombre_cat):
    slug = c.get("slug") or gr.slugify(c["titulo"])
    h = [MARCA.format(slug) + f"<!-- tc-cat-diseno:{DISENO_CAT} -->", ESTILO,
         '<div style="max-width:1100px;margin:0 auto;font-family:system-ui,-apple-system,sans-serif;color:#1e293b;">',
         f'<p class="tcc-hook">{gr.negritas(c.get("intro", "").replace("{analisis}", str(len(analisis))).replace("{tops}", str(len(tops))))}</p>',
         f'<p style="margin:0 0 6px;"><a href="#todos" style="font-weight:bold;font-size:.9em;">Ver todos los análisis de {esc(nombre_cat.lower())} ↓</a></p>']
    orden = {g: i for i, g in enumerate(ORDEN_GRUPOS)}
    tops = sorted(tops, key=lambda t: (orden.get(t[0], 99), t[0], t[1].lower()))
    if tops:
        h.append('<div class="tcc-g" style="margin-top:12px;">'
                 + "".join(tarjeta_top(g, t, d, p, medios) for g, t, d, p in tops) + "</div>")
    else:
        h.append('<p style="color:#64748b;">Estamos preparando nuestros Top de esta categoría. Mientras tanto, consulta todos los análisis más abajo.</p>')
    visibles = int(c.get("visibles") or 15)
    h.append(f'<h2 id="todos" class="tcc-h" style="margin-top:28px!important;">Todos los análisis de {esc(nombre_cat.lower())}</h2>')
    h.append('<div class="tcc-g">' + "".join(tarjeta_analisis(f) for f in analisis[:visibles]) + "</div>")
    if len(analisis) > visibles:
        resto = analisis[visibles:]
        h.append(f'<details style="margin-top:10px;"><summary style="cursor:pointer;font-weight:bold;padding:6px 0;color:#0284c7;font-size:.9em;">'
                 f'Ver los {len(resto)} análisis restantes</summary><div class="tcc-g" style="margin-top:8px;">'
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
        tops = tops_de(cat, paginas, nombre_cat)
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
