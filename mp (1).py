import subprocess, sys, time, re, struct, os, math
from collections import Counter
REPO = "deekookmin-stack/deejobs"
BRANCH = "main"
NAV_Y = 2170
BATCH = 40
COLS = ["Road","Concrete","Paving","Brick","Slate","Sand","Soil",
        "Grass","Moss","Lavender","Blossom","Snow","Water","Eraser"]
NOM = {"Road":(178,178,186),"Concrete":(188,188,187),"Paving":(226,210,172),"Brick":(214,85,64),
       "Slate":(82,86,90),"Sand":(236,225,196),"Soil":(124,90,66),"Grass":(179,200,157),"Moss":(128,152,106),
       "Lavender":(200,184,218),"Blossom":(236,210,215),"Snow":(241,244,247),"Water":(166,203,211)}
PROG = os.path.expanduser("~/.mp_prog")

def die(m):
    print("STOP:", m); sys.exit(1)

def adb_reconnect():
    try: subprocess.run(["adb", "reconnect"], capture_output=True, timeout=30)
    except Exception: pass

def adb(*a):
    for k in range(3):
        try:
            return subprocess.run(["adb"] + list(a), capture_output=True, timeout=60).stdout
        except subprocess.TimeoutExpired:
            print("adb did not answer in 60 s, reconnecting (try %d of 3)" % (k + 1))
            adb_reconnect(); time.sleep(3)
    die("adb is not responding. Check Wireless debugging, then run the same command again.")

def shot():
    d = adb("exec-out", "screencap")
    if len(d) < 100: die("screencap failed (is adb connected?)")
    w, h = struct.unpack("<II", d[:8])
    hdr = len(d) - w * h * 4
    if not 0 <= hdr <= 64: die("unexpected screenshot format")
    def px(x, y):
        o = hdr + (y * w + x) * 4
        return d[o], d[o+1], d[o+2]
    return w, h, px

