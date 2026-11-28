"""Generates a clean studio-style SVG packshot for every product (no internet needed).
To use real photos instead, drop a file named static/products/<product_id>.jpg - the site prefers it automatically."""
from html import escape

def _sh(h, f):
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * f))) for v in (r, g, b))

def _txt(x, y, s, size=20, fill="#fff", op=.9, rot=0):
    return (f'<text x="{x}" y="{y}" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" font-weight="700" font-size="{size}" '
            f'fill="{fill}" opacity="{op}" transform="rotate({rot} {x} {y})">{escape(s)}</text>')

def _lines(label, x, y, w=150, size=22, fill="#fff"):
    words, rows, cur = label.split(), [], ""
    for wd in words:
        if len(cur + wd) * size * .55 > w and cur:
            rows.append(cur.strip())
            cur = ""
        cur += wd + " "
    rows.append(cur.strip())
    return "".join(_txt(x, y + i * (size + 6), r, size, fill, .95) for i, r in enumerate(rows[:4]))

def _draw(kind, c, d, l, b, label):
    G = "url(#g)"
    k = {
     "earbuds": f'<rect x="105" y="205" width="190" height="115" rx="52" fill="{G}"/><path d="M105 255H295" stroke="{d}" stroke-width="3"/><circle cx="200" cy="285" r="6" fill="#8fe3a8"/>'
                f'<g fill="{G}"><ellipse cx="150" cy="105" rx="26" ry="32"/><rect x="141" y="125" width="18" height="62" rx="9"/><ellipse cx="250" cy="105" rx="26" ry="32"/><rect x="241" y="125" width="18" height="62" rx="9"/></g>' + _txt(200, 240, b, 18),
     "speaker": f'<rect x="120" y="80" width="160" height="260" rx="76" fill="{G}"/>' + "".join(f'<line x1="140" y1="{y}" x2="260" y2="{y}" stroke="{d}" stroke-width="3" opacity=".45"/>' for y in range(128, 300, 15)) +
                f'<circle cx="200" cy="105" r="9" fill="{d}"/>' + _txt(200, 322, b, 17),
     "watch": f'<rect x="168" y="30" width="64" height="340" rx="22" fill="{d}"/><rect x="128" y="125" width="144" height="150" rx="40" fill="{G}"/><rect x="140" y="137" width="120" height="126" rx="30" fill="#0d1117"/>'
              f'<path d="M200 200V168M200 200l24 13" stroke="#fff" stroke-width="5" stroke-linecap="round"/><circle cx="200" cy="200" r="5" fill="#f5a623"/><rect x="272" y="170" width="9" height="30" rx="4" fill="{d}"/>',
     "powerbank": f'<rect x="125" y="55" width="150" height="290" rx="24" fill="{G}"/><rect x="170" y="75" width="60" height="9" rx="4" fill="{d}"/>' + "".join(f'<circle cx="{x}" cy="110" r="6" fill="#8fe3a8"/>' for x in (165, 185, 205, 225)) + _txt(200, 230, b, 24, rot=-90),
     "headphones": f'<path d="M105 230C105 70 295 70 295 230" fill="none" stroke="{d}" stroke-width="20" stroke-linecap="round"/><rect x="82" y="195" width="58" height="125" rx="26" fill="{G}"/><rect x="260" y="195" width="58" height="125" rx="26" fill="{G}"/>'
                   f'<rect x="92" y="215" width="14" height="85" rx="7" fill="{d}" opacity=".5"/><rect x="294" y="215" width="14" height="85" rx="7" fill="{d}" opacity=".5"/>',
     "phone": f'<rect x="125" y="35" width="150" height="320" rx="28" fill="{G}"/><rect x="133" y="45" width="134" height="300" rx="21" fill="#0b1220"/><rect x="133" y="45" width="134" height="300" rx="21" fill="url(#scr)"/>'
              f'<circle cx="200" cy="62" r="5" fill="#000"/>' + _txt(200, 215, b, 22) + f'<rect x="270" y="110" width="5" height="40" rx="2" fill="{d}"/>',
     "charger": f'<rect x="140" y="140" width="120" height="130" rx="16" fill="#f4f5f7" stroke="#d5d9de"/><rect x="170" y="108" width="12" height="32" fill="#aab"/><rect x="218" y="108" width="12" height="32" fill="#aab"/>'
                f'<path d="M200 270V320C200 350 120 340 130 300" fill="none" stroke="{d}" stroke-width="9" stroke-linecap="round"/><circle cx="200" cy="205" r="22" fill="{c}"/>' + _txt(200, 212, "65W", 16),
     "tshirt": f'<path d="M145 70L88 105L55 170L100 196L126 164V335H274V164L300 196L345 170L312 105L255 70Q200 118 145 70Z" fill="{G}"/><path d="M145 70Q200 118 255 70" fill="none" stroke="{d}" stroke-width="9"/>' + _txt(200, 215, b, 22),
     "jeans": f'<path d="M128 55H272L292 345H218L200 150L182 345H108Z" fill="{G}"/><path d="M128 55H272V82H128Z" fill="{d}" opacity=".55"/><path d="M200 82V150" stroke="{d}" stroke-width="3"/><rect x="146" y="95" width="34" height="38" rx="6" fill="none" stroke="#e8c97a" stroke-width="2.5" stroke-dasharray="5 3"/>',
     "hoodie": f'<path d="M140 80L75 125L45 255L92 268L122 188V335H278V188L308 268L355 255L325 125L260 80Z" fill="{G}"/><path d="M140 80Q200 20 260 80Q200 135 140 80Z" fill="{d}"/><path d="M130 250H270L286 318H114Z" fill="{d}" opacity=".45"/><path d="M185 118V168M215 118V168" stroke="#fff" stroke-width="4" opacity=".8"/>',
     "sneaker": f'<path d="M45 262Q45 200 105 188L165 158Q210 205 262 216Q345 228 355 272V300H45Z" fill="{G}"/><rect x="40" y="290" width="320" height="30" rx="15" fill="#f4f4f4" stroke="#d6d6d6"/><path d="M178 172L196 196M200 182L218 204M222 192L240 212" stroke="#fff" stroke-width="5" stroke-linecap="round"/><path d="M70 245H320" stroke="{d}" stroke-width="6" opacity=".6"/>',
     "cooker": f'<rect x="105" y="170" width="190" height="150" rx="14" fill="{G}"/><path d="M98 172Q200 70 302 172Z" fill="{l}"/><rect x="178" y="92" width="44" height="22" rx="10" fill="#2b2b2b"/><rect x="62" y="198" width="46" height="20" rx="8" fill="#2b2b2b"/><rect x="292" y="198" width="46" height="20" rx="8" fill="#2b2b2b"/><circle cx="200" cy="140" r="8" fill="#9aa"/>' + _txt(200, 262, b, 22, "#333", .75),
     "mixer": f'<path d="M140 55H262L246 215H156Z" fill="#cfe6f3" fill-opacity=".75" stroke="#9fbccb" stroke-width="3"/><rect x="132" y="42" width="138" height="18" rx="8" fill="{d}"/><rect x="118" y="215" width="166" height="125" rx="20" fill="{G}"/><circle cx="200" cy="275" r="26" fill="#22262c"/><circle cx="200" cy="275" r="6" fill="#aab"/>' + _txt(200, 236, b, 16),
     "bottle": f'<rect x="165" y="35" width="70" height="46" rx="12" fill="{d}"/><rect x="140" y="78" width="120" height="270" rx="42" fill="{G}"/><rect x="152" y="130" width="12" height="180" rx="6" fill="#fff" opacity=".22"/>' + _txt(200, 250, b, 20, rot=-90),
     "lamp": f'<ellipse cx="200" cy="335" rx="75" ry="14" fill="{d}"/><rect x="190" y="150" width="20" height="185" rx="8" fill="#9aa1ab"/><path d="M118 165L160 55H240L282 165Z" fill="{G}"/><path d="M130 165H270" stroke="#fff3c4" stroke-width="10" opacity=".9"/>',
     "kettle": f'<path d="M115 335V195Q115 130 200 130Q285 130 285 195V335Z" fill="{G}"/><path d="M282 168Q348 160 340 245" fill="none" stroke="{d}" stroke-width="16" stroke-linecap="round"/><path d="M120 190L72 125" stroke="{d}" stroke-width="18" stroke-linecap="round"/><rect x="178" y="108" width="44" height="26" rx="12" fill="{d}"/><rect x="95" y="335" width="210" height="18" rx="9" fill="#2a2d33"/>' + _txt(200, 262, b, 20),
     "book": f'<rect x="105" y="40" width="190" height="290" rx="6" fill="{G}"/><rect x="105" y="40" width="18" height="290" rx="4" fill="{d}"/><rect x="295" y="46" width="9" height="278" fill="#efe8d6"/><rect x="135" y="70" width="140" height="3" fill="#fff" opacity=".6"/>' + _lines(label, 205, 130, 135, 22) + f'<rect x="135" y="285" width="60" height="3" fill="#fff" opacity=".6"/>',
     "serum": f'<rect x="150" y="145" width="100" height="200" rx="20" fill="{G}" fill-opacity=".92"/><rect x="185" y="70" width="30" height="78" rx="10" fill="#1d1d1f"/><ellipse cx="200" cy="62" rx="24" ry="30" fill="#2a2a2e"/><rect x="162" y="215" width="76" height="70" rx="6" fill="#fff" opacity=".9"/>' + _txt(200, 245, b, 13, "#333") + _txt(200, 265, "SERUM", 12, "#777"),
     "lipstick": f'<rect x="160" y="195" width="80" height="145" rx="9" fill="#1f1f23"/><rect x="160" y="195" width="80" height="22" fill="#c9a24b"/><path d="M168 195V120L200 82L232 120V195Z" fill="{G}"/><path d="M168 195V150H232V195Z" fill="{d}" opacity=".35"/>',
     "tube": f'<path d="M128 55H272L252 318H148Z" fill="{G}"/><rect x="148" y="318" width="104" height="38" rx="10" fill="#f4f4f4" stroke="#d7d7d7"/><rect x="128" y="45" width="144" height="14" rx="4" fill="{d}"/>' + _txt(200, 175, b, 20) + _txt(200, 205, "FACE WASH", 15, "#fff", .8),
     "jar": f'<rect x="120" y="190" width="160" height="140" rx="20" fill="{G}"/><rect x="112" y="140" width="176" height="56" rx="12" fill="#1f1f23"/><rect x="112" y="186" width="176" height="8" fill="#c9a24b"/>' + _txt(200, 258, b, 18) + _txt(200, 284, "CREAM", 13, "#fff", .75),
     "yogamat": f'<rect x="85" y="135" width="230" height="140" rx="70" fill="{G}"/><ellipse cx="85" cy="205" rx="45" ry="70" fill="{d}"/><ellipse cx="85" cy="205" rx="30" ry="48" fill="{l}"/><ellipse cx="85" cy="205" rx="14" ry="24" fill="{d}"/><path d="M130 135V275" stroke="#fff" stroke-width="3" opacity=".3"/>' + _txt(215, 212, b, 20),
     "dumbbell": f'<rect x="85" y="190" width="230" height="22" rx="8" fill="#9aa1ab"/><rect x="62" y="135" width="40" height="132" rx="12" fill="{G}"/><rect x="298" y="135" width="40" height="132" rx="12" fill="{G}"/><rect x="104" y="150" width="26" height="102" rx="8" fill="{d}"/><rect x="270" y="150" width="26" height="102" rx="8" fill="{d}"/>',
     "football": f'<circle cx="200" cy="195" r="125" fill="#f6f6f6" stroke="#cfcfcf" stroke-width="3"/><polygon points="200,130 238,158 224,203 176,203 162,158" fill="#222"/><polygon points="200,130 200,70 235,82 238,120" fill="{c}" opacity=".85"/><polygon points="162,158 110,150 100,190 140,215 176,203" fill="{c}" opacity=".85"/><polygon points="238,158 290,150 300,190 260,215 224,203" fill="{c}" opacity=".85"/><polygon points="176,203 150,262 190,300 215,285 224,203" fill="#222"/>',
     "bat": f'<g transform="rotate(24 200 200)"><rect x="168" y="30" width="64" height="215" rx="14" fill="#d9b382"/><rect x="168" y="30" width="64" height="215" rx="14" fill="url(#wood)"/><rect x="192" y="240" width="16" height="105" rx="6" fill="#8b5e34"/><rect x="188" y="300" width="24" height="52" rx="8" fill="{c}"/><rect x="176" y="120" width="48" height="60" fill="{c}" opacity=".8"/></g>',
    }
    return k.get(kind, k["tshirt"])

def make_svg(kind, color, brand="", label=""):
    d, l = _sh(color, .72), _sh(color, 1.22)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400"><defs>'
            f'<linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{l}"/><stop offset="1" stop-color="{d}"/></linearGradient>'
            f'<linearGradient id="scr" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{color}" stop-opacity=".9"/><stop offset="1" stop-color="#0b1220"/></linearGradient>'
            f'<linearGradient id="wood" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity=".25"/><stop offset="1" stop-color="#000" stop-opacity=".18"/></linearGradient>'
            f'<radialGradient id="bg" cx=".5" cy=".45" r=".75"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#eceef1"/></radialGradient></defs>'
            f'<rect width="400" height="400" fill="url(#bg)"/><ellipse cx="200" cy="362" rx="115" ry="12" fill="#000" opacity=".13"/>{_draw(kind, color, d, l, brand.upper()[:14], label)}</svg>')
