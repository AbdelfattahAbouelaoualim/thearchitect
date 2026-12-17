#!/usr/bin/env python3
"""Generate the article cover illustrations (img/covers/*.svg).

One visual language for every cover: midnight ground, blueprint grid,
thin white linework, a single copper accent. Run from the repo root:

    python3 scripts/make_covers.py
"""
import math
import os
import random

W, H = 800, 600
CX, CY = 400, 290
INK = "#0c0d10"
LINE = "rgba(255,255,255,0.58)"
SOFT = "rgba(255,255,255,0.30)"
FAINT = "rgba(255,255,255,0.14)"
CU = "#d9ba78"
CU_WASH = "rgba(217,186,120,0.16)"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"


# ---------- primitives ----------

def line(x1, y1, x2, y2, c=SOFT, w=1.2, dash=None):
    d = f" stroke-dasharray='{dash}'" if dash else ""
    return f"<line x1='{x1:.1f}' y1='{y1:.1f}' x2='{x2:.1f}' y2='{y2:.1f}' stroke='{c}' stroke-width='{w}'{d}/>"


def path(d, c=SOFT, w=1.2, dash=None, fill="none"):
    ds = f" stroke-dasharray='{dash}'" if dash else ""
    return f"<path d='{d}' stroke='{c}' stroke-width='{w}' fill='{fill}'{ds} stroke-linecap='round' stroke-linejoin='round'/>"


def circle(x, y, r, c=LINE, w=1.4, fill=INK, dash=None):
    ds = f" stroke-dasharray='{dash}'" if dash else ""
    return f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{r}' stroke='{c}' stroke-width='{w}' fill='{fill}'{ds}/>"


def rect(x, y, w, h, r=6, c=LINE, sw=1.4, fill=INK, dash=None):
    ds = f" stroke-dasharray='{dash}'" if dash else ""
    return f"<rect x='{x:.1f}' y='{y:.1f}' width='{w:.1f}' height='{h:.1f}' rx='{r}' stroke='{c}' stroke-width='{sw}' fill='{fill}'{ds}/>"


def text(x, y, s, c=SOFT, size=13, anchor="start", spacing=1):
    return (f"<text x='{x:.1f}' y='{y:.1f}' fill='{c}' font-family='{MONO}' font-size='{size}' "
            f"letter-spacing='{spacing}' text-anchor='{anchor}'>{s}</text>")


def node(x, y, hot=False, r=6):
    if hot:
        return circle(x, y, r + 7, c="none", w=0, fill=CU_WASH) + circle(x, y, r, c=CU, w=0, fill=CU)
    return circle(x, y, r)


def arrow(x1, y1, x2, y2, c=SOFT, w=1.3, head=8):
    a = math.atan2(y2 - y1, x2 - x1)
    p1 = (x2 - head * math.cos(a - 0.45), y2 - head * math.sin(a - 0.45))
    p2 = (x2 - head * math.cos(a + 0.45), y2 - head * math.sin(a + 0.45))
    return line(x1, y1, x2, y2, c, w) + path(f"M{p1[0]:.1f} {p1[1]:.1f}L{x2:.1f} {y2:.1f}L{p2[0]:.1f} {p2[1]:.1f}", c, w)


def hexagon(x, y, r, c=LINE, w=1.4, fill=INK, dash=None):
    pts = [(x + r * math.cos(math.radians(60 * i - 30)), y + r * math.sin(math.radians(60 * i - 30))) for i in range(6)]
    d = "M" + "L".join(f"{px:.1f} {py:.1f}" for px, py in pts) + "Z"
    return path(d, c, w, dash, fill)


def frame(body, label):
    grid = []
    for x in range(0, W + 1, 40):
        grid.append(line(x, 0, x, H, "rgba(255,255,255,0.035)" if x % 160 else "rgba(255,255,255,0.07)", 1))
    for y in range(0, H + 1, 40):
        grid.append(line(0, y, W, y, "rgba(255,255,255,0.035)" if y % 160 else "rgba(255,255,255,0.07)", 1))
    return (
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{W}' height='{H}' viewBox='0 0 {W} {H}' fill='none'>"
        f"<defs><radialGradient id='g' cx='82%' cy='12%' r='60%'>"
        f"<stop offset='0' stop-color='{CU}' stop-opacity='0.16'/><stop offset='1' stop-color='{CU}' stop-opacity='0'/>"
        f"</radialGradient></defs>"
        f"<rect width='{W}' height='{H}' fill='{INK}'/><rect width='{W}' height='{H}' fill='url(#g)'/>"
        + "".join(grid)
        + f"<g transform='translate({CX} {CY}) scale(1.2) translate({-CX} {-CY})'>" + body + "</g>"
        + text(40, 512, label, "rgba(255,255,255,0.42)", 12, spacing=2)
        + line(40, 492, 68, 492, CU, 1.2)
        + "</svg>"
    )


# ---------- motifs (kept inside y = 120..440 before the 1.2x scale, so a 16:9 crop still works) ----------

def scatter_points(seed, n, rx=230, ry=135, mind=62):
    rnd = random.Random(seed)
    pts = []
    tries = 0
    while len(pts) < n and tries < 5000:
        tries += 1
        a, r = rnd.uniform(0, 2 * math.pi), math.sqrt(rnd.random())
        p = (CX + rx * r * math.cos(a), CY + ry * r * math.sin(a))
        if all(math.dist(p, q) >= mind for q in pts):
            pts.append(p)
    return pts


def knn_edges(pts, k=2):
    edges = set()
    for i, p in enumerate(pts):
        near = sorted(range(len(pts)), key=lambda j: math.dist(p, pts[j]))[1:k + 1]
        for j in near:
            edges.add((min(i, j), max(i, j)))
    return sorted(edges)


def shortest_path(n, edges, a, b):
    adj = {i: [] for i in range(n)}
    for i, j in edges:
        adj[i].append(j)
        adj[j].append(i)
    prev, queue = {a: None}, [a]
    while queue:
        u = queue.pop(0)
        if u == b:
            break
        for v in adj[u]:
            if v not in prev:
                prev[v] = u
                queue.append(v)
    if b not in prev:
        return []
    out, u = [], b
    while u is not None:
        out.append(u)
        u = prev[u]
    return out[::-1]