def nodes():
    x = adb("exec-out", "uiautomator", "dump", "/dev/tty").decode("utf8", "ignore")
    res = []
    for n in re.findall(r"<node [^>]*>", x):
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', n))
        m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", a.get("bounds", ""))
        if m:
            l, t, r, b = map(int, m.groups())
            res.append((a.get("text", ""), a.get("content-desc", ""), (l+r)//2, (t+b)//2))
    return res

def find(name, ymin=0):
    for t, c, x, y in nodes():
        if name.lower() in (t.strip().lower(), c.strip().lower()) and ymin < y < NAV_Y:
            return x, y
    return None

GB = {"h": None, "fb": False}

def get_band(h):
    if GB["fb"]: return int(h * 0.46), int(h * 0.72)
    nd = nodes()
    drag = [y for t, c, x, y in nd if t.strip().lower().startswith("drag to")]
    if not drag:
        print("note: 'Drag to' text not found, using default band")
        GB["fb"] = True
        return int(h * 0.46), int(h * 0.72)
    yb = max(drag)
    tt = [y for t, c, x, y in nd if t.strip() == "Ma City" and y < yb and yb - y < 900]
    top = (max(tt) + 16) if tt else yb - 700
    return top, yb - 14

def current_band():
    if GB["fb"] and GB["h"]: return int(GB["h"] * 0.46), int(GB["h"] * 0.72)
    w, h, px = shot(); GB["h"] = h
    return get_band(h)

def longest(flags, lo):
    best = (0, 0); s = None
    for i, f in enumerate(list(flags) + [False]):
        if f and s is None: s = i
        if not f and s is not None:
            if i - s > best[1] - best[0]: best = (s, i)
            s = None
    return best[0] + lo, best[1] + lo

def locate(px, w, y0, y1):
    xa, xb = int(w * 0.06), w - int(w * 0.05) - 75
    cc = Counter()
    for x in range(xa + 4, xa + 24, 4):
        for y in range(y0 + 10, y1 - 10, 6):
            p = px(x, y); cc[(p[0] // 8, p[1] // 8, p[2] // 8)] += 1
    k = cc.most_common(1)[0][0]
    bg = (k[0] * 8 + 4, k[1] * 8 + 4, k[2] * 8 + 4)
    def nb(p):
        return abs(p[0]-bg[0]) > 6 or abs(p[1]-bg[1]) > 6 or abs(p[2]-bg[2]) > 6
    rows = [sum(1 for x in range(xa, xb, 3) if nb(px(x, y))) >= 60 for y in range(y0, y1)]
    t, b = longest(rows, y0)
    if b - t < 200: die("map not found. Open Ground tab, 2D view ON, whole map visible.")
    cols = [sum(1 for y in range(t, b, 3) if nb(px(x, y))) >= 60 for x in range(xa, xb)]
    l, r = longest(cols, xa)
    mw, mh = r - l, b - t
    if mw < 200 or abs(mw - mh) > 0.05 * mw:
        die("map not square (%dx%d). Is 2D view ON and the whole map visible?" % (mw, mh))
    return l, t, (mw + mh) / 2

def measure(band):
    w, h, px = shot()
    return locate(px, w, band[0], band[1]), px

def grid_n(px, m):
    l, t, s = m
    ys = list(range(int(t + s * 0.08), int(t + s * 0.92), 3))
    xs = list(range(int(l) + 1, int(l + s) - 1))
    prof = []
    for x in xs:
        v = 0
        for y in ys:
            p = px(x, y); v += p[0] + p[1] + p[2]
        prof.append(v / len(ys))
    mu = sum(prof) / len(prof); prof = [v - mu for v in prof]
    best = (0, 5.0); pw = []
    for k in range(200):
        P = 5.0 + 0.02 * k
        re_ = sum(v * math.cos(2 * math.pi * i / P) for i, v in enumerate(prof))
        im_ = sum(v * math.sin(2 * math.pi * i / P) for i, v in enumerate(prof))
        p = re_ * re_ + im_ * im_; pw.append(p)
        if p > best[0]: best = (p, P)
    pw.sort()
    return s / best[1], best[0] / (pw[len(pw) // 2] + 1e-9)

def settle(s0):
    prev = None
    for _ in range(8):
        band = current_band()
        m, px = measure(band)
        if prev and abs(m[0]-prev[0]) <= 1.5 and abs(m[1]-prev[1]) <= 1.5 and abs(m[2]-prev[2]) <= 2:
            if abs(m[2] - s0) > 0.08 * s0: die("map size changed more than 8%")
            return m, px
        prev = m; time.sleep(0.6)
    die("map keeps moving")

def tap(x, y, pause=0.25):
    if y >= NAV_Y: die("refusing to tap in nav-bar zone")
    adb("shell", "input", "tap", str(int(x)), str(int(y)))
    time.sleep(pause)

def batch(pts, pause, off=(0, 0)):
    for x, y in pts:
        if y + off[1] >= NAV_Y: die("refusing to tap in nav-bar zone")
    cmd = ";".join("input tap %d %d;sleep %s" % (x + off[0], y + off[1], pause) for x, y in pts)
    for k in range(4):
        try:
            r = subprocess.run(["adb", "shell", cmd], capture_output=True, timeout=len(pts) * (float(pause) + 1.0) + 30)
            if r.returncode == 0: return
            print("adb error, retrying:", r.stderr[:80])
        except subprocess.TimeoutExpired:
            print("adb did not answer, reconnecting (try %d of 4)" % (k + 1)); adb_reconnect()
        time.sleep(3)
    die("adb connection lost. Reconnect, then run: mpl job CODE resume")

def pick(name, draw_y):
    nd = nodes()
    cand = [(x, y) for t, c, x, y in nd
            if name.lower() in (t.strip().lower(), c.strip().lower()) and draw_y + 40 < y < NAV_Y]
    if cand:
        x, y = cand[0]
    else:
        i = COLS.index(name)
        x = 132 + (i % 7) * 136; y = draw_y + 147 + (i // 7) * 89
        print("WARNING: '%s' not found by text, using fallback position" % name)
    if y >= NAV_Y: die("colour buttons hidden behind the bottom bar: scroll the page up a little")
    tap(x, y, 0.6)

def parse(txt):
    cfg = dict(pause="0.25", name="", size="0", base="", skip="", twice="")
    tiles = []; cur = None
    for ln in txt.splitlines():
        ln = ln.split("#")[0].strip()
        if not ln: continue
        if ln.startswith("@"):
            cfg[ln[1:]] = "1"; continue
        if re.match(r"^[a-z_]+=", ln):
            k, v = ln.split("=", 1); cfg[k] = v.strip(); continue
        m = re.match(r"^(\d+)\.(\d+)(?:-(\d+))?$", ln)
        if m:
            if not cur: die("tile line before any colour line")
            r, c = int(m[1]), int(m[2]); c2 = int(m[3] or c)
            lim = int(cfg["size"]) - 1
            if lim >= 0 and (r > lim or c2 > lim): die("tile out of range: " + ln)
            tiles += [(cur, r, cc) for cc in range(c, c2 + 1)]
            continue
        n = ln.capitalize()
        if n not in COLS: die("unknown line: " + ln)
        cur = n
    return cfg, tiles

def changed(px0, px1, pts):
    n = 0
    for x, y in pts:
        a = px0(x, y); b = px1(x, y)
        if abs(a[0]-b[0]) + abs(a[1]-b[1]) + abs(a[2]-b[2]) > 45: n += 1
    return n

def tile_pt(m, r, c, size):
    l, t, s = m
    return int(l + (c + .5) * s / size), int(t + (r + .5) * s / size)

def jitter(m, size, rnd):
    j = max(1, int(m[2] / size * 0.3))
    return [(j, 0), (-j, j), (j, -j)][rnd]

def repair(group, col, s0, pause, size):
    for rnd in range(4):
        m, px = measure(current_band())
        if abs(m[2] - s0) > 0.08 * s0: die("map size changed more than 8%")
        cs = {}
        for rc in group:
            x, y = tile_pt(m, rc[0], rc[1], size)
            v = [px(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
            cs[rc] = tuple(sorted(p[k] for p in v)[4] for k in range(3))
        vals = list(cs.values())
        ref = tuple(sorted(c[k] for c in vals)[len(vals) // 2] for k in range(3))
        miss = [rc for rc, cv in cs.items() if sum(abs(cv[k] - ref[k]) for k in range(3)) > 100]
        print("%s check %d: %d of %d tiles missing" % (col, rnd + 1, len(miss), len(group)))
        if not miss or rnd == 3: return m
        off = jitter(m, size, rnd)
        pts = [tile_pt(m, r, c, size) for r, c in miss]
        for k in range(0, len(pts), BATCH): batch(pts[k:k + BATCH], pause, off)
        time.sleep(0.5)

def verify_all(tiles, s0, pause, draw_y, size, base=""):
    exp = {}
    for col, r, c in tiles: exp[(r, c)] = col
    if base:
        for r in range(size):
            for c in range(size): exp.setdefault((r, c), base)
    dist = lambda a, b: sum(abs(a[k] - b[k]) for k in range(3))
    for rnd in range(4):
        m, px = measure(current_band())
        if abs(m[2] - s0) > 0.08 * s0: die("map size changed more than 8%")
        cv = {}
        for rc in exp:
            x, y = tile_pt(m, rc[0], rc[1], size)
            v = [px(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
            cv[rc] = tuple(sorted(p[k] for p in v)[4] for k in range(3))
        ref = dict(NOM)
        for col in set(exp.values()):
            vs = [cv[rc] for rc in exp if exp[rc] == col]
            if len(vs) >= 8 and col in NOM:
                ref[col] = tuple(sorted(v[k] for v in vs)[len(vs) // 2] for k in range(3))
        bad = {}
        for rc, col in exp.items():
            if col not in ref: continue
            best = min(ref, key=lambda q: dist(cv[rc], ref[q]))
            if best != col and dist(cv[rc], ref[col]) - dist(cv[rc], ref[best]) > 24:
                bad.setdefault(col, []).append(rc)
        n = sum(len(v) for v in bad.values())
        print("final check %d: %d tiles to fix" % (rnd + 1, n))
        if n == 0 or rnd == 3:
            if n: print("still wrong:", ", ".join("%d.%d" % rc for l in bad.values() for rc in l[:20]))
            return n
        off = jitter(m, size, rnd)
        for col, lst in bad.items():
            pick(col, draw_y)
            pts = [tile_pt(m, r, c, size) for r, c in lst]
            for k in range(0, len(pts), BATCH): batch(pts[k:k + BATCH], pause, off)
        time.sleep(0.5)

def job(code, resume, dry=False):
    url = "https://raw.githubusercontent.com/%s/%s/%s.txt" % (REPO, BRANCH, code)
    txt = subprocess.run(["curl", "-fsSL", "--max-time", "60", url], capture_output=True).stdout.decode("utf8", "ignore")
    if not txt: die("download failed: " + url)
    cfg, tiles = parse(txt)
    pause = max(0.25, float(cfg["pause"]))
    size = int(cfg["size"])
    start = 0
    if resume and os.path.exists(PROG):
        c, v = open(PROG).read().split()
        if c == code: start = int(v)
    m, px = measure(current_band()); s0 = m[2]
    gn, conf = grid_n(px, m)
    if size == 0:
        size = int(round(gn)); print("job has no size, using the measured", size)
    elif conf >= 15 and abs(gn - size) > 2.5:
        die("the map on screen has about %.0f tiles per side, but this job is for %d. Nothing was painted." % (gn, size))
    elif conf < 15:
        print("warning: could not verify the tile count (measured %.1f)" % gn)
    base = cfg["base"].capitalize()
    if base and base not in NOM: die("unknown base colour: " + base)
    if base and start == 0:
        near = 0
        for r in range(size):
            for c in range(size):
                x, y = tile_pt(m, r, c, size); p = px(x, y)
                if sum(abs(p[k] - NOM[base][k]) for k in range(3)) < 120: near += 1
        print("plot looks %d%% %s" % (100 * near // (size * size), base))
        if near < 0.6 * size * size:
            die("this job needs the whole plot filled with %s first. Nothing was painted." % base)
    if cfg["skip"] == "painted":
        cvv = {}
        for col, r, c in tiles:
            if (r, c) not in cvv:
                x, y = tile_pt(m, r, c, size)
                v = [px(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
                cvv[(r, c)] = tuple(sorted(p[k] for p in v)[4] for k in range(3))
        cand = [v for v in cvv.values() if min(v) >= 215 and max(v) - min(v) <= 14]
        if len(cand) < 20: die("no blank-looking tiles found on the screen, so there is nothing to fill")
        qc = Counter((v[0] // 6, v[1] // 6, v[2] // 6) for v in cand).most_common(1)[0][0]
        blank = (qc[0] * 6 + 3, qc[1] * 6 + 3, qc[2] * 6 + 3)
        print("blank tile colour on screen:", blank)
        keep = [t for t in tiles if sum(abs(cvv[(t[1], t[2])][k] - blank[k]) for k in range(3)) <= 30]
        print("blank tiles to paint: %d of %d (the rest are already painted and are left alone)" % (len(keep), len(cvv)))
        tiles = keep; start = 0
    n = len(tiles)
    if n == 0: die("nothing left to paint")
    if dry:
        print("plan:", ", ".join("%s %d" % kv for kv in Counter(t[0] for t in tiles).most_common()))
        print("plan only: no taps were made"); return
    gs = [0] * n; ge = [n] * n
    for k in range(n):
        gs[k] = k if k == 0 or tiles[k][0] != tiles[k-1][0] else gs[k-1]
    for k in range(n - 1, -1, -1):
        ge[k] = k + 1 if k == n - 1 or tiles[k][0] != tiles[k+1][0] else ge[k+1]
    if start >= n: die("nothing left to paint")
    d = find("Draw")
    if not d: die("Draw button not found: open the Ground tab")
    tap(d[0], d[1], 0.6)
    print("job", cfg["name"], n, "taps, size", size, "starting at", start)
    i = start; cur = None; verified = False; first = True
    while i < n:
        col = tiles[i][0]
        if col != cur:
            pick(col, d[1]); cur = col
        pts = []; j = i
        lim = 1 if first else BATCH
        while j < n and tiles[j][0] == col and len(pts) < lim:
            pts.append(tile_pt(m, tiles[j][1], tiles[j][2], size)); j += 1
        batch(pts, pause)
        i = j
        open(PROG, "w").write("%s %d" % (code, i))
        time.sleep(0.4)
        if first:
            m, px1 = settle(s0); first = False
        else:
            m1, px1 = measure(current_band())
            if abs(m1[0]-m[0]) > 3 or abs(m1[1]-m[1]) > 3 or abs(m1[2]-m[2]) > 0.015 * m[2]:
                die("map moved while painting (tile %d). Nothing more was tapped." % i)
            m = m1
        if not verified and col not in ("Snow", "Eraser", "Concrete") and not os.environ.get("NOCHECK"):
            ch = changed(px, px1, pts)
            if ch < 0.3 * len(pts):
                die("taps did not change the map (%d of %d). If the tiles already have this colour, run again with NOCHECK=1 in front." % (ch, len(pts)))
            verified = True
        px = px1
        print("%d/%d" % (i, n))
        if i == ge[i - 1] and ge[i - 1] - gs[i - 1] >= 6:
            group = [(tiles[k][1], tiles[k][2]) for k in range(gs[i - 1], ge[i - 1])]
            m = repair(group, col, s0, pause, size)
            m, px = measure(current_band())
    for kp, col in enumerate([x.strip().capitalize() for x in cfg["twice"].split(",") if x.strip()]):
        pts = [tile_pt(m, r, c, size) for cc, r, c in tiles if cc == col]
        if pts:
            print("second pass for %s: %d tiles" % (col, len(pts)))
            pick(col, d[1])
            off = jitter(m, size, kp % 3)
            for k in range(0, len(pts), BATCH): batch(pts[k:k + BATCH], pause, off)
            time.sleep(0.5); m, px = measure(current_band())
    left = verify_all(tiles, s0, pause, d[1], size, base)
    print("finished" if left == 0 else "finished, but %d tiles are still wrong" % left)
    print("Now check the map and tap Save city yourself")

a = sys.argv[1:]
if not a: die("commands: map | grid | plan CODE | find NAME | tap R C [Colour] | job CODE [resume]")
if a[0] == "map":
    m, px = measure(current_band()); print("left=%d top=%d size=%.1f" % m)
elif a[0] == "grid":
    m, px = measure(current_band()); gn, conf = grid_n(px, m)
    print("tiles per side about %.1f (confidence %.0f)" % (gn, conf))
elif a[0] == "find": print(find(a[1]))
elif a[0] == "tap":
    m, px = measure(current_band()); gn, conf = grid_n(px, m); size = int(round(gn))
    r, c = int(a[1]), int(a[2])
    if len(a) > 3:
        d = find("Draw")
        if not d: die("Draw button not found")
        pick(a[3].capitalize(), d[1])
    x, y = tile_pt(m, r, c, size); print("map has %d tiles per side; tapping %d,%d" % (size, x, y)); tap(x, y)
elif a[0] == "job": job(a[1], "resume" in a[2:])
elif a[0] == "plan": job(a[1], False, True)
