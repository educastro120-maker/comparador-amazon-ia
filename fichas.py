"""
DATOS OBJETIVOS DE LAS FICHAS + REGLAS DE ORDEN PARA LOS TOP
============================================================
Lee las cifras de la ficha técnica de cada entrada (batería, Hz, brillo, carga, RAM, cámara...) y ordena un Top por una
REGLA que tú escribes en data/etiquetas.json, sin IA y sin gastar cuota. Ejemplo de etiqueta:

  {"nombre": "Top 10 Smartphones con mejor batería", "categoria": "smartphone", "tipo": "criterio", "pagina": "auto",
   "regla": {"universo": "categoria",            # "categoria" = compiten TODAS las entradas de la categoría; "etiqueta" = solo las que llevan la etiqueta
             "pesos": {"mah": 1},                # qué cifras cuentan y cuánto (peso negativo = cuanto menos, mejor)
             "min": {"mah": 4500},               # filtros opcionales: valor mínimo
             "max": {"pulg": 6.3},               # filtros opcionales: valor máximo
             "mostrar": ["mah"]}}                # cifras que se enseñan bajo cada producto

Cifras disponibles: precio, puntos, dias, mah, hz, nits, pulg, carga, mp, ram, alm, peso, ip, upd (años de actualizaciones),
 sensor, apert, ois, ultra, zoom, frontal, video (cámara); modos, doble_banda, mapas, barometro, vo2, entreno, natacion, atm, brujula, ecg, irregular (deporte/salud);
 caidas, sos, audifonos, facil, golpes, estereo (accesibilidad); tele, nfc, gps, g5, llamadas, spo2, oled, lapiz, sim; y ventas (puesto en el ranking de más vendidos).
(Las sí/no valen 1 o 0.) Un producto al que le falta una cifra de la regla no entra en ese Top: nunca se inventa un dato.
Opciones: "ausentes": "peor" (si una cifra no consta en la ficha cuenta como la peor del grupo, en vez de excluir el producto; "requiere": [cifras
obligatorias]); "por_precio": 0.7 (la puntuación se divide por precio^0.7: calidad-precio).
Los PESOS son la importancia de cada característica: se normalizan entre 0 y 1 dentro del grupo y se suman multiplicados por su peso.
"""
import re
import html as _h


def texto(contenido):
    t = re.sub(r"(?i)</li>|</tr>|</p>|</div>|</td>|</h\d>|<br\s*/?>", "\n", contenido or "")
    t = re.sub(r"<[^>]+>", " ", t)
    return _h.unescape(t).replace("\xa0", " ")


def _num(s):
    s = str(s).strip()
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _linea(t, patron):
    for l in t.split("\n"):
        if re.search(patron, l, re.I):
            return l
    return ""


def _neg(l):
    return bool(re.search(r":\s*(no\b|sin\b|ausen|n/a)", l, re.I))



def _sim(t):
    """1 si la tablet/móvil admite red móvil (4G, 5G, LTE, ranura SIM o eSIM) según su ficha o su título; 0 si es solo Wi-Fi."""
    ficha = re.split(r"Lo Mejor|Pros\b", t, maxsplit=1)[0]
    si = re.compile(r"\b(4G|5G|LTE)\b|nano.?SIM|dual.?SIM|ranura(?: para)? (?:tarjeta )?SIM|\beSIM\b|\bSIM\b", re.I)
    no = re.compile(r"(solo|sólo|únicamente)\s+Wi-?Fi|Wi-?Fi\s+(only|solo)|(sin|no (?:incluye|tiene|dispone|admite|soporta)|ausencia de)\s+(?:conectividad m[oó]vil|4G|5G|LTE|SIM|eSIM|ranura)|(4G|5G|LTE|SIM|eSIM)\s*:\s*(no\b|sin\b|n/a|ausen)|conectividad m[oó]vil\s*:\s*(no\b|sin\b|n/a|ninguna)", re.I)
    opc = re.compile(r"opci[oó]n(es)?\b|opcional|variante|versi[oó]n(es)?\b|disponible(s)? en|seg[uú]n (el )?modelo|Wi-?Fi\s*(o|/)\s*(4G|5G|LTE|cellular)", re.I)
    hay = False
    for l in ficha.split("\n"):
        if si.search(l) and not no.search(l):
            if opc.search(l):
                continue   # «existe una versión con 4G»: esta entrada no es la de red móvil, no cuenta
            hay = True
        elif no.search(l) and re.search(r"conect|red|SIM|4G|5G|LTE|wi-?fi", l, re.I):
            return 0.0
    return 1.0 if hay else 0.0

def _tiene(t, patron):
    l = _linea(t, patron)
    return bool(l) and not _neg(l)


N = r"(\d{1,3}(?:[.\s]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)"