def m_graph(seed=3, n=15):
    pts = scatter_points(seed, n)
    edges = knn_edges(pts, 3)
    a = min(range(len(pts)), key=lambda i: pts[i][0])
    b = max(range(len(pts)), key=lambda i: pts[i][0])
    hot = shortest_path(len(pts), edges, a, b)
    hot_e = {(min(u, v), max(u, v)) for u, v in zip(hot, hot[1:])}
    s = [circle(CX, CY, 150, FAINT, 1, "none", "3 6")]
    s += [line(*pts[i], *pts[j], CU if (i, j) in hot_e else SOFT, 1.8 if (i, j) in hot_e else 1.1) for i, j in edges]
    s += [node(x, y, i in hot) for i, (x, y) in enumerate(pts)]
    return "".join(s)


def m_petersen():
    R, r = 150, 70
    outer = [(CX + R * math.cos(math.radians(72 * i - 90)), CY + R * math.sin(math.radians(72 * i - 90))) for i in range(5)]
    inner = [(CX + r * math.cos(math.radians(72 * i - 90)), CY + r * math.sin(math.radians(72 * i - 90))) for i in range(5)]
    s = [circle(CX, CY, R, FAINT, 1, "none", "3 6")]
    for i in range(5):
        s.append(line(*outer[i], *outer[(i + 1) % 5], SOFT, 1.2))
        s.append(line(*inner[i], *inner[(i + 2) % 5], SOFT, 1.2))
        s.append(line(*outer[i], *inner[i], CU, 1.8))
    s += [node(x, y, True) for x, y in outer] + [node(x, y, True) for x, y in inner]
    return "".join(s)


def m_message_passing():
    s = [circle(CX, CY, r, FAINT, 1, "none", "3 6") for r in (70, 140)]
    ring1 = [(CX + 78 * math.cos(math.radians(a)), CY + 78 * math.sin(math.radians(a))) for a in (20, 95, 170, 250, 320)]
    ring2 = [(CX + 150 * math.cos(math.radians(a)), CY + 150 * math.sin(math.radians(a))) for a in (0, 45, 80, 130, 175, 215, 265, 300, 335)]
    for i, p in enumerate(ring2):
        q = min(ring1, key=lambda t: math.dist(t, p))
        s.append(line(*p, *q, SOFT, 1.1))
    for p in ring1:
        dx, dy = CX - p[0], CY - p[1]
        d = math.hypot(dx, dy)
        s.append(arrow(p[0], p[1], CX - dx / d * 16, CY - dy / d * 16, CU, 1.6))
    s += [node(*p) for p in ring2] + [node(*p) for p in ring1] + [node(CX, CY, True, 8)]
    return "".join(s)


def m_classes(unknown=True):
    rnd = random.Random(11)
    centres = [(CX - 165, CY - 45), (CX + 165, CY - 50), (CX + 5, CY + 85)]
    groups = []
    for c in centres:
        g = []
        while len(g) < 7:
            a, r = rnd.uniform(0, 2 * math.pi), 78 * math.sqrt(rnd.random())
            p = (c[0] + r * math.cos(a), c[1] + 0.8 * r * math.sin(a))
            if all(math.dist(p, q) >= 40 for q in g):
                g.append(p)
        groups.append(g)
    s = []
    for g in groups:
        for i in range(len(g)):
            for j in sorted(range(len(g)), key=lambda k: math.dist(g[i], g[k]))[1:3]:
                s.append(line(*g[i], *g[j], SOFT, 1.1))
    s.append(line(*groups[0][0], *groups[2][1], FAINT, 1.1))
    s.append(line(*groups[1][2], *groups[2][3], FAINT, 1.1))
    s.append(line(*groups[0][3], *groups[1][4], FAINT, 1.1))
    for x, y in groups[0]:
        s.append(circle(x, y, 6, LINE, 1.4, INK))
    for x, y in groups[1]:
        s.append(circle(x, y, 6, LINE, 1.4, "rgba(255,255,255,0.75)"))
    for x, y in groups[2]:
        s.append(node(x, y, True))
    if unknown:
        ux, uy = CX, CY - 40
        for g in groups:
            s.append(line(ux, uy, *g[0], CU, 1.2, "4 5"))
        s.append(circle(ux, uy, 15, CU, 1.6, INK))
        s.append(text(ux, uy + 5, "?", CU, 15, "middle", 0))
    return "".join(s)


def cylinder(x, y, w, h, c=LINE):
    ry = 12
    return (path(f"M{x} {y}v{h}a{w/2} {ry} 0 0 0 {w} 0v{-h}", c, 1.4, fill=INK)
            + f"<ellipse cx='{x + w/2}' cy='{y}' rx='{w/2}' ry='{ry}' stroke='{c}' stroke-width='1.4' fill='{INK}'/>"
            + path(f"M{x} {y + h/2}a{w/2} {ry} 0 0 0 {w} 0", SOFT, 1.1))


def m_transfer(to_right=True):
    s = [cylinder(150, 220, 120, 130)]
    # code window with a small graph
    s.append(rect(500, 190, 190, 200, 10))
    s.append(line(500, 218, 690, 218, SOFT, 1))
    s += [circle(516 + 14 * i, 204, 3, SOFT, 1, "none") for i in range(3)]
    g = [(545, 262), (640, 250), (600, 310), (540, 350), (655, 348)]
    for i, j in ((0, 1), (0, 2), (1, 2), (2, 3), (2, 4)):
        s.append(line(*g[i], *g[j], SOFT, 1.1))
    s += [node(x, y, i == 2, 5) for i, (x, y) in enumerate(g)]
    # small graph marks on the cylinder
    d = [(185, 300), (235, 285), (215, 330)]
    for i, j in ((0, 1), (1, 2), (0, 2)):
        s.append(line(*d[i], *d[j], SOFT, 1))
    s += [circle(x, y, 4, LINE, 1.2, INK) for x, y in d]
    if to_right:
        s.append(arrow(300, 290, 470, 290, CU, 1.8, 10))
    else:
        s.append(arrow(470, 290, 300, 290, CU, 1.8, 10))
    s.append(line(300, 306, 470, 306, FAINT, 1, "3 6"))
    return "".join(s)


