#!/usr/bin/env python3
"""Build the v2 edit decision list (EDL) for the horizontal summary.

Everything is computed here (cloud): ranges, transitions, output-time effects and the
ASS file (subtitles + stickers). The Mac only cuts and renders.
"""
import json, re, sys

W = json.load(open(sys.argv[1]))
_FIX = {"ronal?": "Arnold?", "Jeta.": "neta.", "jaubiana.": "hawaiana.", "suaderas,": "sudaderas,", "serie": "Series", "SS": "S", "series": "Series", "s": "S",
        "play": "Play", "xbox": "Xbox", "serpente": "serpiente", "ensestar": "encestar", "sumisión": "misión", "gt5.": "GTA V.", "dolente": "dolió",
        "psicopata": "psicópata", "taconeot": "tacón", "tiktok": "TikTok", "tiktok,": "TikTok,", "Selda": "Zelda", "pido,": "pedo,", "pido.": "pedo.",
        "esperas,": "espérate,", "futa": "", "mía,": "", "alcanzamos,": "alcanzamos,", "gondiar,": "gorrear,", "algetado": "", "tacun": "tacón", "algunas": "alguna de", "guidores": "seguidores", "Abre": "Habrá", "demonetizar": "monetizar"}
_PATCH = {(1215.8, "la"): "", (1527.1, "Apen,"): "", (1527.5, "dejo,"): "", (1527.7, "pero"): "", (1527.7, "tengo"): "", (1527.9, "que..."): "", (6154.5, "llegamos"): "lleguemos", (6708.6, "meta"): "neta", (6576.6, "vi"): "bien", (6153.6, "un"): "", (6153.8, "sitio"): "", (4038.3, "que"): "está", (4038.5, "doble"): "", (2738.2, "presión"): "presión", (2737.9, "el"): "la", (2017.2, "red"): "Red", (2017.4, "de"): "Dead", (6319.2, "by"): "Vice", (6319.4, "city"): "City", (6319.6, "by"): "Vice", (6322.3, "city"): "City", (1245.1, "mayami,"): "Miami,", (7124.8, "ser"): "hacer", (7121.4, "ser"): "hacer", (7122.1, "ser"): "hacer", (2175.2, "si"): "sí,", (1606.0, "en"): "en"}
for _w in W:
    for (_t, _o), _n in _PATCH.items():
        if abs(_w["s"] - _t) < 0.06 and _w["w"] == _o: _w["w"] = _n
_DEL = []
W = [_w for _w in W if not any(a <= _w["s"] <= b for a, b in _DEL)]
for _w in W:
    if _w["w"] in _FIX: _w["w"] = _FIX[_w["w"]]
W = [_w for _w in W if _w["w"]]
OUT = sys.argv[2]
T = 0.40          # xfade length
LEAD = 0.35       # J-cut audio lead
MEME_LEN = 2.08

