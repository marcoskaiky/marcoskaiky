"""Gera as figuras animadas do readme em assets/, uma versao por tema.

    pip install fonttools brotli uharfbuzz
    python scripts/figuras.py

So SVG + CSS/SMIL: o GitHub bloqueia JavaScript em imagem. O estado sem animacao
e sempre o quadro final, entao quem pede menos movimento ve a figura pronta.
"""

from __future__ import annotations

import base64
import html
import io
import random
import re
import tempfile
import urllib.request
from pathlib import Path

import uharfbuzz as hb
from fontTools import subset
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

OUT = Path(__file__).resolve().parent.parent / "assets"

# Cores do portfolio (pagina e secoes .dark); --paper e o fundo do proprio GitHub
THEMES = {
    "": "--on:#0a0a0a;--ink:#0a0a0a;--text:#3d3d3d;--faint:#6b6b6b;--line:#d4d4d4;--grid:#c4c4c4;--paper:#fff",
    "-dark": "--on:#fafafa;--ink:#fafafa;--text:#cfcfcf;--faint:#959595;--line:#3a3a3a;--grid:#4a4a4a;--paper:#0d1117",
}

# --------------------------------------------------------------------------
# Fontes: Geist e Geist Mono (OFL), embutidas so com os caracteres usados
# --------------------------------------------------------------------------
FONT_URL = "https://github.com/google/fonts/raw/main/ofl/{0}/{1}%5Bwght%5D.ttf"
FACES = {"t": ("Geist", 600), "m": ("GeistMono", 500)}


def download(url: str, name: str) -> Path:
    cached = Path(tempfile.gettempdir()) / name
    if not cached.exists():
        cached.write_bytes(urllib.request.urlopen(url, timeout=60).read())
    return cached


def load_font(name: str, weight: int) -> TTFont:
    cached = download(FONT_URL.format(name.lower(), name), f"{name}-wght.ttf")
    # sem carimbo de hora, a mesma entrada gera sempre os mesmos bytes (git diff limpo)
    return instantiateVariableFont(TTFont(cached, recalcTimestamp=False), {"wght": weight})


def font_face(css_class: str, chars: str) -> str:
    font = load_font(*FACES[css_class])
    options = subset.Options(flavor="woff2", layout_features=["kern"], hinting=False)
    options.drop_tables += ["meta"]
    sub = subset.Subsetter(options)
    sub.populate(text=chars)
    sub.subset(font)
    font.flavor = "woff2"
    buf = io.BytesIO()
    font.save(buf)
    data = base64.b64encode(buf.getvalue()).decode()
    return f"@font-face{{font-family:{css_class};src:url(data:font/woff2;base64,{data})}}"


# --------------------------------------------------------------------------
# Base comum
# --------------------------------------------------------------------------
BASE_CSS = """
text{fill:var(--ink)}
.t{font:600 34px t;letter-spacing:-.045em}.m{font:500 11px m}
.f{fill:var(--faint)}.e{text-anchor:end}.up{letter-spacing:.08em}.k{fill:var(--ink)}
"""
CALM_CSS = "@media(prefers-reduced-motion:reduce){*{animation:none!important}.mov{display:none}.fix{display:inline!important}}.fix{display:none}"


def write(name: str, w: int, h: int, alt: str, css: str, body: str) -> None:
    chars = "".join(sorted(set(html.unescape(re.sub(r"<[^>]+>", "", body))) - {"\n"}))
    used = [c for c in FACES if re.search(rf'<text class="{c}\b', body)]
    fonts = "".join(font_face(c, chars) for c in used)
    for suffix, colors in THEMES.items():
        path = OUT / f"{name}{suffix}.svg"
        path.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="{alt}">'
            f"<style>{fonts}:root{{{colors}}}{BASE_CSS}{css}{CALM_CSS}</style>\n{body}\n</svg>\n",
            encoding="utf-8", newline="\n",
        )
        print(f"  {path.name:20} {path.stat().st_size / 1024:5.1f} KB")