def m_terminal():
    x, y, w, h = 200, 150, 400, 280
    s = [rect(x, y, w, h, 12), line(x, y + 34, x + w, y + 34, SOFT, 1)]
    s += [circle(x + 20 + 16 * i, y + 17, 4, SOFT, 1, "none") for i in range(3)]
    s.append(text(x + 24, y + 68, "$ vmstat 1", CU, 14))
    s.append(text(x + 24, y + 94, "r  b   free   si  so  us  sy", SOFT, 12))
    bars = [34, 52, 41, 78, 96, 63, 120, 88, 57, 70, 44, 61]
    bx = x + 26
    for i, b in enumerate(bars):
        hot = b == max(bars)
        s.append(rect(bx + i * 29, y + 250 - b, 17, b, 2, CU if hot else LINE, 1.3, CU_WASH if hot else "none"))
    s.append(line(x + 20, y + 250, x + w - 20, y + 250, SOFT, 1))
    return "".join(s)


def m_neural():
    cols = [3, 5, 5, 2]
    xs = [CX - 195, CX - 65, CX + 65, CX + 195]
    layers = []
    for n, x in zip(cols, xs):
        layers.append([(x, CY + (i - (n - 1) / 2) * 62) for i in range(n)])
    hot = [(0, 1), (1, 2), (2, 1), (3, 0)]
    s = []
    for a, b in zip(layers, layers[1:]):
        for p in a:
            for q in b:
                s.append(line(*p, *q, FAINT, 1))
    for (l1, i1), (l2, i2) in zip(hot, hot[1:]):
        s.append(line(*layers[l1][i1], *layers[l2][i2], CU, 1.8))
    for li, layer in enumerate(layers):
        for i, p in enumerate(layer):
            s.append(node(*p, (li, i) in hot, 8))
    return "".join(s)


def m_scatter():
    rnd = random.Random(5)
    x0, y0, w, h = 190, 140, 430, 290
    s = [line(x0, y0, x0, y0 + h, SOFT, 1.2), line(x0, y0 + h, x0 + w, y0 + h, SOFT, 1.2)]
    for i in range(1, 6):
        s.append(line(x0 - 5, y0 + h - i * 50, x0, y0 + h - i * 50, SOFT, 1))
        s.append(line(x0 + i * 72, y0 + h, x0 + i * 72, y0 + h + 5, SOFT, 1))
    f = lambda t: y0 + h - 30 - 215 * (t ** 1.7)
    for _ in range(42):
        t = rnd.random()
        s.append(circle(x0 + 20 + t * (w - 40), f(t) + rnd.gauss(0, 26), 4, LINE, 1.2, "none"))
    d = "M" + " L".join(f"{x0 + 20 + t / 40 * (w - 40):.1f} {f(t / 40):.1f}" for t in range(41))
    s.append(path(d, CU, 2))
    return "".join(s)


def m_gaussians():
    x0, x1, base = 150, 650, 420
    s = [line(x0, base, x1, base, SOFT, 1.2)]
    arms = [(250, 46, 150, False), (360, 60, 115, False), (470, 34, 235, True), (560, 54, 130, False)]
    for mu, sd, amp, hot in arms:
        pts = []
        for i in range(0, 101):
            x = x0 + (x1 - x0) * i / 100
            pts.append((x, base - amp * math.exp(-((x - mu) ** 2) / (2 * sd * sd))))
        d = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        s.append(path(d + f" L{x1} {base} L{x0} {base}Z", "none", 0, fill=CU_WASH) if hot else "")
        s.append(path(d, CU if hot else LINE, 2 if hot else 1.3))
        s.append(line(mu, base, mu, base - amp, CU if hot else FAINT, 1, "3 5"))
        s.append(node(mu, base - amp, hot, 5))
    return "".join(s)


def m_documents():
    s = []
    for i, (dx, dy) in enumerate(((60, -50), (30, -25), (0, 0))):
        x, y = 250 + dx, 190 + dy
        top = i == 2
        s.append(rect(x, y, 250, 220, 12, LINE if top else SOFT))
        if top:
            s.append(text(x + 24, y + 44, "{", CU, 22, spacing=0))
            rows = [(70, 80, 110), (100, 60, 90), (130, 95, 70), (160, 50, 120)]
            for k, (yy, kw, vw) in enumerate(rows):
                s.append(rect(x + 44, y + yy - 9, kw, 9, 4, CU if k == 1 else LINE, 1.2, CU_WASH if k == 1 else "none"))
                s.append(rect(x + 54 + kw, y + yy - 9, vw - 30, 9, 4, SOFT, 1.1, "none"))
            s.append(text(x + 24, y + 198, "}", CU, 22, spacing=0))
    return "".join(s)


def iso_plate(cx, cy, w=170, h=62, c=LINE, fill=INK):
    return path(f"M{cx} {cy - h}L{cx + w} {cy}L{cx} {cy + h}L{cx - w} {cy}Z", c, 1.5, fill=fill)


def m_layers():
    s = []
    ys = [380, 300, 220]
    for x in (CX - 170, CX + 170, CX):
        s.append(line(x, ys[0], x, ys[2], FAINT, 1, "3 6"))
    for i, y in enumerate(ys):
        top = i == 2
        s.append(iso_plate(CX, y, c=CU if top else LINE, fill="#121317" if not top else "#17191e"))
    for dx, dy in ((-70, 0), (0, -26), (70, 0), (0, 26)):
        s.append(circle(CX + dx, ys[2] + dy, 5, CU, 0, CU))
    s.append(text(CX + 200, ys[2] + 4, "plan", SOFT, 12))
    s.append(text(CX + 200, ys[0] + 4, "apply", SOFT, 12))
    return "".join(s)