def extraer(contenido, precio_reg=None):
    """Devuelve {cifra: valor} con lo que se pueda leer de la ficha (lo que no aparece, no se incluye)."""
    full = texto(contenido)
    i0 = re.search(r"Ficha T[eé]cnica", full, re.I)
    i1 = re.search(r"Lo Mejor\s*\(Pros\)", full, re.I)
    t = full[i0.start():(i1.start() if i1 and i1.start() > i0.start() else None)] if i0 else full
    m = {}
    # precio
    for l in full.split("\n"):
        if re.search(r"precio|pvp", l, re.I):
            g = re.search(N + r"\s*(?:€|EUR\b|euros?\b)", l, re.I) or re.search(r"€\s*" + N, l)
            if g and _num(g.group(1).replace(" ", "")):
                m["precio"] = _num(g.group(1).replace(" ", ""))
                break
    if "precio" not in m and precio_reg:
        g = re.search(N, str(precio_reg))
        if g and _num(g.group(1)):
            m["precio"] = _num(g.group(1))
    g = re.search(r"Puntuaci[oó]n:\s*[^\d]*(\d+(?:[.,]\d+)?)\s*/\s*10", full, re.I)
    if g:
        m["puntos"] = _num(g.group(1))
    # pantalla
    pulg = None
    pat = r"(?<![\d/.,])(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:pulgadas?|pulg\b|inch(?:es)?|[\"″”'']{1,2}|-inch)"
    for et in (r"^\s*Tama[ñn]o(?: de (?:la )?pantalla)?\s*:", r"^\s*(?:Diagonal|Pantalla|Display|Panel)[^:\n]{0,30}:", r"Tama[ñn]o|Diagonal|Pantalla"):
        for l in t.split("\n"):
            if re.search(et, l, re.I):
                g = re.search(pat, l, re.I)
                if g and 3 <= (_num(g.group(1)) or 0) <= 20:
                    pulg = _num(g.group(1))
                    break
        if pulg:
            break
    if not pulg:   # último recurso: el título o el primer texto («Tablet de 11 pulgadas»)
        g = re.search(pat, full[:600], re.I)
        if g and 3 <= (_num(g.group(1)) or 0) <= 20:
            pulg = _num(g.group(1))
    if pulg:
        m["pulg"] = pulg
    hz = re.findall(r"(\d+)\s*Hz", _linea(t, r"refresco|\bHz\b"), re.I)
    if hz:
        m["hz"] = float(max(int(x) for x in hz))
    nits = re.findall(N + r"\s*nits", _linea(t, r"brillo"), re.I)
    if nits:
        m["nits"] = max(_num(x) or 0 for x in nits)
    # batería
    lb = _linea(t, r"uso normal") or _linea(t, r"^\s*Autonom[ií]a")
    g = re.search(N + r"\s*d[ií]as", lb, re.I)
    if g:
        m["dias"] = _num(g.group(1))
    else:
        g = re.search(N + r"\s*horas", _linea(t, r"^\s*Autonom[ií]a\s*(reloj|uso|smart)"), re.I)
        if g and _num(g.group(1)):
            m["dias"] = round(_num(g.group(1)) / 24, 1)
    g = re.search(r"([\d.]{3,6})\s*mAh", t, re.I)
    if g and _num(g.group(1).replace(".", "")):
        m["mah"] = _num(g.group(1).replace(".", ""))
    g = re.search(r"(\d+)\s*W\b", _linea(t, r"Carga r[aá]pida|Carga por cable|Carga cableada"), re.I)
    if g:
        m["carga"] = float(g.group(1))
    # rendimiento / cámara / memoria
    g = re.search(r"RAM\s*:\s*(\d+)\s*GB", t, re.I)
    if g:
        m["ram"] = float(g.group(1))
    g = re.search(r"(\d+)\s*(GB|TB)", _linea(t, r"Capacidad interna|Almacenamiento\s*:"), re.I)
    if g:
        m["alm"] = float(g.group(1)) * (1024 if g.group(2).upper() == "TB" else 1)
    g = re.search(r"(\d+)\s*MP", _linea(t, r"Sensor principal|C[aá]mara principal"), re.I)
    if g:
        m["mp"] = float(g.group(1))
    g = re.search(N + r"\s*g\b", _linea(t, r"^\s*Peso\s*:"), re.I)
    if g:
        m["peso"] = _num(g.group(1))
    g = re.search(r"\bIP\s?(\d{2})\b", t, re.I)
    if g:
        m["ip"] = float(g.group(1))
    # sí/no
    m["tele"] = 1.0 if _tiene(t, r"Teleobjetivo") else 0.0
    m["nfc"] = 1.0 if _tiene(t, r"\bNFC\b") else 0.0
    m["gps"] = 1.0 if (re.search(r"\bGPS\b|GNSS|GLONASS|Galileo", t) and not re.search(r"(sin|no|ausencia de)\s+GPS", t, re.I)) else 0.0
    red = _linea(t, r"Redes m[oó]viles|Conectividad m[oó]vil")
    if red:
        m["g5"] = 1.0 if "5G" in red else 0.0
    m["llamadas"] = 1.0 if re.search(r"Llamadas[^\n]*:\s*[^\n]*(Bluetooth|altavoz|eSIM|4G)", t, re.I) and not _neg(_linea(t, r"Llamadas")) else 0.0
    pan = _linea(t, r"^\s*(Panel|Tipo de pantalla)\s*:")
    m["oled"] = 1.0 if re.search(r"OLED", pan, re.I) else 0.0
    m["lapiz"] = 1.0 if re.search(r"l[aá]piz|stylus|S Pen|Pencil", t, re.I) and not re.search(r"l[aá]piz[^\n]*:\s*(no\b|sin\b|no compatible)", t, re.I) else 0.0
    m["sim"] = _sim(t)
    # ---- cámara del móvil ----
    cam = _linea(t, r"Sensor principal|C[aá]mara principal")
    g = re.search(r"1\s*/\s*(\d+(?:[.,]\d+)?)\s*(?:\"|pulgadas?|'')", cam, re.I)
    if g and _num(g.group(1)):
        m["sensor"] = round(1 / _num(g.group(1)), 3)
    elif re.search(r"\b1\s*(?:pulgada|\")", cam, re.I):
        m["sensor"] = 1.0
    g = re.search(r"f\s*/\s*(\d(?:[.,]\d+)?)", cam, re.I)
    if g:
        m["apert"] = _num(g.group(1))
    if cam:
        m["ois"] = 1.0 if re.search(r"OIS|estabilizaci[oó]n [oó]ptica", cam, re.I) else 0.0
    m["ultra"] = 1.0 if _tiene(t, r"ultra ?gran ?angular|ultra ?wide|ultra ?angular|gran angular") else 0.0
    zs = [_num(x) for x in re.findall(r"(\d+(?:[.,]\d+)?)\s*x\b", _linea(t, r"Teleobjetivo|Zoom [oó]ptico|Perisc"), re.I)]
    if [z for z in zs if z]:
        m["zoom"] = max(z for z in zs if z)
    g = re.search(r"(\d+)\s*MP", _linea(t, r"C[aá]mara frontal|selfie"), re.I)
    if g:
        m["frontal"] = float(g.group(1))
    lv = _linea(t, r"v[ií]deo|grabaci[oó]n")
    if lv:
        v = 4 if re.search(r"\b8K", lv) else 3 if re.search(r"4K[^,.;]*\b(120|240)\s*fps", lv, re.I) else 2 if re.search(r"4K[^,.;]*\b60\s*fps", lv, re.I) else 1.5 if re.search(r"4K", lv) else 1
        m["video"] = float(v)
    g = re.search(r"(\d+)\s*a[ñn]os de (?:actualizaciones|soporte)", t, re.I)
    if g:
        m["upd"] = float(g.group(1))
    # ---- deporte y salud (relojes) ----
    ld = _linea(t, r"Modos deportivos|Perfiles deportivos|Deportes\s*:")
    g = re.search(r"(\d+)\s*\+?\s*(?:modos|deportes|perfiles)", ld, re.I) or re.search(r"m[aá]s de (\d+)\s*(?:modos|deportes|perfiles)", ld, re.I)
    if g:
        m["modos"] = float(g.group(1))
    m["doble_banda"] = 1.0 if re.search(r"doble banda|dual[- ]?band|multi[- ]?banda|L1\s*\+?\s*L5|\bL5\b", t, re.I) else 0.0
    m["mapas"] = 1.0 if re.search(r"\bmapas?\b|navegaci[oó]n (?:paso|gps)|rutas? (?:offline|sin conexi[oó]n)|ruta de regreso", t, re.I) else 0.0
    m["barometro"] = 1.0 if re.search(r"bar[oó]metro|alt[ií]metro", t, re.I) else 0.0
    m["vo2"] = 1.0 if re.search(r"VO2", t, re.I) else 0.0
    m["entreno"] = 1.0 if re.search(r"carga de entrenamiento|tiempo de recuperaci[oó]n|training load|recuperaci[oó]n", t, re.I) else 0.0
    m["natacion"] = 1.0 if re.search(r"nataci[oó]n|piscina|swim", t, re.I) else 0.0
    g = re.search(r"(\d{1,2})\s?ATM", t, re.I)
    if g:
        m["atm"] = float(g.group(1))
    m["brujula"] = 1.0 if re.search(r"br[uú]jula", t, re.I) else 0.0
    m["ecg"] = 1.0 if re.search(r"\bECG\b|electrocardiograma", t, re.I) else 0.0
    m["irregular"] = 1.0 if re.search(r"irregular|arritmia|fibrilaci[oó]n", t, re.I) else 0.0
    # ---- accesibilidad / mayores ----
    m["caidas"] = 1.0 if re.search(r"ca[ií]das?", t, re.I) and not re.search(r"(sin|no)\s+(?:incluye\s+)?detecci[oó]n de ca[ií]das", t, re.I) else 0.0
    m["sos"] = 1.0 if re.search(r"\bSOS\b|emergencias?", t, re.I) else 0.0
    m["audifonos"] = 1.0 if re.search(r"aud[ií]fonos|aparatos auditivos|\bHAC\b", t, re.I) else 0.0
    m["facil"] = 1.0 if re.search(r"modo (?:f[aá]cil|sencillo|simple)|interfaz simplificada|letras? grandes?|teclas grandes|botones grandes", t, re.I) else 0.0
    m["golpes"] = 1.0 if re.search(r"MIL-STD|Gorilla|Armor|Victus|resistente a (?:golpes|ca[ií]das)|antigolpes", t, re.I) else 0.0
    m["estereo"] = 1.0 if re.search(r"est[eé]reo|Dolby Atmos", t, re.I) else 0.0
    m["spo2"] = 1.0 if re.search(r"SpO2|Ox[ií]geno en sangre", t, re.I) else 0.0
    return m


