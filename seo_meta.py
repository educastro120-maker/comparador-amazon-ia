"""
Título SEO, descripción y palabra clave para Rank Math de cada análisis (corto, sin el título largo de Amazon).
Se usa al publicar (auto_publisher.py) y en seo_entradas.py (entradas ya creadas).
"""
_TEMAS = {
    "smartphone": "pantalla, cámara, batería y precio",
    "smartwatch": "pantalla, batería, sensores y precio",
    "tablet": "pantalla, rendimiento, batería y precio",
}


def nombre_corto(marca, modelo):
    marca, modelo = str(marca or "").strip(), str(modelo or "").strip()
    if marca and modelo.lower().startswith(marca.lower()):
        return modelo
    return f"{marca} {modelo}".strip()


def seo_para(marca, modelo, categoria):
    nombre = nombre_corto(marca, modelo)
    titulo = f"{nombre}: análisis y opinión"
    if len(titulo) > 60:
        titulo = f"{nombre}: análisis"
    if len(titulo) > 60:
        titulo = nombre[:60]
    temas = _TEMAS.get(str(categoria or "").lower(), "características y precio")
    desc = f"Análisis del {nombre}: {temas}. Te contamos si merece la pena, sus pros y contras y qué alternativas tienes."
    if len(desc) > 158:
        desc = f"Análisis del {nombre}: {temas}. Te contamos si merece la pena y qué alternativas tienes."
    return {
        "rank_math_title": titulo,
        "rank_math_description": desc[:158],
        "rank_math_focus_keyword": nombre.lower(),
    }