def m_table(partitioned=False):
    cols, rows, cw, rh = 6, 6, 70, 40
    x0, y0 = CX - cols * cw / 2, CY - rows * rh / 2 + 5
    s = []
    if partitioned:
        gap = 16
        y = y0 - gap
        for b in range(3):
            hot = b == 1
            s.append(rect(x0, y, cols * cw, rh * 2, 6, CU if hot else LINE, 1.5, CU_WASH if hot else INK))
            s.append(line(x0, y + rh, x0 + cols * cw, y + rh, SOFT, 1))
            for c in range(1, cols):
                s.append(line(x0 + c * cw, y, x0 + c * cw, y + rh * 2, SOFT, 1))
            y += rh * 2 + gap
    else:
        s.append(rect(x0 + 2 * cw, y0, cw, rows * rh, 0, CU, 0, CU_WASH))
        s.append(rect(x0, y0, cols * cw, rows * rh, 6, LINE, 1.5, "none"))
        for c in range(1, cols):
            s.append(line(x0 + c * cw, y0, x0 + c * cw, y0 + rows * rh, SOFT, 1))
        for r in range(1, rows):
            s.append(line(x0, y0 + r * rh, x0 + cols * cw, y0 + r * rh, SOFT if r > 1 else LINE, 1))
        s.append(rect(x0 + 2 * cw, y0, cw, rows * rh, 0, CU, 1.6, "none"))
    mx, my = x0 + cols * cw - 40, y0 + rows * rh - 30
    s.append(circle(mx, my, 44, CU, 2, "rgba(12,13,16,0.82)"))
    s.append(line(mx + 31, my + 31, mx + 62, my + 62, CU, 3))
    for i, hgt in enumerate((16, 30, 22)):
        s.append(rect(mx - 20 + i * 14, my + 14 - hgt, 9, hgt, 2, CU, 1.3, "none"))
    return "".join(s)


def m_hub():
    s = [circle(CX, CY, r, FAINT, 1, "none", "3 6") for r in (85, 155)]
    inner = [(CX + 85 * math.cos(math.radians(a)), CY + 85 * math.sin(math.radians(a))) for a in (30, 150, 270)]
    outer = [(CX + 155 * math.cos(math.radians(a)), CY + 155 * math.sin(math.radians(a))) for a in (0, 50, 100, 150, 200, 250, 300, 340)]
    for p in inner:
        s.append(line(CX, CY, *p, CU, 1.8))
    for p in outer:
        q = min(inner, key=lambda t: math.dist(t, p))
        s.append(line(*p, *q, SOFT, 1.1))
    s += [rect(x - 9, y - 9, 18, 18, 4) for x, y in outer]
    s += [node(x, y, True, 7) for x, y in inner]
    s.append(circle(CX, CY, 20, CU, 1.8, INK))
    s.append(circle(CX, CY, 6, CU, 0, CU))
    return "".join(s)


def m_dag():
    bw, bh = 104, 40
    src = [(170, 170), (170, 270), (170, 370)]
    stg = [(350, 215), (350, 335)]
    mart = [(530, 275)]
    s = []

    def link(a, b, hot=False):
        x1, y1, x2, y2 = a[0] + bw, a[1] + bh / 2, b[0], b[1] + bh / 2
        m = (x1 + x2) / 2
        return path(f"M{x1} {y1}C{m} {y1} {m} {y2} {x2} {y2}", CU if hot else SOFT, 1.8 if hot else 1.2)

    s += [link(src[0], stg[0]), link(src[1], stg[0]), link(src[1], stg[1]), link(src[2], stg[1])]
    s += [link(stg[0], mart[0], True), link(stg[1], mart[0], True)]
    for x, y in src:
        s.append(rect(x, y, bw, bh, 8, SOFT, 1.3, INK, "4 4") + rect(x + 14, y + 16, 46, 8, 4, SOFT, 1, "none"))
    for x, y in stg:
        s.append(rect(x, y, bw, bh, 8) + rect(x + 14, y + 16, 60, 8, 4, SOFT, 1, "none"))
    for x, y in mart:
        s.append(rect(x, y, bw, bh, 8, CU, 1.8, "#17191e") + rect(x + 14, y + 16, 52, 8, 4, CU, 1, CU_WASH))
    return "".join(s)


def m_tree():
    root = (CX, 160)
    l1 = [(CX - 170, 260), (CX, 260), (CX + 170, 260)]
    l2 = [(CX - 230, 370), (CX - 110, 370), (CX - 40, 370), (CX + 40, 370), (CX + 110, 370), (CX + 230, 370)]
    par = [0, 0, 1, 1, 2, 2]
    s = []

    def link(a, b, hot=False):
        m = (a[1] + b[1]) / 2
        return path(f"M{a[0]} {a[1] + 16}C{a[0]} {m} {b[0]} {m} {b[0]} {b[1] - 16}", CU if hot else SOFT, 1.8 if hot else 1.2)

    for i, p in enumerate(l1):
        s.append(link(root, p, i == 1))
    for i, p in enumerate(l2):
        s.append(link(l1[par[i]], p, i == 3))

    def box(p, hot=False, w=84):
        return rect(p[0] - w / 2, p[1] - 16, w, 32, 8, CU if hot else LINE, 1.8 if hot else 1.4, "#17191e" if hot else INK) + \
            rect(p[0] - w / 2 + 12, p[1] - 4, w - 40, 8, 4, CU if hot else SOFT, 1, CU_WASH if hot else "none")

    s.append(box(root, True, 110))
    s += [box(p, i == 1) for i, p in enumerate(l1)]
    s += [box(p, i == 3, 64) for i, p in enumerate(l2)]
    return "".join(s)


def m_containers():
    s = [circle(CX, 150, 13, CU, 1.8, INK), circle(CX, 150, 4, CU, 0, CU)]
    xs = [CX - 190, CX, CX + 190]
    for k, x in enumerate(xs):
        s.append(path(f"M{CX} 163C{CX} 200 {x} 190 {x} 228", CU if k == 1 else SOFT, 1.6 if k == 1 else 1.2))
        s.append(rect(x - 75, 230, 150, 170, 12, LINE, 1.4, INK, None))
        for i in range(2):
            for j in range(2):
                hot = (k, i, j) in ((0, 1, 0), (1, 0, 1), (1, 1, 1), (2, 0, 0))
                s.append(rect(x - 55 + i * 60, 252 + j * 66, 50, 50, 6, CU if hot else SOFT, 1.5 if hot else 1.2, CU_WASH if hot else "none"))
    return "".join(s)