ETIQUETAS = {"precio": ("Precio", "{:.0f} €"), "dias": ("Autonomía", "{:g} días"), "mah": ("Batería", "{:,.0f} mAh"),
             "hz": ("Pantalla", "{:g} Hz"), "nits": ("Brillo máx.", "{:,.0f} nits"), "pulg": ("Pantalla", "{:g}″"),
             "carga": ("Carga", "{:g} W"), "mp": ("Cámara principal", "{:g} MP"), "ram": ("RAM", "{:g} GB"),
             "alm": ("Almacenamiento", "{:g} GB"), "peso": ("Peso", "{:g} g"), "ip": ("Resistencia", "IP{:.0f}"), "puntos": ("Nota", "{:g}/10")}


def rotular(m, claves):
    """Texto corto con las cifras a mostrar, p. ej. 'Batería 5.000 mAh · Carga 100 W' (solo las que existen)."""
    out = []
    for c in claves or []:
        if c in m and c in ETIQUETAS:
            et, fm = ETIQUETAS[c]
            v = fm.format(m[c]).replace(",", "§").replace(".", ",").replace("§", ".")
            out.append(f"{et} {v}")
        elif m.get(c) == 1.0:
            out.append({"tele": "Teleobjetivo", "nfc": "NFC", "gps": "GPS", "g5": "5G", "llamadas": "Llamadas", "spo2": "SpO2"}.get(c, c))
    return " · ".join(out)