# --------------------------------------------------------------------------
# Topo: os pontos da fonte nascem espalhados, viram contorno e depois texto
# --------------------------------------------------------------------------
def hero() -> None:
    w, h, base, size = 846, 216, 146, 98
    font = load_font("Geist", 600)
    raw = io.BytesIO()
    font.save(raw)
    buf = hb.Buffer()
    buf.add_str("Software Engineer")
    buf.guess_segment_properties()
    hb.shape(hb.Font(hb.Face(raw.getvalue())), buf, {"kern": True, "liga": False})

    glyphs, glyf, order = font.getGlyphSet(), font["glyf"], font.getGlyphOrder()
    k = size / font["head"].unitsPerEm
    solid = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
    contours: list[list[tuple[float, float, int]]] = []
    x = 2 - glyf["S"].xMin * k  # a tinta do S encosta na margem, sem cortar os pontos
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        name = order[info.codepoint]
        glyphs[name].draw(TransformPen(solid, (k, 0, 0, -k, x, base)))
        coords, ends, flags = glyf[name].getCoordinates(glyf)
        start = 0
        for end in ends:
            contours.append([(x + px * k, base - py * k, on & 1)
                             for (px, py), on in zip(coords[start:end + 1], flags[start:end + 1])])
            start = end + 1
        x += (pos.x_advance - 55) * k  # -.055em, o mesmo espacamento do h1 do portfolio

    outline = solid.getCommands()
    drawn = "".join(f'<path pathLength="1" d="{c}Z"/>' for c in outline.split("Z") if c)
    cage = "".join("M" + "L".join(f"{a:.1f} {b:.1f}" for a, b, _ in c) + "Z" for c in contours)
    rnd = random.Random(44)
    points = [p for c in contours for p in c]
    dots = "".join(
        f'<path class="{"q" if on else "r"} d{rnd.randrange(8)}" '
        f'style="--x:{rnd.uniform(8, w - 8) - a:.0f}px;--y:{rnd.uniform(8, h - 8) - b:.0f}px" '
        f'd="M{a:.1f} {b:.1f}h.01"/>'
        for a, b, on in points
    )

    metrics = font["OS/2"]
    guides = "".join(
        f'<path d="M0 {base - v * k:.1f}H{w}"/>' for v in (metrics.sCapHeight, metrics.sxHeight, 0))
    guide_labels = "".join(
        f'<text class="m f e s" x="{w}" y="{base - v * k - 5:.1f}">{v}</text>'
        for v in (metrics.sCapHeight, metrics.sxHeight, 0))

    band = 132  # largura do raio-x
    intro = f'<animate attributeName="x" values="0;0;{w}" keyTimes="0;.72;1" dur="4.6s"/>' \
            f'<set attributeName="width" to="{w}" dur="4.6s"/>'
    scan = f'<animate {{}}attributeName="x" from="{-band}" to="{w}" begin="8s;lente.end+6s" dur="5.5s"/>'
    lens = f'x="{w}" width="{band}" height="{h}"'

    css = f"""
.up{{font-size:12px}}
.g path{{stroke:var(--line);stroke-width:.75}}
.cage{{fill:none;stroke:var(--faint);stroke-width:.5;opacity:.7;animation:on .6s 2.3s both}}
.draw path{{fill:none;stroke:var(--ink);stroke-width:1;stroke-dasharray:1;animation:draw 1.1s 2.3s cubic-bezier(.6,0,.2,1) both}}
.q,.r{{stroke:var(--ink);fill:none;animation:fly 1.5s cubic-bezier(.7,0,.15,1) both}}
.q{{stroke-width:3.2;stroke-linecap:square}}.r{{stroke-width:2.4;stroke-linecap:round;opacity:.75}}
{"".join(f".d{i}{{animation-delay:{.55 + i * .06:.2f}s}}" for i in range(8))}
.edge{{stroke:var(--ink);stroke-width:1}}
.st{{animation:on .5s both}}.st2{{animation-delay:2.3s}}.st3{{animation-delay:3.4s}}
@keyframes fly{{from{{transform:translate(var(--x),var(--y))}}}}
@keyframes draw{{from{{stroke-dashoffset:1}}to{{stroke-dashoffset:0}}}}
@keyframes on{{from{{opacity:0}}}}
@media(max-width:520px){{.s{{display:none}}.up{{font-size:25px;transform:translateY(5px)}}.step{{font-size:23px}}}}
"""
    body = f"""<defs>
<pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="12" cy="12" r="1" fill="var(--grid)"/></pattern>
<radialGradient id="fade" cx=".7" cy=".55" r=".6"><stop offset=".25" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<mask id="veil"><rect width="{w}" height="{h}" fill="url(#fade)"/></mask>
<path id="solid" d="{outline}"/>
<mask id="out" maskUnits="userSpaceOnUse" x="0" y="0" width="{w}" height="{h}"><rect width="{w}" height="{h}" fill="#fff"/><rect {lens}>{intro}{scan.format('id="lente" ')}</rect></mask>
<clipPath id="in"><rect {lens}>{intro}{scan.format("")}</rect></clipPath>
</defs>
<rect width="{w}" height="{h}" fill="url(#grid)" mask="url(#veil)"/>
<rect class="k" x="0" y="11" width="8" height="8"/><text class="m up" x="18" y="19">MARCOS KAIKY</text>
<g class="g">{guides}</g>{guide_labels}
<use class="fix k" href="#solid"/>
<g class="mov"><g mask="url(#out)"><use class="k" href="#solid"/></g>
<g clip-path="url(#in)"><path class="cage" d="{cage}"/><g class="draw">{drawn}</g>{dots}</g>
<path class="edge" d="M0 28V188" transform="translate({w + 9} 0)"><animateTransform attributeName="transform" type="translate" values="-9 0;-9 0;{w} 0" keyTimes="0;.72;1" dur="4.6s"/><animateTransform attributeName="transform" type="translate" from="{-band} 0" to="{w} 0" begin="8s;lente.end+6s" dur="5.5s"/></path>
<path class="edge" d="M0 28V188" transform="translate({w + 9} 0)"><animateTransform attributeName="transform" type="translate" from="0 0" to="{w + band} 0" begin="8s;lente.end+6s" dur="5.5s"/></path></g>
<text class="m step" x="0" y="210"><tspan class="st">dados</tspan><tspan class="f st st2"> → </tspan><tspan class="st st2">estrutura</tspan><tspan class="f st st3"> → </tspan><tspan class="st st3">software</tspan></text>"""
    print(f"topo: {len(points)} pontos, {len(contours)} contornos")
    write("topo", w, h, "Marcos Kaiky, Software Engineer", css, body)