def m_pipeline():
    xs = [180, 290, 400, 510, 620]
    y = 260
    s = [path(f"M{xs[-1]} {y + 26}C{xs[-1]} {y + 150} {xs[0]} {y + 150} {xs[0]} {y + 26}", FAINT, 1.4, "4 6")]
    s.append(arrow(xs[0], y + 40, xs[0], y + 28, SOFT, 1.3, 7))
    for a, b in zip(xs, xs[1:]):
        s.append(arrow(a + 26, y, b - 28, y, SOFT, 1.3, 7))
    for i, x in enumerate(xs):
        hot = i == 3
        s.append(circle(x, y, 24, CU if hot else LINE, 1.8 if hot else 1.4, "#17191e" if hot else INK))
        if i < 3:
            s.append(path(f"M{x - 8} {y}L{x - 2} {y + 7}L{x + 9} {y - 7}", LINE, 1.6))
        elif hot:
            s.append(circle(x, y, 6, CU, 0, CU))
        else:
            s.append(circle(x, y, 5, SOFT, 1.2, "none"))
    for x, lab in zip(xs, ("build", "test", "merge", "deploy", "run")):
        s.append(text(x, y - 42, lab, SOFT, 11, "middle"))
    return "".join(s)


def m_mesh():
    r = 62
    dx, dy = r * math.sqrt(3), r * 1.5
    centres = [(CX, CY)] + [(CX + dx * math.cos(math.radians(a)), CY + dx * math.sin(math.radians(a))) for a in range(0, 360, 60)]
    s = []
    for p in centres[1:]:
        s.append(hexagon(*p, r - 5))
    s.append(hexagon(*centres[0], r - 5, CU, 1.8, "#17191e"))
    for i, p in enumerate(centres[1:]):
        s.append(line(*centres[0], *p, CU, 1.3, "3 5"))
        s.append(circle(*p, 5, LINE, 1.3, INK))
    s.append(node(*centres[0], True, 7))
    return "".join(s)


def m_property_graph():
    ns = {"a": (230, 210), "b": (560, 190), "c": (330, 380), "d": (540, 370)}
    es = [("a", "b", True), ("a", "c", False), ("c", "d", False), ("b", "d", False)]
    s = []
    for u, v, hot in es:
        (x1, y1), (x2, y2) = ns[u], ns[v]
        dx, dy = x2 - x1, y2 - y1
        d = math.hypot(dx, dy)
        ux, uy = dx / d, dy / d
        s.append(arrow(x1 + ux * 36, y1 + uy * 36, x2 - ux * 38, y2 - uy * 38, CU if hot else SOFT, 1.8 if hot else 1.3, 9))
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        s.append(rect(mx - 26, my - 10, 52, 20, 10, CU if hot else SOFT, 1.1, INK))
        s.append(rect(mx - 14, my - 3, 28, 6, 3, CU if hot else SOFT, 1, "none"))
    for k, (x, y) in ns.items():
        hot = k in "ab"
        s.append(circle(x, y, 34, CU if hot else LINE, 1.8 if hot else 1.4, "#17191e" if hot else INK))
        s.append(rect(x - 16, y - 8, 32, 6, 3, CU if hot else SOFT, 1, "none"))
        s.append(rect(x - 11, y + 4, 22, 6, 3, SOFT, 1, "none"))
    return "".join(s)


# ---------- December 2026 series ----------

def m_ai_sql():
    s = []
    x0, y0, cw, rh = 150, 180, 52, 34
    for r in range(6):
        hot = r in (1, 4)
        s.append(rect(x0, y0 + r * rh, 4 * cw, rh - 6, 4, CU if hot else SOFT, 1.4 if hot else 1.1, CU_WASH if hot else "none"))
        for c in range(1, 4):
            s.append(line(x0 + c * cw, y0 + r * rh + 4, x0 + c * cw, y0 + r * rh + rh - 10, FAINT, 1))
    dx, dy = 470, 280
    s.append(path(f"M{dx} {dy - 46}L{dx + 46} {dy}L{dx} {dy + 46}L{dx - 46} {dy}Z", CU, 1.8, fill="#17191e"))
    s.append(text(dx, dy + 5, "AI.IF", CU, 12, "middle"))
    for r in (1, 4):
        y = y0 + r * rh + (rh - 6) / 2
        s.append(path(f"M{x0 + 4 * cw + 6} {y}C{390} {y} {390} {dy} {dx - 50} {dy}", CU, 1.3))
    for i, lab in enumerate(("yes", "no")):
        y = dy - 40 + i * 80
        s.append(arrow(dx + 50, dy, 590, y, SOFT, 1.2, 7))
        s.append(rect(596, y - 13, 70, 26, 6, CU if i == 0 else SOFT, 1.3, INK))
        s.append(text(631, y + 4, lab, CU if i == 0 else SOFT, 11, "middle"))
    return "".join(s)


def m_iceberg():
    s = []
    top = (CX, 165)
    mid = [(CX - 120, 245), (CX + 120, 245)]
    files = [(CX - 210, 340), (CX - 105, 340), (CX + 10, 340), (CX + 120, 340), (CX + 220, 340)]
    par = [0, 0, 1, 1, 1]
    for p in mid:
        s.append(line(top[0], top[1] + 18, p[0], p[1] - 18, SOFT, 1.2))
    for i, p in enumerate(files):
        s.append(line(mid[par[i]][0], mid[par[i]][1] + 18, p[0], p[1] - 26, CU if i == 3 else SOFT, 1.6 if i == 3 else 1.1))
    s.append(rect(top[0] - 70, top[1] - 18, 140, 36, 8, CU, 1.8, "#17191e"))
    s.append(text(top[0], top[1] + 5, "metadata", CU, 12, "middle"))
    for p in mid:
        s.append(rect(p[0] - 62, p[1] - 18, 124, 36, 8))
        s.append(text(p[0], p[1] + 5, "manifest", SOFT, 11, "middle"))
    for i, (x, y) in enumerate(files):
        s.append(rect(x - 32, y - 26, 64, 52, 4, LINE, 1.3, INK))
        for k in range(3):
            s.append(line(x - 22, y - 12 + k * 12, x + 22, y - 12 + k * 12, FAINT, 1))
        if i == 3:
            s.append(rect(x - 14, y + 34, 28, 22, 3, CU, 1.4, CU_WASH))
            s.append(text(x, y + 74, "deletion vector", CU, 10, "middle"))
    s.append(line(CX - 250, 400, CX + 250, 400, FAINT, 1, "3 6"))
    return "".join(s)