def ordenar(candidatos, regla):
    """candidatos: lista de (clave, metricas). Devuelve [(clave, puntuación)] de mejor a peor según la regla."""
    pesos = {k: float(v) for k, v in (regla.get("pesos") or {}).items() if v}
    mn, mx = regla.get("min") or {}, regla.get("max") or {}
    requiere = list(regla.get("requiere") or [])
    peor = regla.get("ausentes") == "peor"
    por_precio = float(regla.get("por_precio") or 0)
    if por_precio:
        requiere.append("precio")
    validos = []
    for clave, m in candidatos:
        if any(k not in m for k in list(mn) + list(mx) + requiere):
            continue
        if not peor and any(k not in m for k in pesos):
            continue
        if any(m[k] < v for k, v in mn.items()) or any(m[k] > v for k, v in mx.items()):
            continue
        validos.append((clave, m))
    if not validos or not pesos:
        return []
    rango = {}
    for k in pesos:
        vs = [m[k] for _, m in validos if k in m]
        rango[k] = (min(vs), max(vs)) if vs else (0.0, 0.0)
    res = []
    for clave, m in validos:
        s = 0.0
        for k, w in pesos.items():
            lo, hi = rango[k]
            if k in m:
                x = (m[k] - lo) / (hi - lo) if hi > lo else 1.0
            else:
                x = 0.0 if w > 0 else 1.0   # ausente = lo peor (para un peso negativo, lo peor es el valor más alto)
            s += w * x
        if por_precio and m.get("precio"):
            s = s / (m["precio"] ** por_precio)
        res.append((clave, s))
    pts = dict(validos)
    res.sort(key=lambda x: (-x[1], -(pts[x[0]].get("puntos") or 0), str(x[0])))
    return res