# --------------------------------------------------------------------------
# Stack: vista explodida, da tela a nuvem
# --------------------------------------------------------------------------
ICON_URL = "https://cdn.jsdelivr.net/npm/simple-icons@13.21.0/icons/{0}.svg"  # CC0
OWN_ICONS = {  # conceitos sem marca, no mesmo traco cheio de 24x24
    "rag": "M4 1.5a3.5 3.5 0 0 1 3.3 2.34L14.4 8.1A5 5 0 0 1 23 12a5 5 0 0 1-8.6 3.9l-7.1 4.26A3.5 3.5 0 1 1 6.27 17.84L13 13.2V13H7.34a3.5 3.5 0 1 1 0-2H13v-.2L6.27 6.16A3.5 3.5 0 1 1 4 1.5Z",
    "agentes": "M12 1a11 11 0 0 1 9.53 5.5L24 5v8h-7.5l2.9-2.7A8 8 0 1 0 19.75 14h3.06A11 11 0 1 1 12 1Zm0 7.5a3.5 3.5 0 1 1 0 7 3.5 3.5 0 0 1 0-7Z",
    "pgvector": "M13 1h10v10h-3V6.12L8.85 17.27a4 4 0 1 1-2.12-2.12L17.88 4H13Z",
}
LAYERS = [
    ("tela", [("JavaScript", "javascript"), ("Vue 3", "vuedotjs"), ("React e React Native", "react")]),
    ("api", [("Node.js", "nodedotjs"), ("NestJS", "nestjs"), ("TypeScript", "typescript"), ("Java", "openjdk"),
             ("Spring Boot", "springboot"), ("PHP", "php")]),
    ("ia", [("Python", "python"), ("RAG", "rag"), ("Agentes", "agentes"), ("OpenCV", "opencv"), ("MediaPipe", "mediapipe")]),
    ("banco", [("PostgreSQL", "postgresql"), ("pgvector", "pgvector"), ("MySQL", "mysql"), ("Oracle", "oracle")]),
    ("nuvem", [("AWS Lambda", "awslambda"), ("Docker", "docker"), ("Kubernetes", "kubernetes"), ("Git", "git")]),
]
SIDE, PITCH, CX, TOP = 134, 56, 126, 12  # placa, distancia entre placas, eixo e topo