def m_fork():
    s = []
    y = 290
    s.append(line(140, y, 360, y, LINE, 1.6))
    for x in (180, 250, 320):
        s.append(circle(x, y, 8, LINE, 1.4, INK))
    s.append(path(f"M360 {y}C420 {y} 420 200 480 200L660 200", CU, 1.8))
    s.append(path(f"M360 {y}C420 {y} 420 380 480 380L660 380", LINE, 1.6))
    for x in (520, 590, 650):
        s.append(node(x, 200, True, 6))
        s.append(circle(x, 380, 8, LINE, 1.4, INK))
    s.append(circle(360, y, 12, CU, 1.8, INK))
    s.append(text(560, 175, "terraform", CU, 12, "middle"))
    s.append(text(560, 415, "opentofu", SOFT, 12, "middle"))
    s.append(line(660, 215, 660, 365, FAINT, 1, "3 6"))
    return "".join(s)


def m_replication():
    s = [cylinder(170, 220, 130, 140, CU)]
    for k, y in enumerate((170, 330)):
        s.append(cylinder(520, y, 100, 80))
        s.append(arrow(310, 290, 505, y + 40, CU if k == 0 else SOFT, 1.6 if k == 0 else 1.2, 9))
    s.append(text(400, 220, "WAL", SOFT, 11, "middle"))
    s.append(text(400, 375, "LSN", CU, 11, "middle"))
    s.append(line(330, 395, 470, 395, FAINT, 1, "3 6"))
    return "".join(s)


def m_protocol():
    s = []
    s.append(rect(130, 250, 120, 80, 10, CU, 1.8, "#17191e"))
    s.append(text(190, 295, "client", CU, 12, "middle"))
    s.append(circle(CX, 290, 26, LINE, 1.4, INK))
    s.append(path(f"M{CX - 10} 280L{CX + 10} 280M{CX - 10} 290L{CX + 10} 290M{CX - 10} 300L{CX + 10} 300", SOFT, 1.3))
    s.append(arrow(254, 280, 368, 280, CU, 1.6, 8))
    s.append(arrow(368, 302, 254, 302, SOFT, 1.2, 8))
    for k, y in enumerate((180, 290, 400)):
        s.append(line(CX + 28, 290, 540, y, SOFT if k != 1 else CU, 1.2 if k != 1 else 1.6))
        s.append(rect(545, y - 28, 110, 56, 8, CU if k == 1 else LINE, 1.6 if k == 1 else 1.3, INK))
        s.append(rect(560, y - 6, 60, 8, 4, CU if k == 1 else SOFT, 1, "none"))
    return "".join(s)


def m_inference():
    s = [circle(CX, 160, 24, CU, 1.8, INK), circle(CX, 160, 7, CU, 0, CU)]
    xs = [CX - 210, CX - 70, CX + 70, CX + 210]
    loads = [0.75, 0.3, 0.9, 0.5]
    for k, x in enumerate(xs):
        hot = k == 1
        s.append(path(f"M{CX} 184C{CX} 220 {x} 215 {x} 250", CU if hot else SOFT, 1.8 if hot else 1.1))
        s.append(rect(x - 50, 252, 100, 150, 10, CU if hot else LINE, 1.8 if hot else 1.4, "#17191e" if hot else INK))
        s.append(rect(x - 32, 272, 64, 90, 4, SOFT, 1, "none"))
        h = 90 * loads[k]
        s.append(rect(x - 32, 362 - h, 64, h, 4, CU if hot else SOFT, 0, CU_WASH if hot else "rgba(255,255,255,0.10)"))
        s.append(text(x, 386, "KV", CU if hot else SOFT, 11, "middle"))
    return "".join(s)


def m_threads():
    s = []
    lanes = [200, 250, 300, 350]
    for i, y in enumerate(lanes):
        s.append(line(170, y, 640, y, FAINT, 1))
        segs = [(180 + 30 * i, 330 + 20 * i), (370 + 10 * i, 520 - 15 * i), (550, 630)]
        for k, (a, b) in enumerate(segs):
            hot = k == 1
            s.append(rect(a, y - 11, b - a, 22, 11, CU if hot else LINE, 1.6 if hot else 1.3, CU_WASH if hot else INK))
    s.append(text(170, 160, "free-threaded", CU, 12))
    s.append(line(170, 400, 640, 400, SOFT, 1))
    return "".join(s)


def m_columns():
    s = []
    tabs = [(160, 190), (160, 330), (420, 255)]
    rows = 4
    for t, (x, y) in enumerate(tabs):
        hot = t == 2
        s.append(rect(x, y, 170, 28 + rows * 22, 8, CU if hot else LINE, 1.6 if hot else 1.3, "#17191e" if hot else INK))
        s.append(line(x, y + 28, x + 170, y + 28, SOFT, 1))
        for r in range(rows):
            s.append(rect(x + 14, y + 38 + r * 22, 90 - 10 * r, 7, 3, CU if (hot and r == 1) else SOFT, 1, "none"))
    links = [((330, 252), (420, 315)), ((330, 392), (420, 337)), ((330, 274), (420, 359))]
    for k, ((x1, y1), (x2, y2)) in enumerate(links):
        m = (x1 + x2) / 2
        s.append(path(f"M{x1} {y1}C{m} {y1} {m} {y2} {x2} {y2}", CU if k < 2 else SOFT, 1.5 if k < 2 else 1.1))
    s.append(path("M640 220L622 262H644L626 304", CU, 2))
    return "".join(s)


def m_agent_loop():
    s = [circle(CX, CY, 110, FAINT, 1, "none", "3 6")]
    pts = [(CX + 110 * math.cos(math.radians(a)), CY + 110 * math.sin(math.radians(a))) for a in (-90, 30, 150)]
    labs = ["plan", "act", "observe"]
    for i in range(3):
        a, b = pts[i], pts[(i + 1) % 3]
        s.append(path(f"M{a[0]:.1f} {a[1]:.1f}A110 110 0 0 1 {b[0]:.1f} {b[1]:.1f}", CU, 1.6))
    for i, (x, y) in enumerate(pts):
        s.append(circle(x, y, 32, CU if i == 1 else LINE, 1.8 if i == 1 else 1.4, "#17191e" if i == 1 else INK))
        s.append(text(x, y + 4, labs[i], CU if i == 1 else SOFT, 9, "middle", 0))
    tools = [(pts[1][0] + 120, pts[1][1] - 60), (pts[1][0] + 140, pts[1][1] + 10), (pts[1][0] + 110, pts[1][1] + 80)]
    for x, y in tools:
        s.append(line(pts[1][0] + 32, pts[1][1], x - 18, y, SOFT, 1.1))
        s.append(rect(x - 18, y - 14, 36, 28, 6))
    s.append(node(CX, CY, True, 7))
    return "".join(s)