# ---------------------------------------------------------------- ranges
# (a, b, keep)  keep=1 -> no dead-air trimming;  ("seg", [[a,b],...]) -> exact segments
CH = [
 [(71.0, 74.8, 0), (100.0, 108.9, 0), (160.85, 168.1, 1), (266.0, 276.4, 0)],
 [(390.5, 392.0, 0), (522.2, 526.8, 0), (939.6, 945.3, 0), (995.7, 1001.4, 0), (1215.0, 1224.2, 1), (1228.5, 1230.2, 1)],
 [(1515.3, 1547.2, 0), (1565.6, 1571.7, 0), (1590.0, 1606.0, 0), (1629.6, 1643.0, 0), (1654.2, 1662.0, 0), (1684.0, 1687.5, 0), (1700.8, 1706.3, 0)],
 [(2045.05, 2049.8, 0), (2050.5, 2057.5, 0), (2063.0, 2068.6, 0), (2193.0, 2201.3, 1), (2208.7, 2210.3, 1), (2225.4, 2236.0, 0),
  (2239.4, 2241.0, 1), (2251.2, 2253.6, 0), (2261.0, 2266.0, 0), "MEME", (2274.3, 2281.0, 0)],
 [(2323.2, 2333.3, 0), (2423.3, 2427.5, 0), (2431.9, 2434.3, 0), (2455.3, 2463.0, 0), (2506.7, 2509.9, 0), (2515.7, 2525.2, 0),
  (2562.1, 2566.8, 0), (2649.1, 2655.6, 0)],
 [(2731.6, 2736.9, 0), (2840.1, 2851.7, 0), (2880.0, 2885.3, 0), (2889.5, 2891.3, 0), (2985.8, 2997.7, 0), (3010.7, 3014.5, 1), (3071.1, 3075.0, 0), (3297.7, 3306.4, 0)],
 [(3424.7, 3427.7, 0), (3516.3, 3522.0, 0), (3580.3, 3590.0, 0), (3633.2, 3638.9, 0), (3642.3, 3644.0, 0), (3663.1, 3664.4, 0), (3701.5, 3726.0, 0),
  (3950.2, 3955.5, 0), (4012.6, 4015.3, 0), (4019.8, 4028.0, 1)],
 [(4169.8, 4178.4, 0), (4269.7, 4272.7, 0), (4554.5, 4565.2, 0), (4577.0, 4585.4, 0), (4640.1, 4653.3, 0), (4684.1, 4688.6, 0), (4748.8, 4752.4, 1),
  (4755.5, 4761.9, 1), (4762.7, 4769.8, 0), (4772.3, 4780.0, 0), (4790.3, 4801.0, 0)],
 [(4857.3, 4876.9, 0), (4877.4, 4889.0, 0), (5200.3, 5208.8, 0), (5299.0, 5305.2, 1), (5336.7, 5338.0, 0), (5443.6, 5447.2, 1), (5467.3, 5472.3, 0), (5476.6, 5483.6, 1), (5513.3, 5518.3, 0)],
 [(5758.4, 5766.0, 0), (5778.6, 5791.6, 0), (5802.4, 5803.6, 0), (5809.3, 5815.0, 0), (5823.3, 5828.0, 0), (5921.9, 5927.4, 0), (5939.4, 5944.2, 0)],
 [(6108.65, 6111.8, 0), (6128.0, 6135.1, 0), (6142.7, 6155.4, 0), (6330.5, 6336.6, 1), (6407.6, 6411.3, 0), (6438.6, 6445.2, 0), (6465.6, 6471.4, 0), (6477.7, 6485.3, 0),
  (6493.4, 6499.7, 0), (6506.85, 6512.5, 0), (6522.8, 6526.6, 0), (6553.1, 6558.6, 1), (6561.4, 6566.0, 1), (6574.9, 6578.1, 0), (6587.6, 6588.3, 0), (6640.7, 6647.5, 1), (6660.0, 6663.8, 0), (6707.6, 6720.8, 0),
  (6775.7, 6778.6, 0), (6782.6, 6785.4, 0), (6788.0, 6802.0, 0), (6931.8, 6933.8, 0), (6935.8, 6940.0, 0), (6962.2, 6968.4, 0), (7031.1, 7034.2, 0),
  (7038.5, 7048.5, 0)],
]
XF = ["slideleft", "circleopen", "smoothleft", "wipeleft", "fadewhite", "radial", "slideright", "circleclose"]


def tighten(a, b, pad_in=0.12, pad_out=0.25, max_gap=0.7):
    ws = [w for w in W if w["s"] >= a - 0.05 and w["s"] < b and w["e"] <= b + 0.3]
    if not ws:
        return [[a, b]]
    groups, cur = [], [ws[0]]
    for w in ws[1:]:
        if w["s"] - cur[-1]["e"] > max_gap:
            groups.append(cur); cur = []
        cur.append(w)
    groups.append(cur)
    out = []
    for g in groups:
        s0 = max(a, g[0]["s"] - pad_in); e0 = min(b, g[-1]["e"] + pad_out)
        if e0 - s0 > 0.25:
            if out and s0 - out[-1][1] < 0.12:
                out[-1][1] = e0
            else:
                out.append([round(s0, 3), round(e0, 3)])
    return out


