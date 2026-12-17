"""Genera las ilustraciones SVG de la manga (fase 2) en ../diseño/.

Todo en negro y gris. Técnicas: degradés de gris, puntillismo (filtro de
dithering sobre las sombras) y trazos de contorno con grosor variable.
Uso:  python3 generar_ilustraciones.py
"""
import math
import os
import random

AQUI = os.path.dirname(os.path.abspath(__file__))
SALIDA = os.path.join(AQUI, "..", "diseño")
FUENTE = os.path.join(AQUI, "fuentes", "AlexBrush-Regular.ttf")

TINTA = "#141414"
PAPEL = "#f3efe9"


# ---------------------------------------------------------------- geometría
def f(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def pt(p):
    return f"{f(p[0])} {f(p[1])}"


def suave(pts, cerrado=True):
    """Catmull-Rom → Bézier cúbicas."""
    n = len(pts)
    if n < 3:
        return "M" + " L".join(pt(p) for p in pts)
    d = "M" + pt(pts[0])
    rango = range(n) if cerrado else range(n - 1)
    for i in rango:
        p0 = pts[(i - 1) % n] if cerrado else pts[max(i - 1, 0)]
        p1 = pts[i]
        p2 = pts[(i + 1) % n] if cerrado else pts[i + 1]
        p3 = pts[(i + 2) % n] if cerrado else pts[min(i + 2, n - 1)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f" C{pt(c1)} {pt(c2)} {pt(p2)}"
    return d + ("Z" if cerrado else "")


def poli(pts, cerrado=True):
    return "M" + " L".join(pt(p) for p in pts) + ("Z" if cerrado else "")


def cubica(p0, p1, p2, p3, n=60):
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def normales(pts):
    out = []
    for i in range(len(pts)):
        a = pts[max(i - 1, 0)]
        b = pts[min(i + 1, len(pts) - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1
        out.append((-dy / L, dx / L))
    return out


def cinta(espina, ancho, ancho_der=None):
    """Polígono de grosor variable a lo largo de una espina.
    ancho(t) = medio ancho a la izquierda; ancho_der(t) a la derecha."""
    ancho_der = ancho_der or ancho
    ns = normales(espina)
    n = len(espina) - 1
    izq, der = [], []
    for i, (p, nn) in enumerate(zip(espina, ns)):
        t = i / n
        wl, wr = ancho(t), ancho_der(t)
        izq.append((p[0] + nn[0] * wl, p[1] + nn[1] * wl))
        der.append((p[0] - nn[0] * wr, p[1] - nn[1] * wr))
    return izq, der


def cinta_d(espina, ancho, ancho_der=None):
    izq, der = cinta(espina, ancho, ancho_der)
    return poli(izq + der[::-1])


def espiral(cx, cy, r0, r1, vueltas, inicio=0.0, n=120, sentido=1, aplastar=1.0):
    out = []
    for i in range(n + 1):
        t = i / n
        a = inicio + sentido * t * vueltas * 2 * math.pi
        r = r0 + (r1 - r0) * t
        out.append((cx + r * math.cos(a), cy + aplastar * r * math.sin(a)))
    return out


def rot(p, ang, c=(0, 0)):
    s, co = math.sin(ang), math.cos(ang)
    x, y = p[0] - c[0], p[1] - c[1]
    return (c[0] + x * co - y * s, c[1] + x * s + y * co)


def largo(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def remuestrear(pts, paso):
    out = [pts[0]]
    acum = 0.0
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        seg = math.dist(a, b)
        while acum + seg >= paso:
            k = (paso - acum) / seg
            a = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
            out.append(a)
            seg = math.dist(a, b)
            acum = 0.0
        acum += seg
    return out


# ---------------------------------------------------------------- documento
class Doc:
    def __init__(self, w, h, titulo):
        self.w, self.h, self.titulo = w, h, titulo
        self.defs = []
        self.capas = []
        self.n = 0

    def id(self, base):
        self.n += 1
        return f"{base}{self.n}"

    def lineal(self, paradas, x1=0, y1=0, x2=1, y2=0, usuario=False):
        gid = self.id("lg")
        u = ' gradientUnits="userSpaceOnUse"' if usuario else ""
        stops = "".join(f'<stop offset="{o}" stop-color="{c}"' + (f' stop-opacity="{a}"' if a is not None else "") + "/>"
                        for o, c, *r in paradas for a in [r[0] if r else None])
        self.defs.append(f'<linearGradient id="{gid}" x1="{f(x1)}" y1="{f(y1)}" x2="{f(x2)}" y2="{f(y2)}"{u}>{stops}</linearGradient>')
        return f"url(#{gid})"

    def radial(self, paradas, cx=0.5, cy=0.5, r=0.5, fx=None, fy=None, usuario=False):
        gid = self.id("rg")
        u = ' gradientUnits="userSpaceOnUse"' if usuario else ""
        fxy = f' fx="{f(fx)}" fy="{f(fy)}"' if fx is not None else ""
        stops = "".join(f'<stop offset="{o}" stop-color="{c}"' + (f' stop-opacity="{a}"' if a is not None else "") + "/>"
                        for o, c, *r_ in paradas for a in [r_[0] if r_ else None])
        self.defs.append(f'<radialGradient id="{gid}" cx="{f(cx)}" cy="{f(cy)}" r="{f(r)}"{fxy}{u}>{stops}</radialGradient>')
        return f"url(#{gid})"

    def clip(self, d):
        cid = self.id("cl")
        self.defs.append(f'<clipPath id="{cid}"><path d="{d}"/></clipPath>')
        return f"url(#{cid})"

    def add(self, s):
        self.capas.append(s)

    def guardar(self, nombre, capas_extra=""):
        base = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}">
<title>{self.titulo}</title>
<defs>
{FILTROS}
{chr(10).join(self.defs)}
</defs>
<rect id="papel" width="{self.w}" height="{self.h}" fill="{PAPEL}"/>
{chr(10).join(self.capas)}
{capas_extra}
</svg>
"""
        with open(os.path.join(SALIDA, nombre), "w", encoding="utf-8") as fh:
            fh.write(base)


FILTROS = """
<filter id="punteado" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB" filterUnits="userSpaceOnUse">
  <feFlood flood-color="#fff" result="blanco"/>
  <feComposite in="SourceGraphic" in2="blanco" operator="over" result="fuente"/>
  <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" seed="11" result="ruido"/>
  <feColorMatrix in="ruido" type="matrix" values="1 0 0 0 0  1 0 0 0 0  1 0 0 0 0  0 0 0 0 1" result="ruidoGris"/>
  <feComponentTransfer in="ruidoGris" result="ruidoAmp">
    <feFuncR type="linear" slope="3.2" intercept="-1.1"/><feFuncG type="linear" slope="3.2" intercept="-1.1"/><feFuncB type="linear" slope="3.2" intercept="-1.1"/>
  </feComponentTransfer>
  <feComposite in="fuente" in2="ruidoAmp" operator="arithmetic" k1="0" k2="1" k3="-1" k4="0.5" result="dif"/>
  <feComponentTransfer in="dif" result="umbral">
    <feFuncR type="discrete" tableValues="0 1"/><feFuncG type="discrete" tableValues="0 1"/><feFuncB type="discrete" tableValues="0 1"/>
  </feComponentTransfer>
  <feColorMatrix in="umbral" type="matrix" values="0 0 0 0 0.08  0 0 0 0 0.08  0 0 0 0 0.08  -1 0 0 0 1" result="puntos"/>
  <feComposite in="puntos" in2="SourceAlpha" operator="in"/>
</filter>
<filter id="humo" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="18"/></filter>
<filter id="humoFino" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="7"/></filter>
<filter id="sombraCaida" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="5"/></filter>
""".replace('filterUnits="userSpaceOnUse"', "")


def sombreado(contenido, suave_op=0.55, punto_op=0.8):
    """Misma sombra dos veces: degradé suave abajo y puntillismo arriba."""
    return (f'<g opacity="{suave_op}">{contenido}</g>'
            f'<g filter="url(#punteado)" opacity="{punto_op}">{contenido}</g>')


def path(d, fill="none", stroke=None, sw=None, extra=""):
    s = f'<path d="{d}" fill="{fill}"'
    if stroke:
        s += f' stroke="{stroke}" stroke-width="{f(sw or 2)}" stroke-linejoin="round" stroke-linecap="round"'
    return s + f"{(' ' + extra) if extra else ''}/>"


def trazo(espina, w0, w1, color=TINTA, perfil=None):
    """Línea de contorno con grosor variable (arranca fino, engorda, termina fino)."""
    perfil = perfil or (lambda t: math.sin(math.pi * min(max(t, 0.02), 0.98)) ** 0.6)
    return path(cinta_d(espina, lambda t: (w0 + (w1 - w0) * t) * perfil(t) / 2), fill=color)


def nubes_humo(doc, manchas, color="#1a1a1a", op=0.85, filtro="humo"):
    """Humo: manchas difusas (degradé) + el mismo humo punteado encima."""
    elipses = "".join(
        f'<ellipse cx="{f(x)}" cy="{f(y)}" rx="{f(rx)}" ry="{f(ry)}" transform="rotate({f(a)} {f(x)} {f(y)})" fill="{color}"/>'
        for x, y, rx, ry, a in manchas)
    return (f'<g filter="url(#{filtro})" opacity="{op}">{elipses}</g>'
            f'<g filter="url(#punteado)" opacity=".55"><g filter="url(#{filtro})" opacity="{op * .8}">{elipses}</g></g>')


# ---------------------------------------------------------------- texto a trazo
def texto_a_trazo(texto, tam):
    from fontTools.ttLib import TTFont
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    fuente = TTFont(FUENTE)
    gs = fuente.getGlyphSet()
    cmap = fuente.getBestCmap()
    esc = tam / fuente["head"].unitsPerEm
    x = 0.0
    trozos = []
    for ch in texto:
        nombre = cmap.get(ord(ch))
        if nombre is None:
            continue
        pen = SVGPathPen(gs)
        gs[nombre].draw(TransformPen(pen, (esc, 0, 0, -esc, x, 0)))
        trozos.append(pen.getCommands())
        x += gs[nombre].width * esc
    return " ".join(trozos), x


# ================================================================= HOJA DE ACANTO
def hoja_acanto(doc, espina, ancho, lado_sombra=1, lobulos=(5, 4), oscuro=False):
    """Hoja de acanto: lóbulos en punta hacia la punta, nervio central, mitad en sombra."""
    def perfil(t):
        return ancho * (math.sin(math.pi * min(t ** 0.85, 1))) ** 0.7

    def lob(k, fase):
        # lóbulos redondeados (festón) con un dientecito al final de cada uno
        def g(t):
            fr = (k * t + fase) % 1.0
            feston = math.sin(math.pi * fr) ** 0.45
            diente = 0.12 * max(0.0, (fr - 0.82) / 0.18)
            return perfil(t) * (0.58 + 0.36 * feston + diente)
        return g

    izq, der = cinta(espina, lob(lobulos[0], 0.0), lob(lobulos[1], 0.35))
    contorno = poli(izq + der[::-1])
    mitad = poli((izq if lado_sombra < 0 else der) + espina[::-1])
    a, b = espina[0], espina[-1]
    claro = "#9b9792" if oscuro else "#d9d4cd"
    medio = "#4a4a4a" if oscuro else "#8c8883"
    g_base = doc.lineal([(0, "#3a3a3a"), (0.45, medio), (1, claro)], a[0], a[1], b[0], b[1], usuario=True)
    g_somb = doc.lineal([(0, "#0e0e0e"), (1, "#4d4d4d")], a[0], a[1], b[0], b[1], usuario=True)
    s = []
    # sombra caída
    s.append(f'<g filter="url(#sombraCaida)" opacity=".55" transform="translate(6 8)">{path(contorno, fill="#000")}</g>')
    s.append(path(contorno, fill=g_base))
    s.append(sombreado(path(mitad, fill=g_somb), 0.7, 0.85))
    # nervaduras secundarias hacia cada lóbulo
    ns = normales(espina)
    n = len(espina) - 1
    for k_lado, borde, k in ((1, izq, lobulos[0]), (-1, der, lobulos[1])):
        for j in range(1, k + 1):
            t = min((j - (0.0 if k_lado == 1 else 0.35)) / k, 0.96)
            if t <= 0.05:
                continue
            i0 = int(t * n * 0.82)
            i1 = min(int(t * n), n)
            p0 = espina[i0]
            p1 = borde[i1]
            m = ((p0[0] + p1[0]) / 2 + ns[i0][0] * 4 * k_lado, (p0[1] + p1[1]) / 2 + ns[i0][1] * 4 * k_lado)
            s.append(trazo([p0, m, p1], 2.2, 0.6, "#222"))
    s.append(trazo(espina[:int(n * 0.95)], 5, 1, "#1a1a1a"))
    s.append(path(contorno, stroke=TINTA, sw=2.6))
    return "".join(s)


# ================================================================= 1. CRUZ ORNAMENTAL
def remate(doc, largo_lanza=1.0):
    """Remate barroco de un brazo de la cruz, apuntando hacia -y, base en (0,0)."""
    s = []
    L = 118 * largo_lanza
    der = [(0, -L), (11, -L * 0.82), (20, -L * 0.6), (22, -L * 0.38), (28, -18), (38, -8), (38, 0)]
    contorno = der + [(-x, y) for x, y in der[::-1][:-1]][::-1][::-1]
    lado = [(-x, y) for x, y in der][::-1]
    lanza = suave(lado + der[1:] + [(38, 4), (-38, 4)])
    g_l = doc.lineal([(0, "#f0ece6"), (0.45, "#b9b4ad"), (0.55, "#4a4a4a"), (1, "#1d1d1d")])
    s.append(path(lanza, fill=g_l, stroke=TINTA, sw=2.6))
    # arista central de la lanza
    s.append(trazo([(0, -L + 8), (0, -L * 0.5), (0, -14)], 2.5, 1.2, "#222"))
    # volutas laterales enroscadas
    for sx in (1, -1):
        esp = cubica((sx * 24, -22), (sx * 52, -48), (sx * 92, -46), (sx * 86, -20), 30)
        esp += espiral(sx * 72, -22, 14, 4, 0.85, inicio=0 if sx > 0 else math.pi, n=30, sentido=sx)[1:]
        izq, der2 = cinta(esp, lambda t: 9 * (1 - t) + 1.5, lambda t: 9 * (1 - t) + 1.5)
        dd = poli(izq + der2[::-1])
        g_v = doc.lineal([(0, "#3a3a3a"), (0.5, "#a9a49d"), (1, "#e7e2db")], 0, 0, 0, 1)
        s.append(path(dd, fill=g_v, stroke=TINTA, sw=2.2))
    # collar moldurado
    s.append(f'<rect x="-40" y="-6" width="80" height="16" rx="3" fill="{doc.lineal([(0, "#d8d3cc"), (1, "#3a3a3a")], 0, 0, 0, 1)}" stroke="{TINTA}" stroke-width="2.4"/>')
    s.append(f'<rect x="-34" y="-2" width="68" height="3" fill="#f2eee8" opacity=".8"/>')
    # perla en la punta
    s.append(f'<circle cx="0" cy="{f(-L - 9)}" r="9" fill="{doc.radial([(0, "#f4f1ec"), (0.5, "#9a958f"), (1, "#1c1c1c")], 0.35, 0.3, 0.7)}" stroke="{TINTA}" stroke-width="2.2"/>')
    return "".join(s)


def cruz_ornamental():
    W, H = 800, 1300
    doc = Doc(W, H, "Cruz ornamental central — bíceps")
    cx = 330
    top, bot = 170, 1010
    hw = 30                       # medio ancho del brazo vertical
    by, bhw = 380, 28             # altura y medio alto del travesaño
    bx0, bx1 = 132, 528

    # --- humo de fondo para asentar la cruz en la manga
    doc.add(nubes_humo(doc, [(cx, 760, 150, 320, 0), (cx - 160, 960, 90, 160, 20), (cx + 170, 900, 80, 190, -15),
                             (cx, by, 220, 70, 0)], color="#2b2b2b", op=0.45))

    # --- lazos de la frase (detrás de la cruz)
    lazo1 = cubica((600, 1250), (420, 1300), (110, 1200), (150, 1040), 60) + cubica((150, 1040), (190, 900), (420, 860), (560, 900), 50)[1:]
    lazo2 = cubica((690, 480), (700, 300), (600, 200), (470, 150), 60)
    for esp, w in ((lazo1, 12), (lazo2, 10)):
        doc.add(trazo(esp, w, w * 0.6, "#262626",
                      perfil=lambda t: 0.25 + 0.75 * abs(math.sin(math.pi * t * 1.5)) ** 0.8))

    # --- brazo vertical con bisel (cara clara a la izquierda, cara oscura a la derecha)
    def biselado_v(x0, x1, y0, y1):
        m = (x0 + x1) / 2
        g_c = doc.lineal([(0, "#f2eee8"), (1, "#b3aea7")], 0, 0, 1, 0)
        g_o = doc.lineal([(0, "#5a5a5a"), (1, "#151515")], 0, 0, 1, 0)
        out = path(poli([(x0, y0), (m, y0), (m, y1), (x0, y1)]), fill=g_c)
        sh = path(poli([(m, y0), (x1, y0), (x1, y1), (m, y1)]), fill=g_o)
        out += sombreado(sh, 0.9, 0.9)
        out += f'<rect x="{f(x0 + 9)}" y="{f(y0 + 6)}" width="{f(x1 - x0 - 18)}" height="{f(y1 - y0 - 12)}" fill="none" stroke="#222" stroke-width="1.6"/>'
        out += f'<line x1="{f(m)}" y1="{f(y0)}" x2="{f(m)}" y2="{f(y1)}" stroke="#f7f4ef" stroke-width="2.4" opacity=".9"/>'
        out += f'<rect x="{f(x0)}" y="{f(y0)}" width="{f(x1 - x0)}" height="{f(y1 - y0)}" fill="none" stroke="{TINTA}" stroke-width="3"/>'
        return out

    def biselado_h(x0, x1, y0, y1):
        m = (y0 + y1) / 2
        g_c = doc.lineal([(0, "#f2eee8"), (1, "#b3aea7")], 0, 0, 0, 1)
        g_o = doc.lineal([(0, "#5a5a5a"), (1, "#151515")], 0, 0, 0, 1)
        out = path(poli([(x0, y0), (x1, y0), (x1, m), (x0, m)]), fill=g_c)
        out += sombreado(path(poli([(x0, m), (x1, m), (x1, y1), (x0, y1)]), fill=g_o), 0.9, 0.9)
        out += f'<rect x="{f(x0 + 6)}" y="{f(y0 + 9)}" width="{f(x1 - x0 - 12)}" height="{f(y1 - y0 - 18)}" fill="none" stroke="#222" stroke-width="1.6"/>'
        out += f'<line x1="{f(x0)}" y1="{f(m)}" x2="{f(x1)}" y2="{f(m)}" stroke="#f7f4ef" stroke-width="2.4" opacity=".9"/>'
        out += f'<rect x="{f(x0)}" y="{f(y0)}" width="{f(x1 - x0)}" height="{f(y1 - y0)}" fill="none" stroke="{TINTA}" stroke-width="3"/>'
        return out

    # sombra caída de toda la cruz
    sil = (f'<rect x="{cx - hw}" y="{top}" width="{2 * hw}" height="{bot - top}"/>'
           f'<rect x="{bx0}" y="{by - bhw}" width="{bx1 - bx0}" height="{2 * bhw}"/>')
    doc.add(f'<g filter="url(#sombraCaida)" opacity=".6" transform="translate(9 11)">{sil}</g>')
    doc.add(biselado_v(cx - hw, cx + hw, top, bot))
    doc.add(biselado_h(bx0, bx1, by - bhw, by + bhw))

    # --- remates
    doc.add(f'<g transform="translate({cx} {top})">{remate(doc)}</g>')
    doc.add(f'<g transform="translate({bx0} {by}) rotate(-90)">{remate(doc, 0.9)}</g>')
    doc.add(f'<g transform="translate({bx1} {by}) rotate(90)">{remate(doc, 0.9)}</g>')
    doc.add(f'<g transform="translate({cx} {bot}) rotate(180)">{remate(doc, 1.45)}</g>')

    # --- medallón central (sin otra cruz: rosetón)
    g_m = doc.radial([(0, "#efebe5"), (0.6, "#8e8983"), (1, "#202020")], 0.38, 0.32, 0.75)
    doc.add(f'<circle cx="{cx + 6}" cy="{by + 8}" r="64" fill="#000" opacity=".45" filter="url(#sombraCaida)"/>')
    doc.add(f'<circle cx="{cx}" cy="{by}" r="62" fill="{doc.radial([(0, "#3a3a3a"), (0.8, "#7c7872"), (1, "#1a1a1a")])}" stroke="{TINTA}" stroke-width="3"/>')
    for i in range(18):
        a = i / 18 * 2 * math.pi
        x, y = cx + 53 * math.cos(a), by + 53 * math.sin(a)
        doc.add(f'<circle cx="{f(x)}" cy="{f(y)}" r="5.5" fill="{doc.radial([(0, "#f6f3ee"), (1, "#3a3a3a")], 0.35, 0.3, 0.7)}" stroke="{TINTA}" stroke-width="1.4"/>')
    doc.add(f'<circle cx="{cx}" cy="{by}" r="44" fill="{g_m}" stroke="{TINTA}" stroke-width="2.6"/>')
    for i in range(8):
        a = i / 8 * 2 * math.pi + math.pi / 8
        pet = [rot(p, a, (0, 0)) for p in [(0, -6), (9, -18), (0, -38), (-9, -18)]]
        pet = [(cx + x, by + y) for x, y in pet]
        doc.add(path(suave(pet), fill=doc.lineal([(0, "#2a2a2a"), (1, "#c9c4bd")], pet[0][0], pet[0][1], pet[2][0], pet[2][1], usuario=True), stroke="#1a1a1a", sw=1.6))
    doc.add(f'<circle cx="{cx}" cy="{by}" r="11" fill="{doc.radial([(0, "#fbf8f3"), (1, "#2a2a2a")], 0.35, 0.3, 0.7)}" stroke="{TINTA}" stroke-width="2"/>')

    # --- acanto trepando desde la base
    # Cáliz de acanto que envuelve la base del brazo vertical: las hojas suben pegadas
    # al brazo, se abren hacia afuera y la punta se enrosca hacia abajo (voluta barroca).
    # Del lado izquierdo, un zarcillo de hojas más chicas trepa hasta el travesaño.
    hojas = [
        (((cx - 10, 1040), (300, 940), (210, 880), (168, 950)), 46, -1),
        (((cx + 10, 1040), (360, 940), (450, 880), (492, 950)), 44, 1),
        (((cx - 6, 980), (306, 880), (246, 820), (216, 860)), 34, -1),
        (((cx + 6, 960), (356, 870), (412, 810), (440, 850)), 32, 1),
        (((cx - 2, 860), (316, 780), (270, 720), (250, 752)), 26, -1),
        (((cx - 4, 740), (316, 680), (282, 624), (264, 650)), 20, -1),
        (((cx - 2, 640), (318, 590), (292, 540), (276, 562)), 15, -1),
    ]
    for (p0, p1, p2, p3), w, lado in hojas:
        esp = cubica(p0, p1, p2, p3, 70)
        # punta enroscada
        fin = esp[-1]
        ang = math.atan2(esp[-1][1] - esp[-5][1], esp[-1][0] - esp[-5][0])
        rr = w * 0.35
        cx_r = fin[0] + rr * math.cos(ang + lado * math.pi / 2)
        cy_r = fin[1] + rr * math.sin(ang + lado * math.pi / 2)
        a0 = math.atan2(fin[1] - cy_r, fin[0] - cx_r)
        esp += espiral(cx_r, cy_r, rr, rr * 0.4, 0.6, inicio=a0, n=16, sentido=lado)[1:]
        doc.add(hoja_acanto(doc, esp, w, lado_sombra=lado))

    # --- frase en cursiva: dos columnas verticales, leyendo de abajo hacia arriba.
    # Letra grande y con trazo engrosado para que no se empaste con los años.
    tam = 128
    for linea, x_base in (("[FRASE A", 612), ("DEFINIR]", 730)):
        d, ancho = texto_a_trazo(linea, tam)
        y_ini = 1250
        tr = f"translate({x_base} {y_ini}) rotate(-90)"
        doc.add(f'<g transform="{tr}"><path d="{d}" fill="#000" opacity=".35" transform="translate(4 5)" filter="url(#sombraCaida)"/>'
                f'<path d="{d}" fill="{TINTA}" stroke="{TINTA}" stroke-width="4.5" stroke-linejoin="round"/></g>')
    doc.add('<!-- La frase es un marcador: se reemplaza por el texto definitivo con la misma fuente y tamaño. -->')

    doc.guardar("01-cruz-ornamental.svg")


# ================================================================= 2. OJO
def ojo():
    W, H = 960, 600
    doc = Doc(W, H, "Ojo realista (opcional) — brazo externo / hombro")
    rnd = random.Random(4)
    ic, ir, pr = (488, 282), 98, 33
    sup = cubica((230, 318), (320, 170), (590, 140), (740, 270), 80)
    inf = cubica((740, 270), (630, 380), (360, 400), (230, 318), 80)
    almendra = poli(sup + inf[1:])
    clip = doc.clip(almendra)

    # --- piel alrededor: cuenca en sombra que se pierde en humo
    doc.add(sombreado(f'<ellipse cx="480" cy="270" rx="440" ry="250" fill="{doc.radial([(0, "#2e2e2e"), (0.55, "#6a6661", 0.8), (1, "#fff", 0)])}"/>', 0.6, 0.8))
    # párpado superior (pliegue) y su sombra
    pliegue = cubica((210, 300), (300, 120), (600, 70), (790, 230), 80)
    zona_parpado = poli(pliegue + sup[::-1])
    doc.add(sombreado(path(zona_parpado, fill=doc.lineal([(0, "#6a6661"), (0.7, "#c9c4bd"), (1, "#8a857f")], 0, 0, 0, 1)), 0.45, 0.45))
    doc.add(trazo(pliegue[6:-4], 2, 6, "#262626"))

    # --- ceja: pelos que siguen el arco y se desvanecen hacia los extremos
    for i in range(190):
        t = rnd.random() ** 1.15
        x = 250 + t * 520
        arco = 96 - 62 * math.sin(math.pi * (0.15 + 0.8 * t)) + 24 * t
        y = arco + rnd.uniform(-14, 14) * (1 - 0.5 * abs(t - 0.4))
        tang = math.atan2(-62 * math.pi * 0.8 * math.cos(math.pi * (0.15 + 0.8 * t)) + 24, 520)
        ang = tang - (0.55 - 0.5 * t) + rnd.uniform(-0.12, 0.12)
        L = rnd.uniform(22, 38)
        p0 = (x, y)
        p1 = (x + L * math.cos(ang), y + L * math.sin(ang))
        mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2 - 3)
        op = 0.3 + 0.6 * math.sin(math.pi * t) ** 0.7
        doc.add(f'<g opacity="{f(op)}">{trazo([p0, mid, p1], 2.3, 0.4, "#1c1c1c", perfil=lambda u: (1 - u) ** 0.7 + 0.05)}</g>')

    # --- esclerótica
    doc.add(path(almendra, fill=doc.radial([(0, "#efebe6"), (0.65, "#cfc9c2"), (1, "#6b6762")], 0.5, 0.55, 0.6)))
    doc.add(f'<g clip-path="{clip}">' + sombreado(path(poli(sup + [(740, 200), (230, 200)]), fill="none") +
             f'<path d="{suave(sup, False)} L740 330 L230 330Z" fill="{doc.lineal([(0, "#3a3a3a"), (0.35, "#8a857f", 0.6), (1, "#fff", 0)], 0, 0, 0, 1)}"/>', 0.6, 0.6) + "</g>")

    # --- iris
    g = [f'<g clip-path="{clip}">']
    g.append(f'<circle cx="{ic[0]}" cy="{ic[1]}" r="{ir}" fill="{doc.radial([(0, "#9a958f"), (0.45, "#6d6964"), (0.85, "#3a3a3a"), (1, "#111")])}"/>')
    for i in range(170):
        a = i / 170 * 2 * math.pi + rnd.uniform(-0.01, 0.01)
        r0 = pr + rnd.uniform(1, 6)
        r1 = ir - rnd.uniform(2, 16)
        pts = []
        for k in range(6):
            r = r0 + (r1 - r0) * k / 5
            aa = a + 0.05 * math.sin(k * 1.7 + i)
            pts.append((ic[0] + r * math.cos(aa), ic[1] + r * math.sin(aa)))
        col = rnd.choice(["#1a1a1a", "#2e2e2e", "#d8d3cc", "#bdb8b1", "#444"])
        g.append(f'<g opacity="{f(rnd.uniform(0.35, 0.8))}">{trazo(pts, rnd.uniform(1.2, 2.6), 0.6, col)}</g>')
    # collarete
    coll = []
    for i in range(48):
        a = i / 48 * 2 * math.pi
        r = 52 + (7 if i % 2 else -4) + rnd.uniform(-3, 3)
        coll.append((ic[0] + r * math.cos(a), ic[1] + r * math.sin(a)))
    g.append(path(suave(coll), stroke="#dcd7d0", sw=2.2, extra='opacity=".7"'))
    g.append(f'<circle cx="{ic[0]}" cy="{ic[1]}" r="{ir - 3}" fill="none" stroke="#0c0c0c" stroke-width="9"/>')
    g.append(f'<circle cx="{ic[0]}" cy="{ic[1]}" r="{pr}" fill="#0a0a0a"/>')
    # sombra del párpado sobre el iris
    g.append(sombreado(f'<path d="{suave(sup, False)} L740 330 L230 330Z" fill="{doc.lineal([(0, "#050505"), (0.45, "#222", 0.7), (1, "#000", 0)], 0, 0, 0, 1)}"/>', 0.75, 0.8))
    # brillos (piel limpia)
    g.append(f'<path d="M452 254 q14-12 30-6 q8 6-2 16 q-18 10-30 2 q-6-6 2-12z" fill="#fbf9f6"/>')
    g.append(f'<circle cx="530" cy="330" r="6" fill="#fbf9f6" opacity=".9"/>')
    g.append("</g>")
    doc.add("".join(g))

    # --- lagrimal
    doc.add(path(suave([(236, 318), (262, 300), (282, 314), (264, 332)]), fill=doc.radial([(0, "#bdb7b0"), (1, "#3a3a3a")]), stroke="#222", sw=1.4))

    # --- línea de agua y párpado inferior
    inf_in = [(x, y - 6) for x, y in inf]
    doc.add(trazo(inf[4:-6], 2, 3, "#3a3a3a"))
    doc.add(path(poli(inf[4:-8] + [(x, y + 18) for x, y in inf[4:-8]][::-1]),
                 fill=doc.lineal([(0, "#8a857f"), (1, "#e9e4de", 0)], 0, 0, 0, 1)))
    doc.add(sombreado(path(poli([(x, y + 10) for x, y in inf[2:-6]] + [(x, y + 60) for x, y in inf[2:-6]][::-1]),
                           fill=doc.lineal([(0, "#4a4a4a"), (1, "#fff", 0)], 0, 0, 0, 1)), 0.5, 0.7))

    # --- línea de pestañas superior (gruesa) y pestañas
    doc.add(path(cinta_d(sup, lambda t: 3 + 9 * math.sin(math.pi * t) ** 0.7 * (0.6 + 0.4 * t), lambda t: 2), fill=TINTA))
    ns = normales(sup)
    for i in range(5, len(sup) - 2, 2):
        t = i / (len(sup) - 1)
        p = sup[i]
        n = ns[i]
        L = 46 + 70 * math.sin(math.pi * t) ** 0.6 * (0.6 + 0.6 * t) + rnd.uniform(-12, 12)
        # hacia afuera del ojo (arriba) y curvándose hacia el rabillo
        base_ang = math.atan2(-n[1], -n[0])
        curva = 0.7 + 1.3 * t + rnd.uniform(-0.15, 0.15)
        if rnd.random() < 0.4:
            continue
        pts = []
        for k in range(9):
            sk = k / 8
            a = base_ang + curva * sk * sk
            pts.append((p[0] + math.cos(a) * L * sk, p[1] + math.sin(a) * L * sk))
        doc.add(trazo(pts, 5.5, 0.5, TINTA, perfil=lambda t: (1 - t) ** 0.7 + 0.04))
    # inferiores, cortas
    ns2 = normales(inf)
    for i in range(8, len(inf) - 10, 4):
        t = i / (len(inf) - 1)
        p = inf[i]
        n = ns2[i]
        L = 14 + 16 * math.sin(math.pi * t) + rnd.uniform(-4, 4)
        q = (p[0] - n[0] * L * 0.5 + 3, p[1] - n[1] * L * 0.5)
        r = (p[0] - n[0] * L + 8, p[1] - n[1] * L)
        doc.add(trazo([p, q, r], 2.6, 0.5, "#1e1e1e", perfil=lambda t: (1 - t) ** 0.8 + 0.05))
    doc.add(path(almendra, stroke=TINTA, sw=2))
    doc.guardar("02-ojo-realista.svg")


# ================================================================= ROSA (generador común)
def petalo(doc, ang, base, L, w, cx, cy, tono=0.0, aplastar=1.0, oscuro=False):
    """Pétalo de rosa apuntando hacia afuera en el ángulo ang, con la punta doblada.
    La parte de adentro queda tapada por el anillo siguiente, así que la sombra profunda
    va hasta ~60 % del largo y la luz solo en el borde enrollado."""
    loc = [(-w * 0.30, 0), (-w * 0.56, -L * 0.32), (-w * 0.50, -L * 0.78), (-w * 0.26, -L * 0.96),
           (0, -L * 1.06), (w * 0.26, -L * 0.96), (w * 0.50, -L * 0.78), (w * 0.56, -L * 0.32), (w * 0.30, 0)]

    def T(p):
        x, y = rot((p[0], p[1] - base), ang + math.pi / 2)
        return (cx + x, cy + y * aplastar)

    pts = [T(p) for p in loc]
    d = suave(pts)
    b, tip = T((0, 0)), T((0, -L))
    if oscuro:
        medio, claro = ["#4a4743", "#3d3a37", "#2e2c2a"][min(int(tono * 3), 2)], "#b6b0a9"
    else:
        medio, claro = ["#8f8a84", "#7f7a74", "#6c6863"][min(int(tono * 3), 2)], "#ece7e0"
    g = doc.lineal([(0, "#0e0e0e"), (0.6, "#1c1c1c"), (0.76, medio), (0.93, claro), (1, claro)], b[0], b[1], tip[0], tip[1], usuario=True)
    s = [f'<g filter="url(#sombraCaida)" opacity=".55"><path d="{d}" fill="#000" transform="translate(4 6)"/></g>']
    s.append(path(d, fill=g))
    # sombra punteada en la zona media y en un costado (luz desde arriba a la izquierda)
    gb = doc.lineal([(0, "#000"), (0.62, "#111", 0.9), (0.8, "#000", 0)], b[0], b[1], tip[0], tip[1], usuario=True)
    s.append(sombreado(path(d, fill=gb), 0.5, 0.9))
    lado = poli([T((0, 0)), T((w * 0.30, 0)), T((w * 0.56, -L * 0.32)), T((w * 0.50, -L * 0.78)), T((w * 0.2, -L * 0.98)), T((0, -L * 1.06))])
    s.append(sombreado(path(lado, fill="#000", extra='opacity=".35"'), 0.6, 0.6))
    # borde enrollado: banda clara con la línea del doblez debajo, en punta al centro
    rim = [T((-w * 0.47, -L * 0.80)), T((-w * 0.24, -L * 0.93)), T((0, -L * 1.0)), T((w * 0.24, -L * 0.93)), T((w * 0.47, -L * 0.80))]
    s.append(trazo(rim, 8, 6, "#f4f0ea" if not oscuro else "#d9d4cd"))
    s.append(trazo([T((-w * 0.44, -L * 0.74)), T((-w * 0.2, -L * 0.85)), T((0, -L * 0.9)), T((w * 0.2, -L * 0.85)), T((w * 0.44, -L * 0.74))], 3, 1.2, "#121212"))
    s.append(path(d, stroke=TINTA, sw=2.6))
    return "".join(s)


def hoja_rosa(doc, base, ang, L, w):
    esp = [(base[0] + math.cos(ang) * L * t + math.cos(ang + 1.57) * 10 * math.sin(math.pi * t),
            base[1] + math.sin(ang) * L * t + math.sin(ang + 1.57) * 10 * math.sin(math.pi * t)) for t in [i / 50 for i in range(51)]]

    def borde(t):
        fr = (9 * t) % 1
        return w * math.sin(math.pi * t) ** 0.8 * (0.86 + 0.14 * (1 - (1 - fr) ** 3))
    izq, der = cinta(esp, borde, borde)
    d = poli(izq + der[::-1])
    s = [f'<g filter="url(#sombraCaida)" opacity=".6"><path d="{d}" fill="#000" transform="translate(5 7)"/></g>']
    s.append(path(d, fill=doc.lineal([(0, "#1a1a1a"), (1, "#6e6a65")], esp[0][0], esp[0][1], esp[-1][0], esp[-1][1], usuario=True)))
    s.append(sombreado(path(poli(der + esp[::-1]), fill="#101010"), 0.7, 0.9))
    s.append(trazo(esp[2:-3], 4, 1, "#cfcac3"))
    for k in range(1, 6):
        i = int(k / 6 * 50)
        s.append(trazo([esp[i], izq[min(i + 5, 50)]], 1.8, 0.5, "#a7a29b"))
        s.append(trazo([esp[i], der[min(i + 5, 50)]], 1.8, 0.5, "#555"))
    s.append(path(d, stroke=TINTA, sw=2.4))
    return "".join(s)


def rosa(doc, cx, cy, escala=1.0, anillos=None, aplastar=1.0, giro=0.0, hojas=5, hoja_L=230, oscuro=False, hoja_r=260):
    anillos = anillos or [(6, 120, 200, 250), (5, 80, 170, 220), (5, 48, 130, 170), (4, 24, 92, 120), (3, 8, 60, 80)]
    s = []
    for k in range(hojas):
        a = giro + (k + 0.5) / hojas * 2 * math.pi
        s.append(hoja_rosa(doc, (cx + math.cos(a) * hoja_r * escala, cy + math.sin(a) * hoja_r * escala * aplastar), a, hoja_L * escala, 50 * escala))
    for idx, (n, base, L, w) in enumerate(anillos):
        tono = idx / max(len(anillos) - 1, 1)
        # sombra que proyecta este anillo sobre el anterior
        s.append(f'<ellipse cx="{f(cx)}" cy="{f(cy + 6)}" rx="{f((base + L * 0.7) * escala)}" ry="{f((base + L * 0.7) * escala * aplastar)}" fill="#000" opacity=".3" filter="url(#humoFino)"/>')
        for i in range(n):
            a = giro + i / n * 2 * math.pi + idx * 0.55
            s.append(petalo(doc, a, base * escala, L * escala, w * escala, cx, cy, tono, aplastar, oscuro))
    # capullo central en espiral
    esp = espiral(cx, cy, 34 * escala, 3, 1.6, inicio=giro, n=80, aplastar=aplastar)
    s.append(f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{f(34 * escala)}" fill="{doc.radial([(0, "#050505"), (0.7, "#2a2a2a"), (1, "#6a6661")])}"/>')
    s.append(trazo(esp, 7 * escala, 1.5, "#d9d4cd"))
    s.append(trazo([(x + 3, y + 4) for x, y in esp], 3 * escala, 1, "#0a0a0a"))
    return "".join(s)


# ================================================================= 3. ROSA DEL CODO
def rosa_codo():
    W = H = 820
    doc = Doc(W, H, "Rosa del codo — radial, de frente")
    doc.add(nubes_humo(doc, [(410, 410, 330, 330, 0)], color="#2a2a2a", op=0.5))
    doc.add(rosa(doc, 410, 410, escala=0.95, hojas=4, hoja_L=150, giro=0.4, hoja_r=270))
    doc.guardar("03-rosa-codo.svg")


# ================================================================= 4a. TAPA PALMERA: ROSA GRANDE
def tapa_rosa():
    W, H = 960, 860
    doc = Doc(W, H, "Tapa-palmera opción A — rosa grande")
    # masa oscura arriba (donde cae la copa de la palmera) que baja por el centro (tronco)
    doc.add(nubes_humo(doc, [(480, 170, 470, 160, 0), (480, 420, 330, 200, 0), (480, 700, 120, 200, 0),
                             (120, 300, 140, 160, 0), (840, 300, 140, 160, 0)], color="#0d0d0d", op=0.95))
    # tallo con espinas que tapa el tronco (hacia la muñeca)
    tallo = cubica((480, 520), (470, 640), (500, 740), (476, 860), 40)
    doc.add(path(cinta_d(tallo, lambda t: 13 - 4 * t), fill=doc.lineal([(0, "#3a3a3a"), (1, "#8a857f")], 0, 0, 1, 0), stroke=TINTA, sw=2.4))
    for t in (0.3, 0.55, 0.8):
        p = tallo[int(t * 40)]
        doc.add(path(poli([(p[0] + 10, p[1] - 6), (p[0] + 30, p[1] - 18), (p[0] + 12, p[1] + 6)]), fill="#1a1a1a", stroke=TINTA, sw=1.6))
    doc.add(hoja_rosa(doc, (484, 700), 2.6, 220, 54))
    doc.add(hoja_rosa(doc, (480, 640), 0.45, 230, 56))
    doc.add(rosa(doc, 480, 380, escala=1.15, aplastar=0.86, hojas=7, hoja_L=190, hoja_r=300, oscuro=True, giro=-0.3,
                 anillos=[(7, 130, 210, 250), (6, 92, 180, 220), (5, 58, 140, 175), (4, 30, 100, 130), (3, 10, 64, 86)]))
    doc.guardar("04a-tapa-palmera-rosa.svg")


# ================================================================= 4b. TAPA PALMERA: MANOS REZANDO
def dedo(doc, base, punta, w, una=True, oscuro=False, curva=6):
    """Dedo visto desde el dorso: cápsula que se afina, uña y arrugas de los nudillos."""
    mx, my = (base[0] + punta[0]) / 2, (base[1] + punta[1]) / 2
    dx, dy = punta[0] - base[0], punta[1] - base[1]
    L = math.hypot(dx, dy)
    nx, ny = -dy / L, dx / L
    esp = cubica(base, (mx + nx * curva, my + ny * curva), (mx + nx * curva, my + ny * curva), punta, 40)
    izq, der = cinta(esp, lambda t: w / 2 * (1 - 0.16 * t), lambda t: w / 2 * (1 - 0.16 * t))
    ang = math.atan2(dy, dx)
    r = w / 2 * 0.84
    arco = [(punta[0] + r * math.cos(ang + math.pi / 2 - k * math.pi / 10), punta[1] + r * math.sin(ang + math.pi / 2 - k * math.pi / 10)) for k in range(11)]
    contorno = izq + arco[1:-1] + der[::-1]
    d = poli(contorno)
    c0 = "#8a857f" if oscuro else "#eee9e2"
    c1 = "#1a1a1a" if oscuro else "#3a3a3a"
    g = doc.lineal([(0, c0), (0.45, "#5e5a55" if oscuro else "#bdb7b0"), (1, c1)], izq[20][0], izq[20][1], der[20][0], der[20][1], usuario=True)
    s = [f'<g filter="url(#sombraCaida)" opacity=".6"><path d="{d}" fill="#000" transform="translate(7 9)"/></g>', path(d, fill=g)]
    s.append(sombreado(path(poli(der + esp[::-1]), fill=doc.lineal([(0, "#000", 0), (1, "#000", 0.85)], esp[20][0], esp[20][1], der[20][0], der[20][1], usuario=True)), 0.5, 0.9))
    # arrugas de las falanges
    for t, n_ in ((0.36, 3), (0.66, 2)):
        i = int(t * 40)
        for k in range(n_):
            off = (k - (n_ - 1) / 2) * 5
            p0 = (izq[i][0] + (esp[i][0] - izq[i][0]) * 0.25, izq[i][1] + (esp[i][1] - izq[i][1]) * 0.25 + off)
            p2 = (der[i][0] + (esp[i][0] - der[i][0]) * 0.25, der[i][1] + (esp[i][1] - der[i][1]) * 0.25 + off)
            p1 = (esp[i][0] - dx / L * 4, esp[i][1] - dy / L * 4 + off)
            s.append(trazo([p0, p1, p2], 2.2, 0.8, "#2a2a2a"))
    if una:
        u = [(esp[int(t * 40)][0] + nx * w * k, esp[int(t * 40)][1] + ny * w * k) for t, k in
             ((0.8, 0.26), (0.92, 0.27), (0.99, 0.2), (1.0, 0), (0.99, -0.2), (0.92, -0.27), (0.8, -0.26), (0.78, 0))]
        u = [(x + dx / L * 6, y + dy / L * 6) for x, y in u]
        s.append(path(suave(u), fill=doc.lineal([(0, "#f7f3ed"), (1, "#8a857f")], u[0][0], u[0][1], u[4][0], u[4][1], usuario=True), stroke="#1a1a1a", sw=1.8))
    s.append(path(d, stroke=TINTA, sw=2.8))
    return "".join(s)


def tapa_manos():
    W, H = 820, 1000
    doc = Doc(W, H, "Tapa-palmera opción B — manos rezando con sombra fuerte")
    # gloria: masa negra arriba (tapa la copa de la palmera) con rayos de piel limpia
    doc.add(nubes_humo(doc, [(410, 230, 410, 230, 0), (410, 520, 320, 230, 0), (150, 720, 140, 180, 0), (680, 720, 140, 180, 0),
                             (420, 940, 340, 110, 0)], color="#0b0b0b", op=0.95))
    o = (430, 300)
    for i in range(15):
        a = math.pi * (1.02 + 0.96 * i / 14)
        w = 0.03 if i % 2 else 0.016
        L = 470 if i % 2 else 390
        ray = [o, (o[0] + L * math.cos(a - w), o[1] + L * math.sin(a - w)), (o[0] + L * math.cos(a + w), o[1] + L * math.sin(a + w))]
        doc.add(path(poli(ray), fill=doc.radial([(0, "#e9e4dd", 0.0), (0.4, "#e9e4dd", 0.6), (1, "#e9e4dd", 0)], o[0], o[1], L, usuario=True)))

    def parte(pts, relleno):
        d = suave(pts)
        return (f'<g filter="url(#sombraCaida)" opacity=".6"><path d="{d}" fill="#000" transform="translate(8 10)"/></g>'
                + path(d, fill=relleno)
                + sombreado(path(d, fill=doc.lineal([(0, "#000", 0), (0.55, "#111", 0.35), (1, "#000", 0.9)], 0, 0, 1, 0)), 0.5, 0.9)
                + path(d, stroke=TINTA, sw=2.8))

    piel = lambda: doc.lineal([(0, "#eee9e2"), (0.5, "#b3ada6"), (1, "#3a3a3a")], 0, 0, 1, 0)
    piel_osc = lambda: doc.lineal([(0, "#8a857f"), (1, "#1a1a1a")], 0, 0, 1, 0)
    eje = 430
    esp_x = lambda x: 2 * eje - x
    # puños de las mangas
    doc.add(parte([(300, 880), (430, 862), (560, 880), (586, 1000), (276, 1000)], doc.lineal([(0, "#5a5652"), (1, "#0e0e0e")], 0, 0, 1, 0)))
    for x in (340, 400, 470, 520):
        doc.add(trazo([(x, 880), (x + 6, 940), (x - 4, 1000)], 3, 1, "#050505"))
    # mano de atrás (izquierda, en sombra): dorso y dedos espejados
    doc.add(parte([(esp_x(x), y) for x, y in [(446, 616), (486, 600), (520, 606), (548, 630), (560, 700), (552, 790), (540, 870), (470, 884), (430, 880), (430, 640)]], piel_osc()))
    dedos = [((536, 626), (482, 404), 40), ((512, 612), (458, 322), 44), ((486, 606), (440, 262), 46), ((458, 616), (430, 300), 44)]
    for base, punta, w in dedos:
        doc.add(dedo(doc, (esp_x(base[0]), base[1]), (esp_x(punta[0]) - 2, punta[1]), w, oscuro=True, curva=-6))
    # mano de adelante (derecha, con luz)
    doc.add(parte([(430, 640), (446, 616), (486, 600), (520, 606), (548, 630), (560, 700), (552, 790), (540, 870), (470, 884), (430, 880)], piel()))
    for x0, x1 in ((486, 470), (518, 500)):
        doc.add(f'<g opacity=".55">{trazo([(x0, 630), ((x0 + x1) / 2 + 4, 730), (x1, 850)], 2.4, 1, "#5a5652")}</g>')
    for base, punta, w in dedos:
        doc.add(dedo(doc, base, punta, w))
    for x, y in ((460, 620), (488, 610), (514, 616), (538, 632)):
        doc.add(f'<ellipse cx="{x}" cy="{y + 6}" rx="12" ry="7" fill="#f6f2ec" opacity=".55"/>')
    # los dos pulgares juntos al frente, sobre el eje
    doc.add(dedo(doc, (414, 820), (418, 540), 38, oscuro=True, curva=-3))
    doc.add(dedo(doc, (448, 820), (442, 532), 40, curva=3))
    doc.add(nubes_humo(doc, [(470, 990, 300, 60, 0)], color="#0b0b0b", op=0.9))
    doc.guardar("04b-tapa-palmera-manos-rezando.svg")


# ================================================================= 4c. TAPA PALMERA: ROSARIO
def tapa_rosario():
    W, H = 900, 940
    doc = Doc(W, H, "Tapa-palmera opción C — rosario enroscado con sombra (medalla, sin cruz)")
    doc.add(nubes_humo(doc, [(450, 220, 440, 210, 0), (450, 480, 340, 240, 0), (450, 760, 200, 160, 0),
                             (110, 420, 110, 200, 0), (790, 420, 110, 200, 0)], color="#0c0c0c", op=0.95))
    # espiral aplanada: tres vueltas que bajan y se achican
    pts = []
    for i in range(900):
        u = i / 899
        a = -math.pi / 2 + u * 2.6 * 2 * math.pi
        r = 330 * (1 - 0.5 * u)
        pts.append((450 + r * math.cos(a), 190 + 470 * u + 0.42 * r * math.sin(a), math.sin(a)))
    xy = [(x, y) for x, y, _ in pts]
    cuentas = remuestrear(xy, 33)
    # profundidad: buscamos el sin(a) más cercano de cada cuenta
    prof = []
    j = 0
    for c in cuentas:
        while j < len(xy) - 1 and math.dist(xy[j], c) > math.dist(xy[j + 1], c):
            j += 1
        prof.append(pts[j][2])
    atras = []
    adelante = []
    for k, (c, z) in enumerate(zip(cuentas, prof)):
        grande = k % 11 == 0
        r = 17 if grande else 12.5
        cap = atras if z < 0 else adelante
        claro = "#b9b4ad" if z < 0 else "#f4f0ea"
        grad = doc.radial([(0, claro), (0.45, "#8a857f" if z >= 0 else "#5a5652"), (1, "#0e0e0e")], 0.33, 0.3, 0.75)
        cap.append((k, f'<ellipse cx="{f(c[0] + 7)}" cy="{f(c[1] + 11)}" rx="{f(r)}" ry="{f(r * 0.7)}" fill="#000" opacity=".7" filter="url(#sombraCaida)"/>'
                       f'<circle cx="{f(c[0])}" cy="{f(c[1])}" r="{f(r)}" fill="{grad}" stroke="{TINTA}" stroke-width="2.2"/>'
                       f'<circle cx="{f(c[0] - r * 0.35)}" cy="{f(c[1] - r * 0.4)}" r="{f(r * 0.22)}" fill="#fbf9f6"/>'))
    # cadena entre cuentas
    cadena_atras, cadena_adel = [], []
    for k in range(len(cuentas) - 1):
        a, b = cuentas[k], cuentas[k + 1]
        lst = cadena_atras if prof[k] < 0 else cadena_adel
        lst.append(f'<line x1="{f(a[0])}" y1="{f(a[1])}" x2="{f(b[0])}" y2="{f(b[1])}" stroke="#1a1a1a" stroke-width="3.2"/>'
                   f'<line x1="{f(a[0])}" y1="{f(a[1])}" x2="{f(b[0])}" y2="{f(b[1])}" stroke="#9a958f" stroke-width="1" stroke-dasharray="4 3"/>')
    doc.add('<g opacity=".85">' + "".join(cadena_atras) + "".join(s for _, s in atras) + "</g>")
    doc.add(sombreado('<rect width="900" height="940" fill="#000" opacity=".25"/>', 0.0, 0.0))
    doc.add("".join(cadena_adel) + "".join(s for _, s in adelante))
    # medalla colgante (Virgen milagrosa estilizada: "M" y estrellas, sin cruz)
    fin = cuentas[-1]
    mx, my = fin[0] + 10, fin[1] + 150
    cola = cubica(fin, (fin[0] + 30, fin[1] + 40), (mx - 20, my - 110), (mx, my - 78), 12)
    for p in remuestrear(cola, 30)[1:]:
        doc.add(f'<circle cx="{f(p[0])}" cy="{f(p[1])}" r="11" fill="{doc.radial([(0, "#f4f0ea"), (0.45, "#8a857f"), (1, "#0e0e0e")], 0.33, 0.3, 0.75)}" stroke="{TINTA}" stroke-width="2"/>')
    doc.add(f'<ellipse cx="{mx + 8}" cy="{my + 12}" rx="58" ry="76" fill="#000" opacity=".7" filter="url(#sombraCaida)"/>')
    doc.add(f'<ellipse cx="{mx}" cy="{my}" rx="56" ry="74" fill="{doc.radial([(0, "#f1ede7"), (0.6, "#a6a19a"), (1, "#2a2a2a")], 0.38, 0.32, 0.8)}" stroke="{TINTA}" stroke-width="3"/>')
    doc.add(f'<ellipse cx="{mx}" cy="{my}" rx="45" ry="62" fill="none" stroke="#2a2a2a" stroke-width="2"/>')
    doc.add(f'<circle cx="{mx}" cy="{my - 80}" r="9" fill="none" stroke="{TINTA}" stroke-width="4"/>')
    m = [(mx - 22, my + 22), (mx - 22, my - 20), (mx, my + 4), (mx + 22, my - 20), (mx + 22, my + 22)]
    doc.add(path(poli(m, False), stroke=TINTA, sw=6))
    for i in range(12):
        a = -math.pi / 2 + i / 12 * 2 * math.pi
        sx, sy = mx + 36 * math.cos(a), my + 52 * math.sin(a)
        estrella = [(sx + (4 if k % 2 == 0 else 1.6) * math.cos(-math.pi / 2 + k * math.pi / 5), sy + (4 if k % 2 == 0 else 1.6) * math.sin(-math.pi / 2 + k * math.pi / 5)) for k in range(10)]
        doc.add(path(poli(estrella), fill="#1a1a1a"))
    doc.add(sombreado(f'<ellipse cx="{mx + 14}" cy="{my + 14}" rx="50" ry="68" fill="{doc.lineal([(0, "#000", 0), (1, "#000", 0.8)], 0, 0, 1, 1)}"/>', 0.4, 0.8))
    doc.guardar("04c-tapa-palmera-rosario.svg")


# ================================================================= 5. FONDO: VOLUTAS + HUMO
def voluta(doc, cx, cy, R, ang, sentido=1, grosor=34, vueltas=1.25):
    """Voluta ornamental: cinta ancha de borde festoneado que se enrosca.
    Cuerpo claro (piel con grises suaves) y sombra profunda del lado de adentro del rulo."""
    n = 140
    esp = espiral(cx, cy, R, R * 0.14, vueltas, inicio=ang, n=n, sentido=sentido)
    izq0, _ = cinta(esp[:3], lambda t: 5)
    afuera_izq = math.dist(izq0[0], (cx, cy)) > math.dist(esp[0], (cx, cy))

    def w_out(t):
        fr = (5.5 * t) % 1
        return grosor * (1 - t) ** 0.7 * (0.72 + 0.28 * math.sin(math.pi * fr) ** 0.5) + 2.5

    def w_in(t):
        return grosor * 0.28 * (1 - t) + 2

    izq, der = cinta(esp, w_out, w_in) if afuera_izq else cinta(esp, w_in, w_out)
    exterior, interior = (izq, der) if afuera_izq else (der, izq)
    d = poli(izq + der[::-1])
    s = [f'<g filter="url(#sombraCaida)" opacity=".75"><path d="{d}" fill="#000" transform="translate(8 10)"/></g>']
    s.append(path(d, fill=doc.radial([(0, "#3a3a3a"), (0.45, "#9f9a93"), (1, "#ebe6df")], cx, cy, R * 1.1, usuario=True)))
    # sombra del lado de adentro (donde el rulo se mete)
    s.append(sombreado(path(poli(interior + esp[::-1]), fill="#0d0d0d"), 0.75, 0.9))
    s.append(sombreado(path(poli([((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(esp, exterior)] + esp[::-1]), fill="#2a2a2a", extra='opacity=".45"'), 0.5, 0.7))
    # luz sobre el lomo
    s.append(trazo([((a[0] * 0.3 + b[0] * 0.7), (a[1] * 0.3 + b[1] * 0.7)) for a, b in zip(esp[4:100], exterior[4:100])], 5, 1, "#f7f3ed"))
    s.append(path(d, stroke=TINTA, sw=2.8))
    # ojo del rulo
    s.append(f'<circle cx="{f(esp[-1][0])}" cy="{f(esp[-1][1])}" r="{f(grosor * 0.18 + 3)}" fill="#0a0a0a" stroke="{TINTA}" stroke-width="2"/>')
    # dos remates que se desprenden del borde exterior y se enroscan al revés
    for t, k in ((0.08, 0.9), (0.34, 0.6)):
        i = int(t * n)
        p0 = exterior[i]
        tang = (esp[i + 3][0] - esp[i][0], esp[i + 3][1] - esp[i][1])
        tl = math.hypot(*tang) or 1
        tang = (-tang[0] / tl, -tang[1] / tl)
        afuera = ((p0[0] - esp[i][0]), (p0[1] - esp[i][1]))
        al = math.hypot(*afuera) or 1
        afuera = (afuera[0] / al, afuera[1] / al)
        L = R * 0.55 * k
        p1 = (p0[0] + afuera[0] * L * 0.6 + tang[0] * L * 0.3, p0[1] + afuera[1] * L * 0.6 + tang[1] * L * 0.3)
        p2 = (p0[0] + afuera[0] * L * 0.9 + tang[0] * L * 0.9, p0[1] + afuera[1] * L * 0.9 + tang[1] * L * 0.9)
        cur = cubica(p0, p1, p1, p2, 24)
        a0 = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
        cur += espiral(p2[0] + math.cos(a0 - sentido * 1.57) * L * 0.18, p2[1] + math.sin(a0 - sentido * 1.57) * L * 0.18,
                       L * 0.18, 2, 0.8, inicio=a0 + sentido * 1.57, n=16, sentido=-sentido)[1:]
        dd = cinta_d(cur, lambda t_: grosor * 0.45 * k * (1 - t_) ** 0.8 + 1.2)
        s.append(f'<g filter="url(#sombraCaida)" opacity=".7"><path d="{dd}" fill="#000" transform="translate(5 7)"/></g>')
        s.append(path(dd, fill=doc.lineal([(0, "#bdb7b0"), (1, "#ece7e0")], cur[0][0], cur[0][1], cur[-1][0], cur[-1][1], usuario=True), stroke=TINTA, sw=2.2))
    return "".join(s)


def fondo():
    W, H = 760, 1180
    doc = Doc(W, H, "Fondo de unión — volutas ornamentales + humo")
    # negro profundo entre volutas, que se abre en humo gris hacia los bordes
    doc.add(nubes_humo(doc, [(380, 590, 330, 560, 0)], color="#111", op=0.9))
    doc.add(nubes_humo(doc, [(380, 590, 250, 470, 0)], color="#000", op=0.9, filtro="humoFino"))
    vol = [(300, 270, 170, 0.4, 1, 54), (470, 600, 190, 3.6, -1, 58), (290, 920, 170, 5.4, 1, 52),
           (560, 1070, 110, 2.2, -1, 34), (560, 140, 100, 1.5, -1, 32), (150, 590, 90, 5.2, 1, 28)]
    for v in vol:
        doc.add(voluta(doc, *v))
    # mechones de humo gris claro que cruzan entre volutas
    for esp, w in ((cubica((40, 470), (190, 400), (300, 520), (420, 440), 50), 30),
                   (cubica((320, 1170), (390, 1060), (330, 1000), (430, 940), 50), 24),
                   (cubica((740, 760), (640, 800), (660, 720), (560, 740), 40), 22),
                   (cubica((620, 380), (700, 330), (690, 250), (740, 210), 40), 20)):
        doc.add(f'<g filter="url(#humoFino)" opacity=".75">{trazo(esp, w, w * 0.2, "#d9d4cd")}</g>')
    doc.add('<!-- Respiros: las zonas claras sin tinta son piel limpia; el tatuador las ajusta al brazo. -->')
    doc.guardar("05-fondo-volutas-humo.svg")


if __name__ == "__main__":
    os.makedirs(SALIDA, exist_ok=True)
    for fn in (cruz_ornamental, ojo, rosa_codo, tapa_rosa, tapa_manos, tapa_rosario, fondo):
        fn()
        print("ok", fn.__name__)
