"""
PONER TÍTULO SEO, DESCRIPCIÓN Y PALABRA CLAVE (Rank Math) EN LAS ENTRADAS YA CREADAS
====================================================================================
Lee data/publicados.json y, para cada entrada del robot, rellena los campos de Rank Math SOLO si están vacíos
(nunca pisa un título o descripción que hayas escrito tú).
Variables: SEO_MODO = prueba (por defecto, no toca nada) | si ;  LOTE = número o todas ;  IDS = IDs de entrada separados por coma
Necesita el snippet rankmath_meta_snippet.php.txt en WordPress (Code Snippets).
"""
import os, sys, json, time
import requests
import seo_meta

WP_URL = os.environ.get("WP_URL", "").rstrip("/")
AUTH = (os.environ.get("WP_USER", "").strip(), os.environ.get("WP_APP_PASSWORD", "").strip())
MODO = os.environ.get("SEO_MODO", "prueba").strip().lower()
LOTE = os.environ.get("LOTE", "20").strip().lower()
IDS = {int(x) for x in os.environ.get("IDS", "").replace(" ", "").split(",") if x.isdigit()}


def main():
    try:
        reg = json.load(open(os.path.join("data", "publicados.json"), encoding="utf-8"))
    except (OSError, ValueError):
        print("❌ No se pudo leer data/publicados.json")
        sys.exit(1)
    cand = [v for v in reg.values() if isinstance(v, dict) and v.get("post_id") and (not IDS or int(v["post_id"]) in IDS)]
    limite = len(cand) if LOTE in ("todas", "todos", "") else int(LOTE) if LOTE.isdigit() else 20
    hechas = cambiadas = sin_soporte = 0
    print(f"🔧 Modo {'REAL' if MODO == 'si' else 'PRUEBA (no se cambia nada)'} | candidatas: {len(cand)} | lote: {limite}")
    for v in cand:
        if hechas >= limite:
            break
        pid = int(v["post_id"])
        try:
            r = requests.get(f"{WP_URL}/wp-json/wp/v2/posts/{pid}", params={"context": "edit", "_fields": "id,status,meta"}, auth=AUTH, timeout=30)
        except requests.RequestException as e:
            print(f"❌ Sin conexión con WordPress: {str(e)[:120]}")
            break
        if r.status_code == 404:
            continue
        if r.status_code != 200:
            print(f"   ⚠️ Entrada {pid}: error {r.status_code}")
            continue
        meta = r.json().get("meta") or {}
        if "rank_math_title" not in meta:
            sin_soporte += 1
            if sin_soporte == 1:
                print("   ⚠️ WordPress no expone los campos de Rank Math: falta instalar el snippet rankmath_meta_snippet.php.txt.")
            if sin_soporte >= 3:
                print("🛑 Se detiene: instala el snippet y repite.")
                break
            continue
        hechas += 1
        nuevo = seo_meta.seo_para(v.get("marca"), v.get("modelo"), v.get("categoria"))
        falta = {k: val for k, val in nuevo.items() if not str(meta.get(k, "")).strip()}
        if not falta:
            continue
        print(f"   ✏️ {pid} {v.get('marca')} {v.get('modelo')}: " + " | ".join(f"{k.split('_')[-1]}: {val[:60]}" for k, val in falta.items()))
        if MODO == "si":
            u = requests.post(f"{WP_URL}/wp-json/wp/v2/posts/{pid}", json={"meta": falta}, auth=AUTH, timeout=30)
            if u.status_code not in (200, 201):
                print(f"      ❌ no se pudo guardar ({u.status_code})")
                continue
            time.sleep(0.5)
        cambiadas += 1
    print(f"\n📊 Revisadas: {hechas} | con SEO {'aplicado' if MODO == 'si' else 'por aplicar'}: {cambiadas}")


if __name__ == "__main__":
    main()