def m_graph_tables():
    s = []
    for k, x in enumerate((180, 340, 500)):
        s.append(rect(x, 330, 130, 80, 6, LINE, 1.3, INK))
        for r in range(1, 4):
            s.append(line(x, 330 + r * 20, x + 130, 330 + r * 20, FAINT, 1))
    g = [(220, 200), (330, 160), (420, 220), (520, 170), (600, 230), (300, 250)]
    es = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 2), (2, 4)]
    hot = {(1, 2), (2, 3)}
    for i, j in es:
        s.append(line(*g[i], *g[j], CU if (i, j) in hot else SOFT, 1.8 if (i, j) in hot else 1.2))
    for i, (x, y) in enumerate(g):
        s.append(node(x, y, i in (1, 2, 3), 6))
    for x in (245, 405, 565):
        s.append(line(x, 320, x, 270, FAINT, 1, "3 5"))
    return "".join(s)


def m_client_server():
    s = []
    s.append(cylinder(CX - 55, 150, 110, 90, CU))
    s.append(text(CX, 205, "server", CU, 11, "middle"))
    for k, x in enumerate((170, 630)):
        for j, y in enumerate((150, 215)):
            s.append(rect(x - 45, y, 90, 44, 8))
            s.append(rect(x - 30, y + 18, 40 + 12 * j, 7, 3, SOFT, 1, "none"))
            tx = CX - 62 if x < CX else CX + 62
            fx = x + 45 if x < CX else x - 45
            s.append(arrow(fx, y + 22, tx, 195, CU if (k == 0 and j == 0) else SOFT, 1.6 if (k == 0 and j == 0) else 1.1))
    s.append(line(CX, 250, CX, 318, SOFT, 1.2, "3 5"))
    s.append(rect(190, 320, 420, 110, 10, LINE, 1.3, "none", "4 6"))
    for i in range(6):
        x = 212 + i * 64
        hot = i == 2
        s.append(rect(x, 345, 48, 60, 5, CU if hot else LINE, 1.6 if hot else 1.2, CU_WASH if hot else INK))
        for r in range(3):
            s.append(line(x + 9, 361 + r * 14, x + 39, 361 + r * 14, CU if hot else FAINT, 1))
    return "".join(s)


def m_task_loop():
    s = []
    xs = [150, 290, 430, 570, 680]
    y = 310
    for a, b in zip(xs, xs[1:]):
        s.append(arrow(a + 34, y, b - 34, y, SOFT, 1.3))
    for k, x in enumerate(xs):
        hot = k in (1, 2, 3)
        s.append(rect(x - 30, y - 24, 60, 48, 9, CU if hot else LINE, 1.7 if hot else 1.3, "#17191e" if hot else INK))
        s.append(rect(x - 16, y - 4, 32, 7, 3, CU if hot else SOFT, 1, "none"))
    s.append(path(f"M{xs[3]} {y - 26}C{xs[3]} {y - 150} {xs[1]} {y - 150} {xs[1]} {y - 30}", CU, 1.8))
    s.append(path(f"M{xs[1] - 7} {y - 40}L{xs[1]} {y - 28}L{xs[1] + 7} {y - 40}", CU, 1.8))
    s.append(text(xs[2], y - 132, "until done", CU, 12, "middle"))
    for k in range(3):
        s.append(circle(xs[2] - 22 + 22 * k, y + 70, 5, CU if k == 0 else SOFT, 1.3, CU if k == 0 else INK))
    return "".join(s)


def m_lattice():
    s = []
    ax, ay, bx, by = 62, -14, 22, 52
    for i in range(-5, 6):
        for j in range(-4, 5):
            x, y = CX + i * ax + j * bx, CY + i * ay + j * by
            if 130 < x < 670 and 130 < y < 450:
                s.append(circle(x, y, 3.2, SOFT, 1, INK))
    s.append(arrow(CX, CY, CX + 2 * ax + bx, CY + 2 * ay + by, SOFT, 1.2))
    s.append(arrow(CX, CY, CX - ax + 2 * bx, CY - ay + 2 * by, SOFT, 1.2))
    s.append(arrow(CX, CY, CX + bx, CY + by, CU, 2))
    s.append(node(CX, CY, True, 5))
    tx, ty = CX + 2 * ax - bx + 16, CY + 2 * ay - by - 12
    s.append(circle(tx, ty, 26, CU, 1.2, "none", "3 5"))
    s.append(circle(tx, ty, 4, CU, 0, CU))
    return "".join(s)


