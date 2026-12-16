"""
IMÁGENES AUTOMÁTICAS DESDE LA BIBLIOTECA DE MEDIOS
==================================================
Busca en la biblioteca de medios de WordPress la foto de un modelo por el NOMBRE del archivo (o su título).
Cómo nombrar las fotos al subirlas (en cualquier carpeta): marca-modelo.jpg, por ejemplo
    xiaomi-redmi-watch-6-active.jpg      samsung-galaxy-s26-ultra.png      iphone-17-pro.jpg
Regla: el archivo debe contener TODAS las palabras del modelo. Si hay varios, gana el que tenga menos palabras de más
(así «Watch 6» no se queda con «Watch 6 Active» si existe «Watch 6» a secas).
"""
import re
import unicodedata
import requests


VARIANTES = {"pro", "plus", "ultra", "max", "lite", "mini", "fe", "se", "xl", "fold", "flip", "air", "neo", "gt", "turbo", "classic", "active", "prime", "ultimate", "smart"}


def slugify(t):
    t = unicodedata.normalize("NFKD", str(t).lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


ALIAS_MARCA = {"xiaomi": {"redmi", "poco", "mi"}, "redmi": {"xiaomi"}, "poco": {"xiaomi"}, "apple": {"iphone", "ipad", "macbook"},
               "google": {"pixel"}, "samsung": {"galaxy"}, "huawei": {"matepad", "mate"}, "honor": {"magic"}, "lenovo": {"legion", "thinktab"},
               "amazon": {"fire"}, "tcl": {"nxtpaper"}, "oneplus": {"oplus"}}


def elegir(medios, marca, modelo):
    """medios: lista de dicts de la API (slug, title, source_url, id). Devuelve el mejor o None."""
    pal_modelo = [p for p in slugify(modelo).split("-") if p]
    pal_marca = [p for p in slugify(marca).split("-") if p]
    if not pal_modelo:
        return None
    mejor, mejor_extra = None, None
    for med in medios:
        slug = slugify(med.get("slug", ""))
        texto = set(slug.split("-")) | set(slugify((med.get("title") or {}).get("rendered", "")).split("-"))
        if not all(p in texto for p in pal_modelo):
            continue
        # la MARCA también debe aparecer (o ir ya dentro del modelo): «Realme-Pad-2» no vale para «OPPO Pad 2»
        permitidos = set(pal_marca)
        for pm in pal_marca:
            permitidos |= ALIAS_MARCA.get(pm, set())
        if pal_marca and not (set(pal_modelo) & permitidos) and not (texto & permitidos):
            continue
        tokens = [t for t in slug.split("-") if t and not t.isdigit() or t in pal_modelo]
        extra = len([t for t in tokens if t not in pal_modelo and t not in pal_marca])
        if extra > 3:
            continue
        if any(t in VARIANTES and t not in pal_modelo for t in slug.split("-")):
            continue   # el archivo es de otra variante (Pro, XL, Lite...) que el modelo pedido
        if mejor_extra is None or extra < mejor_extra:
            mejor, mejor_extra = med, extra
    return mejor


_cache = {}


def buscar(wp, auth, marca, modelo):
    """Devuelve (id, url) de la imagen de la biblioteca, o (None, '')."""
    clave = f"{marca}|{modelo}"
    if clave in _cache:
        return _cache[clave]
    res = (None, "")
    try:
        for q in (f"{marca} {modelo}", modelo):
            r = requests.get(f"{wp}/wp-json/wp/v2/media", params={"search": q, "per_page": 30, "media_type": "image",
                                                                  "_fields": "id,slug,source_url,title"}, auth=auth, timeout=30)
            if r.status_code != 200:
                continue
            m = elegir(r.json(), marca, modelo)
            if m:
                res = (m["id"], m.get("source_url", ""))
                break
    except (requests.RequestException, ValueError):
        pass
    _cache[clave] = res
    return res