# ---------------------------------------------------------------- effects (VOD time)
Z_CENTER = (288, 162, 1344, 756)
EFFECTS = [
 ("sticker", 73.4, 74.8, "HOLA GENTE DE TIKTOK"), ("sticker", 106.5, 108.9, "LA MISIÓN MÁS IMPORTANTE"), ("sfx", 107.8, None, ("angels", 0.4, 2.0)),
 ("cam", 160.5, 168.1, None), ("sfx", 167.6, None, ("bowomp", 0.5, None)),
 ("sticker", 268.2, 270.0, "1,000 ESPECTADORES"), ("sfx", 268.5, None, ("cheer", 0.45, None)),
 ("sticker", 941.8, 945.3, "YA ES UNA COPA"), ("sticker", 996.1, 997.5, "¿ALAN EDUARDO?"), ("sfx", 997.0, None, ("bonk", 0.5, None)),
 ("sfx", 1229.5, None, ("sad", 0.5, None)), ("sticker", 1638.4, 1642.3, "CAMISA HAWAIANA"),
 ("sticker", 2045.05, 2049.8, "UBICACIÓN: EL TACÓN"), ("sticker", 2063.6, 2068.6, "EL PLAN: 1. IR  2. ASUSTARNOS  3. IRNOS"),
 ("sfx", 2200.2, None, ("punch", 0.6, None)), ("cam", 2208.7, 2210.3, None),
 ("sticker", 2251.6, 2253.6, "DINERO PARA EL TACÓN"), ("sfx", 2252.5, None, ("coin", 0.5, None)),
 ("sticker", 2329.0, 2333.3, "ME DAN MIEDO LAS MUJERES"), ("cam", 2328.9, 2333.3, None),
 ("sticker", 2425.3, 2426.9, "JASON, MI DOLOR"), ("sticker", 2461.7, 2463.0, "UN SHOT DE TEQUILA"), ("sfx", 2462.0, None, ("yessir", 0.45, 1.8)),
 ("sticker", 2516.0, 2518.2, "NI ME ALCANZA"), ("sfx", 2524.6, None, ("sad", 0.5, None)), ("cam", 2522.4, 2525.2, None),
 ("sticker", 2563.8, 2565.0, "CULPEN AL JUEGO"), ("sticker", 2650.5, 2655.4, "META: 200 FOLLOWERS = FIESTA EN EL TACÓN"), ("sfx", 2654.0, None, ("jackpot", 0.5, None)),
 ("sticker", 2735.3, 2736.9, "AUTISTA Y POBRE"), ("sfx", 2736.0, None, ("bowomp", 0.5, None)),
 ("sticker", 2847.5, 2849.1, "OBRA PÚBLICA DE MÉXICO"), ("sticker", 2883.7, 2885.0, "100 DE LA DE LIMÓN"), ("sfx", 2884.0, None, ("coin", 0.5, None)),
 ("cam", 3010.7, 3015.0, None), ("sticker", 3520.4, 3522.0, "VERDE CASA MEXICANA"), ("zoom", 3583.0, 3588.0, Z_CENTER),
 ("sfx", 3664.0, None, ("bonk", 0.5, None)), ("sticker", 3717.4, 3721.8, "LE CONTÉ MAL"), ("sfx", 3718.5, None, ("awkward", 0.5, None)),
 ("sticker", 4026.3, 4028.0, "¡ENCESTÉ!"), ("sfx", 4027.0, None, ("cheer", 0.45, None)),
 ("sticker", 4174.6, 4178.4, "¿A QUIÉN LE VENDO MIS DROGAS?"),
 ("sticker", 4559.2, 4561.5, "EL TIKTOK PEGÓ"), ("cam", 4554.5, 4565.2, None), ("sfx", 4560.3, None, ("angels", 0.4, 2.0)),
 ("sticker", 4686.3, 4688.4, "UNA FUSCA DE LAS BUENAS"), ("sfx", 4686.5, None, ("yessir", 0.45, 1.8)),
 ("sticker", 4765.6, 4769.8, "UN SIMPLE JOVEN CITADINO"), ("sticker", 4800.4, 4801.0, "GAJES DEL OFICIO"), ("sfx", 4800.5, None, ("sad", 0.5, None)),
 ("sticker", 4863.4, 4864.4, "BONNIE & CLYDE"), ("sticker", 5477.2, 5483.6, "¡TIBURÓN!"), ("sfx", 5477.9, None, ("aneurysm", 0.4, None)),
 ("sticker", 5789.9, 5791.5, "$2,400"), ("sfx", 5790.0, None, ("jackpot", 0.5, None)),
 ("sticker", 5926.6, 5927.4, "EL SUEÑO AMERICANO"), ("sticker", 5942.5, 5944.2, "JASON ES MEXICANO"),
 ("sticker", 6110.3, 6111.8, "SÍ FLOTA"), ("sticker", 6133.6, 6135.1, "NI EN LA VIDA REAL ME TRATO TAN BONITO"),
 ("sticker", 6410.3, 6411.3, "¿PSICÓPATA?"), ("sticker", 6151.7, 6155.4, "200 FOLLOWERS = FIESTA EN EL TACÓN"), ("sticker", 6708.1, 6711.4, "SE ATASCA LA PALANCA"), ("sfx", 6439.5, None, ("fall", 0.5, None)), ("sticker", 6494.8, 6497.0, "NÁUFRAGO"),
 ("sfx", 6555.4, None, ("aneurysm", 0.4, None)), ("sticker", 6555.4, 6558.6, "¡COCODRILO!"), ("cam", 6553.1, 6558.6, None),
 ("sticker", 6643.9, 6646.0, "¿OSOS?"), ("sfx", 6644.0, None, ("wow", 0.5, 2.0)),
 ("sticker", 6963.4, 6964.0, "POR FIN"), ("sfx", 6963.5, None, ("cheer", 0.45, None)), ("sticker", 7041.6, 7043.0, "MAÑANA: EL TACÓN"),
]

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Poppins,58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,1,0,0,0,100,100,1,0,1,6,3,5,60,60,0,1
Style: Stk,Poppins,110,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,2,0,1,10,0,5,60,60,0,1
Style: Card,Poppins,64,&H00FFFFFF,&H00FFFFFF,&H00000000,&HB4000000,1,1,0,0,100,100,1,0,3,22,0,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
YEL = r"{\c&H00E5FF&}"; WHT = r"{\c&HFFFFFF&}"