def icon(slug: str) -> str:
    if slug in OWN_ICONS:
        return f'<path d="{OWN_ICONS[slug]}"/>'
    source = download(ICON_URL.format(slug), f"simple-icons-{slug}.svg").read_text(encoding="utf-8")
    d = re.search(r' d="([^"]+)"', source).group(1)
    if slug != "mysql":
        return f'<path d="{d}"/>'
    # so o golfinho (primeiro e ultimo contornos): o nome escrito no icone some neste tamanho
    whole, dolphin = RecordingPen(), SVGPathPen(None, ntos=lambda v: f"{v:.2f}")
    parse_path(d, whole)
    starts = [i for i, (op, _) in enumerate(whole.value) if op == "moveTo"]
    for op, args in whole.value[:starts[1]] + whole.value[starts[-1]:]:
        getattr(dolphin, op)(*args)
    return f'<path transform="scale(2.44) translate(-14.17 -3.77)" d="{dolphin.getCommands()}"/>'


def spot(u: float, v: float) -> tuple[float, float]:
    """Ponto (u, v) da placa em coordenadas de tela, na projecao isometrica."""
    return .866 * (u - v), .5 * (u + v)


def box(u: float, v: float, a: float, b: float) -> str:
    """Bloco de lado a e altura b apoiado na placa, com a face direita cheia."""
    x, y = spot(u, v)
    r, q = .866 * a, a / 2
    return (f'<path class="s1" d="M{x - r:.1f} {y - b:.1f}l{r:.1f} {-q}l{r:.1f} {q}v{b}l{-r:.1f} {q}l{-r:.1f} {-q}z'
            f'm0 0l{r:.1f} {q}v{b}"/><path class="s2" d="M{x:.1f} {y - b + q:.1f}l{r:.1f} {-q}v{b}l{-r:.1f} {q}z"/>')


def drum(u: float, v: float) -> str:
    x, y = spot(u, v)
    return (f'<path class="s1" d="M{x - 13:.1f} {y - 15:.1f}v15a13 7.5 0 0 0 26 0v-15"/>'
            f'<ellipse class="s2" cx="{x:.1f}" cy="{y - 15:.1f}" rx="13" ry="7.5"/>')


def layer_art(name: str) -> str:
    """Desenho de cada placa. Das de baixo so aparece o L da frente, entao tudo fica la."""
    flat = '<g transform="matrix(.866 .5 -.866 .5 0 0)">{}</g>'.format
    edge = [(110, 24), (110, 67), (24, 110), (67, 110), (110, 110)]
    if name == "tela":
        bars = "".join(f'<rect class="bar" style="--n:{i}" x="{50 + i * 11.5}" y="{116 - n}" width="7.5" height="{n}"/>'
                       for i, n in enumerate((26, 44, 34, 58, 50, 76)))
        dots = "".join(f'<circle class="k" cx="{17 + i * 8}" cy="17" r="2.2"/>' for i in range(3))
        return flat(f'<path class="s1" d="M9 9H125V125H9zM9 25H125M40 25V125M17 38H32M17 48H32M17 58H27"/>{dots}{bars}')
    if name == "api":
        return flat('<path class="s1" d="M110 24V110H24"/>') + "".join(box(u, v, 22, 6) for u, v in edge)
    if name == "ia":
        nodes = [(98, 10), (120, 24), (101, 42), (121, 62), (99, 78), (122, 98), (104, 116), (84, 100), (66, 121), (48, 99), (28, 119), (12, 98)]
        links = "".join(f"M{a} {b}L{c} {d}" for step in (1, 2) for (a, b), (c, d) in zip(nodes, nodes[step:]))
        return flat(f'<path class="s1" d="{links}"/>' + "".join(
            f'<circle class="k" cx="{u}" cy="{v}" r="{4.6 if i % 3 else 6.2}"/>' for i, (u, v) in enumerate(nodes)))
    if name == "banco":
        return "".join(drum(u, v) for u, v in edge)
    return "".join(box(u, v, 17, 15) for u, v in edge)


