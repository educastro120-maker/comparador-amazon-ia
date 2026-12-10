"""
PONER IMÁGENES A LAS ENTRADAS QUE NO LA TIENEN
==============================================
Para cada entrada de análisis (publicada o en borrador) busca en la biblioteca de medios la foto del modelo
(por el nombre del archivo: marca-modelo.jpg) y:
  - la pone como IMAGEN DESTACADA si la entrada no tiene ninguna, y
  - la inserta centrada dentro del cuadro de la entrada, bajo el título, si el contenido aún no lleva ninguna imagen.
No toca entradas que ya tienen imagen destacada y/o imagen en el contenido (solo completa lo que falta).
Variables: MODO=prueba|si (por defecto prueba: solo muestra qué haría).  Usa WP_URL, WP_USER, WP_APP_PASSWORD.
"""
import os, re, html, sys, json
import requests
import imagenes_biblioteca as ib

WP = os.environ.get("WP_URL", "").rstrip("/")
AUTH = (os.environ.get("WP_USER", "").strip(), os.environ.get("WP_APP_PASSWORD", "").strip())
MODO = os.environ.get("MODO", "prueba").strip().lower()
CATEGORIAS_FILTRO = {c.strip().lower() for c in os.environ.get("CATEGORIAS", "").split(",") if c.strip()}


def entradas():
    out, n = [], 1
    while n <= 40:
        r = requests.get(f"{WP}/wp-json/wp/v2/posts", params={"per_page": 100, "page": n, "context": "edit",
                         "status": "publish,draft,pending,private,future", "_fields": "id,title,status,content,featured_media,meta,link"},
                         auth=AUTH, timeout=60)
        if r.status_code == 400 and n > 1:
            break
        if r.status_code != 200:
            print(f"❌ No se pudieron leer las entradas ({r.status_code}): {r.text[:200]}"); sys.exit(1)
        out += r.json()
        if len(r.json()) < 100:
            break
        n += 1
    return out


def registro_por_post():
    """{id de la entrada: (marca, modelo)} desde la memoria del robot (data/publicados.json): es el nombre limpio del modelo."""
    ruta = os.path.join(os.environ.get("CARPETA_DATOS", "data"), "publicados.json")
    try:
        with open(ruta, encoding="utf-8") as fh:
            reg = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {r["post_id"]: (r.get("marca", ""), r.get("modelo", "")) for r in reg.values()
            if isinstance(r, dict) and r.get("post_id") and r.get("marca") and r.get("modelo")}


REG = {}


def marca_modelo(p):
    if p.get("id") in REG:
        return REG[p["id"]]
    meta = p.get("meta") or {}
    if meta.get("top_marca") and meta.get("top_modelo"):
        return meta["top_marca"], meta["top_modelo"]
    t = re.sub(r"^\s*an[aá]lisis y opini[oó]n\s*:\s*", "", html.unescape((p.get("title") or {}).get("raw", "")), flags=re.I)
    t = re.split(r"\s[-–—|:]\s|\s*[,(]\s*", t)[0].split()
    return (t[0], " ".join(t[1:6])) if len(t) > 1 else ("", "")


def main():
    if not WP or not AUTH[0]:
        print("❌ Faltan WP_URL, WP_USER o WP_APP_PASSWORD."); sys.exit(1)
    REG.update(registro_por_post())
    print(f"🖼️ Modo {'REAL' if MODO == 'si' else 'PRUEBA (no se cambia nada)'}")
    pos = [p for p in entradas() if re.match(r"\s*an[aá]lisis y opini[oó]n", (p.get("title") or {}).get("raw", ""), re.I)]
    hechas = sin_foto = 0
    for p in pos:
        raw = (p.get("content") or {}).get("raw", "")
        tiene_dest, tiene_img = bool(p.get("featured_media")), "<img" in raw.lower()
        if tiene_dest and tiene_img:
            continue
        marca, modelo = marca_modelo(p)
        mid, url = ib.buscar(WP, AUTH, marca, modelo)
        if not mid:
            sin_foto += 1
            print(f"— {marca} {modelo}: sin foto en la biblioteca (nómbrala marca-modelo.jpg).")
            continue
        cambios = {}
        if not tiene_dest:
            cambios["featured_media"] = mid
        if not tiene_img:
            bloque = (f'<div style="text-align: center; margin-bottom: 20px;"><img src="{url}" alt="{html.escape(marca + " " + modelo)}" '
                      f'style="max-height: 280px; width: auto; object-fit: contain; border-radius: 8px;" /></div>')
            m = re.search(r"<div\b[^>]*border:\s*2px solid[^>]*>", raw)
            if m:
                cambios["content"] = raw[:m.end()] + bloque + raw[m.end():]
        if not cambios:
            continue
        print(f"{'✅' if MODO == 'si' else '👀'} {marca} {modelo} ({p['status']}): {', '.join(cambios)} → {url.rsplit('/', 1)[-1]}")
        if MODO == "si":
            r = requests.post(f"{WP}/wp-json/wp/v2/posts/{p['id']}", json=cambios, auth=AUTH, timeout=60)
            if r.status_code != 200:
                print(f"   ❌ WordPress respondió {r.status_code}: {r.text[:150]}")
                continue
        hechas += 1
    print(f"\nResumen: {hechas} entradas {'actualizadas' if MODO == 'si' else 'por actualizar'}, {sin_foto} sin foto en la biblioteca.")


if __name__ == "__main__":
    main()