def m_helm():
    s = []
    cx, cy, r = 300, CY, 120
    pts = [(cx + r * math.cos(math.radians(-90 + i * 360 / 7)), cy + r * math.sin(math.radians(-90 + i * 360 / 7))) for i in range(7)]
    s.append(path("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + "Z", LINE, 1.5))
    for i, (x, y) in enumerate(pts):
        s.append(line(cx, cy, x, y, CU if i == 1 else SOFT, 1.6 if i == 1 else 1.1))
    s.append(circle(cx, cy, 30, CU, 1.8, INK))
    s.append(circle(cx, cy, 8, CU, 0, CU))
    s.append(rect(480, 170, 190, 240, 12, LINE, 1.3, "none", "4 6"))
    s.append(text(575, 160, "pod", SOFT, 12, "middle"))
    for k, y in enumerate((192, 262, 332)):
        hot = k == 0
        s.append(rect(500, y, 150, 56, 8, CU if hot else LINE, 1.6 if hot else 1.3, "#17191e" if hot else INK))
        s.append(rect(514, y + 34, 122, 8, 4, SOFT, 1, "none"))
        s.append(rect(514, y + 34, 122 * (0.7, 0.4, 0.55)[k], 8, 4, CU if hot else SOFT, 0, CU if hot else "rgba(255,255,255,0.25)"))
    s.append(line(pts[1][0], pts[1][1], 478, 220, CU, 1.4, "3 5"))
    return "".join(s)


def m_ontology():
    s = []
    cls = {"top": (CX, 150), "a": (CX - 150, 235), "b": (CX + 150, 235)}
    for k in ("a", "b"):
        s.append(arrow(cls[k][0], cls[k][1] - 20, cls["top"][0] + (-38 if k == "a" else 38), cls["top"][1] + 20, SOFT, 1.3))
    s.append(arrow(cls["a"][0] + 52, 235, cls["b"][0] - 52, 235, CU, 1.6))
    for k, (x, y) in cls.items():
        hot = k == "a"
        s.append(rect(x - 50, y - 19, 100, 38, 19, CU if hot else LINE, 1.7 if hot else 1.4, "#17191e" if hot else INK))
        s.append(rect(x - 24, y - 4, 48, 7, 3, CU if hot else SOFT, 1, "none"))
    s.append(line(150, 300, 650, 300, FAINT, 1, "2 6"))
    s.append(text(150, 292, "schema", SOFT, 11))
    s.append(text(150, 320, "facts", SOFT, 11))
    g = [(230, 380), (310, 430), (350, 355), (450, 400), (540, 350), (590, 425)]
    es = [(0, 1), (0, 2), (2, 3), (3, 4), (4, 5), (1, 3), (3, 5)]
    hot = {(0, 2), (2, 3), (3, 4)}
    for i, j in es:
        s.append(line(*g[i], *g[j], CU if (i, j) in hot else SOFT, 1.7 if (i, j) in hot else 1.1))
    for i in (0, 2):
        s.append(line(g[i][0], g[i][1] - 10, cls["a"][0], cls["a"][1] + 21, SOFT, 1, "3 5"))
    for i in (4, 5):
        s.append(line(g[i][0], g[i][1] - 10, cls["b"][0], cls["b"][1] + 21, SOFT, 1, "3 5"))
    for i, (x, y) in enumerate(g):
        s.append(node(x, y, i in (0, 2, 3, 4), 6))
    return "".join(s)


# ---------- one cover per article ----------

COVERS = {
    "linux": (m_terminal, "FIG. 01 · SYSTEM TUNING"),
    "ai-2023": (m_neural, "FIG. 02 · NEURAL NETWORKS"),
    "data-science-2023": (m_scatter, "FIG. 03 · DATA SCIENCE"),
    "graph-theory": (m_petersen, "FIG. 04 · GRAPH THEORY"),
    "graph-learning": (m_message_passing, "FIG. 05 · MESSAGE PASSING"),
    "bandit": (m_gaussians, "FIG. 06 · MULTI-ARMED BANDITS"),
    "node-classification": (m_classes, "FIG. 07 · NODE CLASSIFICATION"),
    "graph-db-to-python": (lambda: m_transfer(True), "FIG. 08 · DATABASE TO PYTHON"),
    "python-to-graph-db": (lambda: m_transfer(False), "FIG. 09 · PYTHON TO DATABASE"),
    "document-db": (m_documents, "FIG. 10 · DOCUMENT STORE"),
    "infra-as-code": (m_layers, "FIG. 11 · INFRASTRUCTURE AS CODE"),
    "warehouse": (lambda: m_table(False), "FIG. 12 · ANALYTICAL QUERIES"),
    "network": (m_hub, "FIG. 13 · NETWORK TOPOLOGY"),
    "sql-models": (m_dag, "FIG. 14 · MODEL LINEAGE"),
    "dependencies": (m_tree, "FIG. 15 · DEPENDENCY TREE"),
    "containers": (m_containers, "FIG. 16 · CONTAINER CLUSTER"),
    "pipeline": (m_pipeline, "FIG. 17 · DELIVERY PIPELINE"),
    "data-mesh": (m_mesh, "FIG. 18 · DATA MESH"),
    "property-graph": (m_property_graph, "FIG. 19 · PROPERTY GRAPH"),
    "warehouse-advanced": (lambda: m_table(True), "FIG. 20 · PARTITIONED TABLES"),
    "graph-learning-2026": (lambda: m_classes(False), "FIG. 21 · GRAPH LEARNING"),
    "bigquery-ai-functions-sql": (m_ai_sql, "FIG. 22 · AI FUNCTIONS IN SQL"),
    "iceberg-v3-google-cloud-lakehouse": (m_iceberg, "FIG. 23 · OPEN TABLE FORMAT"),
    "terraform-1-16-opentofu-1-13": (m_fork, "FIG. 24 · DIVERGING FORKS"),
    "postgresql-19": (m_replication, "FIG. 25 · REPLICATION"),
    "mcp-stateless-specification-2026": (m_protocol, "FIG. 26 · STATELESS PROTOCOL"),
    "llm-inference-kubernetes-llm-d": (m_inference, "FIG. 27 · CACHE-AWARE ROUTING"),
    "python-3-15-data-engineers": (m_threads, "FIG. 28 · PARALLEL THREADS"),
    "dbt-fusion-engine-2026": (m_columns, "FIG. 29 · COLUMN LINEAGE"),
    "ai-agents-architecture-2026": (m_agent_loop, "FIG. 30 · AGENT LOOP"),
    "graph-databases-gql-2026": (m_graph_tables, "FIG. 31 · GRAPH OVER TABLES"),
    "duckdb-2-0-ducklake": (m_client_server, "FIG. 32 · CLIENT, SERVER, LAKE"),
    "airflow-3-4": (m_task_loop, "FIG. 33 · TASK LOOP"),
    "post-quantum-tls-migration": (m_lattice, "FIG. 34 · LATTICE CRYPTOGRAPHY"),
    "kubernetes-1-38": (m_helm, "FIG. 35 · CLUSTER AND PODS"),
    "ontologies-knowledge-graphs-ai": (m_ontology, "FIG. 36 · ONTOLOGY AND FACTS"),
}

if __name__ == "__main__":
    out = os.path.join("img", "covers")
    os.makedirs(out, exist_ok=True)
    for name, (motif, label) in COVERS.items():
        with open(os.path.join(out, name + ".svg"), "w") as f:
            f.write(frame(motif(), label))
    print(f"{len(COVERS)} covers written to {out}/")
