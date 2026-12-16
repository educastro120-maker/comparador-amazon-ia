"""
DIAGNÓSTICO DE FICHAS (solo lee, no cambia nada)
================================================
Lista las entradas (borrador o publicadas) de una categoría y enseña, de cada una, qué cifras detecta el robot en su ficha
(si es 4G/5G/SIM, lápiz, pulgadas, batería...), las líneas de la ficha sobre conectividad y las etiquetas que tiene.
Variables: DIAG_CATEGORIA (por defecto tablet). Usa WP_URL, WP_USER, WP_APP_PASSWORD.
"""
import os, re, html, sys, requests
import fichas

WP = os.environ.get("WP_URL", "").rstrip("/")
AUTH = (os.environ.get("WP_USER", "").strip(), os.environ.get("WP_APP_PASSWORD", "").strip())
CAT = (os.environ.get("DIAG_CATEGORIA", "") or "tablet").strip().lower()


def main():
    registro = {}
    try:
        import json
        reg = json.load(open(os.path.join(os.environ.get("CARPETA_DATOS", "data"), "publicados.json"), encoding="utf-8"))
        registro = {r["post_id"]: r for r in reg.values() if isinstance(r, dict) and r.get("post_id")}
    except (OSError, ValueError):
        pass
    tags = {t["id"]: html.unescape(t["name"]) for t in requests.get(f"{WP}/wp-json/wp/v2/tags", params={"per_page": 100}, auth=AUTH, timeout=60).json()}
    n, total = 0, 0
    while n < 20:
        n += 1
        r = requests.get(f"{WP}/wp-json/wp/v2/posts", params={"per_page": 100, "page": n, "context": "edit", "status": "publish,draft,pending,private",
                         "_fields": "id,title,status,content,tags"}, auth=AUTH, timeout=60)
        if r.status_code != 200:
            break
        for p in r.json():
            reg_p = registro.get(p["id"])
            if not reg_p or str(reg_p.get("categoria", "")).lower() != CAT:
                continue
            total += 1
            c = (p.get("content") or {}).get("raw", "")
            m = fichas.extraer(c, reg_p.get("precio", ""))
            t = fichas.texto(c)
            con = [l.strip()[:140] for l in t.split("\n") if re.search(r"4G|5G|LTE|SIM|Conectividad|Redes|Wi-?Fi", l, re.I)][:4]
            print(f"\n• {reg_p.get('marca', '')} {reg_p.get('modelo', '')} (entrada {p['id']}, {p['status']})")
            print(f"   SIM/4G/5G detectado: {'SÍ' if m.get('sim') else 'no'} | lápiz: {'sí' if m.get('lapiz') else 'no'} | pulg: {m.get('pulg', '?')} | mAh: {m.get('mah', '?')} | puntos: {m.get('puntos', '?')}")
            print(f"   Etiquetas: {', '.join(tags.get(i, str(i)) for i in p.get('tags', [])) or '(ninguna)'}")
            if not m.get("pulg"):
                pan = [l.strip()[:140] for l in t.split("\n") if re.search(r"pulgadas|\"|Tama[ñn]o|Pantalla", l, re.I)][:3]
                con += ["(sin pulgadas) " + x for x in pan]
            for l in con:
                print(f"   ficha → {l}")
        if len(r.json()) < 100:
            break
    print(f"\nTotal de entradas de {CAT}: {total}")


if __name__ == "__main__":
    main()