def ts(t):
    t = max(t, 0)
    return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"


def chunk(ws, max_words=4, max_chars=26, max_gap=0.6):
    out, cur = [], []
    for w in ws:
        if cur and (len(cur) >= max_words or len(" ".join(x["w"] for x in cur + [w])) > max_chars
                    or w["s"] - cur[-1]["e"] > max_gap or w.get("k") != cur[-1].get("k") or re.search(r"[.!?]$", cur[-1]["w"])):
            out.append(cur); cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


plan = {"T": T, "LEAD": LEAD, "chapters": []}
grand = 0.0
for ci, ranges in enumerate(CH):
    items = []          # each: {"kind":"vod"/"meme","segs":[...], "trans":type|None, "lead":bool}
    prev_end = None; k = 0
    for r in ranges:
        if r == "MEME":
            items.append({"kind": "meme", "segs": [[0, MEME_LEN]], "trans": None, "lead": False})
            prev_end = None
            continue
        if r[0] == "seg":
            segs = r[1]
        else:
            a, b, keep = r
            segs = [[a, b]] if keep else tighten(a, b)
        trans = None
        if prev_end is not None and segs[0][0] - prev_end > 45:
            trans = XF[k % len(XF)]; k += 1
        items.append({"kind": "vod", "segs": segs, "trans": trans, "lead": bool(trans)})
        prev_end = segs[-1][1]
    # output timeline
    t = 0.0; segmap = []   # (vod_a, vod_b, out_start)
    for it in items:
        if it["trans"] and items.index(it) > 0:
            t -= T
        it["out_start"] = round(t, 3)
        for a, b in it["segs"]:
            if it["kind"] == "vod":
                segmap.append((a, b, t))
            t += b - a
    dur = t

    def m(x):
        for a, b, o in segmap:
            if a - 1e-6 <= x <= b + 1e-6:
                return o + (x - a)
        return None

    ev = {"zoom": [], "cam": [], "sfx": []}
    ass = [HEADER]
    # subtitles
    ws = []
    for w in W:
        s = m(w["s"])
        if s is None:
            continue
        e = m(w["e"]);  e = e if (e is not None and e > s) else s + 0.3
        k = next(i for i, (a, b, o) in enumerate(segmap) if a - 1e-6 <= w["s"] <= b + 1e-6)
        ws.append({"w": w["w"], "s": s, "e": e, "k": k})
    ws.sort(key=lambda x: (x["k"], x["s"]))
    events = []
    for c in chunk(ws):
        toks = [re.sub(r"[.,;:]+$", "", x["w"]) for x in c]
        for i, x in enumerate(c):
            s = x["s"]; e = c[i + 1]["s"] if i + 1 < len(c) else max(x["e"], s + 0.3)
            txt = " ".join((YEL + tk + WHT) if j == i else tk for j, tk in enumerate(toks))
            events.append([s, e, r"{\an5\pos(960,118)}" + txt])
    events.sort(key=lambda z: z[0])
    for i, e_ in enumerate(events):
        if i + 1 < len(events):
            e_[1] = min(e_[1], events[i + 1][0])
        if e_[1] - e_[0] >= 0.02:
            ass.append(f"Dialogue: 0,{ts(e_[0])},{ts(e_[1])},Sub,,0,0,0,,{e_[2]}")
    def snap_start(x):
        r = m(x)
        if r is not None:
            return r
        nxt = [(a, o) for a, b, o in segmap if 0 < a - x <= 1.2]
        return min(nxt)[1] if nxt else None

    def snap_end(x):
        r = m(x)
        if r is not None:
            return r
        prv = [(b, o + (b - a)) for a, b, o in segmap if 0 < x - b <= 1.2]
        return max(prv)[1] if prv else None

    # effects
    for kind, t0, t1, data in EFFECTS:
        if not any(a - 1.2 <= t0 <= b + 1.2 for a, b, o in segmap):
            continue
        o0 = snap_start(t0)
        if o0 is None:
            print("  DROPPED", kind, t0); continue
        o1 = snap_end(t1) if t1 is not None else None
        if t1 is not None and (o1 is None or o1 <= o0):
            o1 = o0 + min(t1 - t0, 1.5)
        if kind == "zoom":
            ev["zoom"].append([round(o0, 3), round(min(o1, dur), 3), *data])
        elif kind == "cam":
            ev["cam"].append([round(o0, 3), round(min(o1, dur), 3)])
        elif kind == "sfx":
            name, vol, trim = data
            ev["sfx"].append([round(o0, 3), name, vol, trim])
        elif kind == "sticker":
            ass.append(f"Dialogue: 1,{ts(o0)},{ts(o1)},Stk,,0,0,0,,"
                       r"{\an5\pos(960,540)\frz-6\fscx40\fscy40\t(0,120,\fscx115\fscy115)\t(120,200,\fscx100\fscy100)\c&H00E5FF&}" + data)
        elif kind == "card":
            ass.append(f"Dialogue: 1,{ts(o0)},{ts(o1)},Card,,0,0,0,,{{\\an5\\pos(960,250)\\fad(120,150)}}{data}")
    # keep zooms inside one shot and keep camera pop-ups out of transitions
    shots = [(o, o + (b - a)) for a, b, o in segmap]
    tw = [(it["out_start"] - 0.05, it["out_start"] + T + 0.1) for it in items if it["trans"]]

    def after_trans(t0):
        for a, b in tw:
            if a <= t0 < b:
                return b
        return t0

    fixed = []
    for z in ev["zoom"]:
        t0 = after_trans(z[0]); shot = next(((a, b) for a, b in shots if a - 1e-3 <= t0 < b), None)
        t1 = min(z[1], shot[1]) if shot else z[1]
        if t1 - t0 >= 0.6:
            fixed.append([round(t0, 3), round(t1, 3), *z[2:]])
    ev["zoom"] = fixed
    fixed = []
    for cm in ev["cam"]:
        t0 = after_trans(cm[0]); t1 = cm[1]
        if any(a < t1 and t0 < b for a, b in tw if a > t0):
            t1 = min(a for a, b in tw if a > t0)
        if t1 - t0 >= 0.5:
            fixed.append([round(t0, 3), round(t1, 3)])
    ev["cam"] = fixed

    # whoosh on every transition and at chapter start (chapters 2..)
    for it in items:
        if it["trans"]:
            ev["sfx"].append([round(max(it["out_start"] - 0.15, 0), 3), "whoosh", 0.5, None])
    if ci > 0:
        ev["sfx"].append([0.0, "whoosh", 0.5, None])
    plan["chapters"].append({"id": f"{ci+1:02d}", "items": items, "dur": round(dur, 3), "fx": ev,
                             "ass": "\n".join(ass) + "\n", "dip_in": ci > 0, "dip_out": ci < len(CH) - 1})
    grand += dur
    print(f"ch{ci+1}: {dur:6.1f}s  items={len(items)}  pieces={sum(len(i['segs']) for i in items)}"
          f"  trans={sum(1 for i in items if i['trans'])}  zoom={len(ev['zoom'])} cam={len(ev['cam'])} sfx={len(ev['sfx'])}")
print("TOTAL", round(grand / 60, 2), "min")
json.dump(plan, open(OUT, "w"), ensure_ascii=False)