def stack() -> None:
    w, h, x0 = 846, 384, 284
    half = .866 * SIDE
    plates, rows = [], []
    for i, (name, techs) in enumerate(LAYERS):
        y = TOP + i * PITCH
        plates.append(
            f'<g class="lv" style="--i:{i}"><g class="L h{i}" transform="translate({CX} {y})">'
            f'<path class="s1" d="M{-half:.1f} {SIDE / 2}v5L0 {SIDE + 5}L{half:.1f} {SIDE / 2 + 5}v-5L0 0z"/>'
            f'<path class="s1" d="M{-half:.1f} {SIDE / 2}L0 {SIDE}L{half:.1f} {SIDE / 2}"/>{layer_art(name)}</g></g>')
        line, x = y + SIDE / 2, float(x0)
        items = ""
        for j, (label, slug) in enumerate(techs):
            items += (f'<g class="ic" style="--x:{x:.1f}px;--y:{line + 19}px;--m:{x0 + 8 + j * 92}px">{icon(slug)}</g>'
                      f'<text class="m nm" x="{x + 25:.1f}" y="{line + 32}">{label}</text>')
            x += 25 + len(label) * 7.2 + 13
        tag = len(name) * 7.5 + 12
        rows.append(
            f'<g class="row" style="--i:{i}"><path class="rule" d="M{CX + half:.1f} {line}H{w}"/>{items}'
            f'<g class="L tag h{i}"><rect x="{w - tag:.1f}" y="{line + 18}" width="{tag:.1f}" height="19" fill="var(--chip)"/>'
            f'<text class="m e up" x="{w - 5.2}" y="{line + 31.5}">{name.upper()}</text></g></g>')

    guides = "".join(f'M{CX + d * half:.1f} {TOP + SIDE / 2}v{4 * PITCH}' for d in (-1, 1))
    front = TOP + SIDE + 5
    css = f"""
:root{{--a:var(--on);--b:var(--paper)}}
.L{{--ink:var(--a);--plate:var(--b);--chip:transparent}}
.s1{{fill:var(--plate);stroke:var(--ink);stroke-width:1.1;stroke-linejoin:round}}.s2{{fill:var(--ink);stroke:var(--ink);stroke-width:1.1;stroke-linejoin:round}}
.L .k,.bar{{fill:var(--ink)}}.L text{{fill:var(--ink)}}.tag{{--a:var(--faint)}}
.rule{{stroke:var(--line)}}.dash{{fill:none;stroke:var(--faint);stroke-dasharray:2 4}}
.nm{{font-size:12px;fill:var(--text)}}.ic{{fill:var(--ink);transform:translate(var(--x),var(--y)) scale(.75)}}
.lv{{animation:open 1.5s .7s cubic-bezier(.7,0,.15,1) both}}.row{{animation:on .5s calc(1.6s + var(--i)*.13s) both}}.dash{{animation:on .5s 2.1s both}}
.bar{{transform-box:fill-box;transform-origin:50% 100%;animation:grow 9s 2.8s infinite both}}
.cube{{animation:trip 9s 2.8s infinite both}}
.h0{{animation:h0 9s 2.8s infinite}}.h1{{animation:h1 9s 2.8s infinite}}.h2{{animation:h2 9s 2.8s infinite}}.h3{{animation:h3 9s 2.8s infinite}}
@keyframes open{{from{{transform:translateY(calc(var(--i)*-{PITCH - 7}px))}}}}
@keyframes on{{from{{opacity:0}}}}
@keyframes trip{{0%,6%{{transform:none}}12%,20%{{transform:translateY({PITCH}px)}}26%,34%{{transform:translateY({2 * PITCH}px)}}40%,52%{{transform:translateY({3 * PITCH}px)}}66%,100%{{transform:none}}}}
@keyframes grow{{0%{{transform:none}}4%,66%{{transform:scaleY(.12)}}76%,100%{{transform:none}}}}
""" + "".join(
        f"@keyframes h{i}{{0%,{a}%,{b}%,100%{{--ink:var(--a);--plate:var(--b);--chip:transparent}}{a + .1}%,{b - .1}%{{--ink:var(--b);--plate:var(--a);--chip:var(--a)}}}}"
        for i, (a, b) in enumerate(((66, 76), (12, 20), (26, 34), (40, 52)))) + """
@media(max-width:520px){.nm,.tag,.sub{display:none}.ic{transform:translate(var(--m),calc(var(--y) - 9px)) scale(1.5)}.t{font-size:46px}}
"""
    body = (
        f'<text class="t" x="{x0 - 2}" y="46">Stack</text><text class="m f sub" x="{w}" y="45" text-anchor="end">vista explodida, da tela à nuvem</text>'
        f'<path class="dash" d="{guides}"/>{"".join(rows)}{"".join(reversed(plates))}'
        f'<path class="dash" d="M{CX} {front}V{front + 4 * PITCH - 5}"/>'
        f'<g class="cube"><g class="L" transform="translate({CX} {front - 5})">{box(0, 0, 9, 9)}</g></g>')
    write("stack", w, h, "Stack em camadas: " + "; ".join(f"{n}: {', '.join(t for t, _ in ts)}" for n, ts in LAYERS), css, body)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    hero()
    stack()
