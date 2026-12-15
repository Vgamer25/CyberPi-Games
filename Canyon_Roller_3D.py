# Canyon Roller 3D for the Makeblock CyberPi (mBlock 5 -> Python editor -> Upload mode)
# Joystick left/right: steer | Up or A: jump | hold B: boost | A: start | B on menus: settings
#
# How it gets both sharp AND fast: nothing big is sent to the screen while you play.
# At startup the canyon is pre-rendered (curving, striped, textured) and stored as ready-made
# sprites; each frame just shows the right one. Boulders, crystals and the ball are small
# sprites that the board moves and scales natively. If the board cannot do transparent sprites
# (checked at startup) the game falls back to the older full-frame mode.
# Settings (B on the menus): left/right = Quality (background resolution), up = Sound.
import cyberpi, time, random, math, gc

ZP = 2.0                  # distance of the ball from the camera
TARGET_MS = 60            # AUTO accepts a resolution if one frame takes less than this (ms)
FORCE_W = None            # 16, 32, 48, 64 or 96 to start on a fixed resolution
QUAL = ('AUTO', 16, 32, 48, 64, 96)
NATIVE = False
TRANS = (False, None, '')
WHY = ''
MADE = []
BGS = POOL = BALLS = SHAD = FLASHB = None
cur_bg = cur_ball = None
prev_used = [0, 0, 0, 0]
flash_on = False
F = 1.0
BRN = 11
RBW, RBH, GBW, GBH = 24, 18, 16, 22
NL, SP = 5, .8
PH = 4                    # road scroll phases
CURV = (-1.6, -0.8, 0.0, 0.8, 1.6)
FOG = (240, 176, 122)
WALLSETS = (((176, 96, 52), (214, 160, 98), (240, 235, 225), (104, 80, 66)),
            ((158, 84, 46), (198, 146, 86), (205, 60, 40), (94, 72, 60)))
RK = ((205, 190, 175), (165, 150, 140), (105, 92, 86))
GCOL = ((40, 220, 255), (255, 80, 210), (255, 200, 40))
MODE_TXT = ''
SPEEDS = (('Slow', .6), ('Normal', .8), ('Fast', 1.0))
SPD = 0                   # default speed: Slow
TMP = []
MUTED = False
VOL_ON = 60               # volume used when sound is on (0-100)


_yc = [0]


def yld():
    _yc[0] += 1
    if _yc[0] & 127 == 0:
        try:
            time.sleep_ms(1)
        except Exception:
            time.sleep(0.001)


def rgb(c):
    yld()
    return (int(c[0]) << 16) | (int(c[1]) << 8) | int(c[2])


def mix(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def c8(v):
    return 0 if v < 0 else (255 if v > 255 else int(v))


def shade(c, f):
    yld()
    return (c8(c[0] * f) << 16) | (c8(c[1] * f) << 8) | c8(c[2] * f)


def nz(x, y):
    return (((x * 131 + y * 197 + x * y * 13) >> 1) & 15) / 7.5 - 1.0


ROADC = (104 << 16) | (80 << 8) | 66


def bl(c, d, t):
    yld()
    # colour c drawn over colour d with coverage t (0..1): anti-aliasing
    return ((c8(((c >> 16) & 255) * t + ((d >> 16) & 255) * (1 - t)) << 16)
            | (c8(((c >> 8) & 255) * t + ((d >> 8) & 255) * (1 - t)) << 8)
            | c8((c & 255) * t + (d & 255) * (1 - t)))


def put_aa(row, a, b, c, last=False):
    ia = int(math.ceil(a))
    ib = int(math.floor(b)) if last else int(math.ceil(b))
    if ib > ia:
        put(row, ia, ib, c)
    if ia - a > .02 and 0 <= ia - 1 < W:
        row[ia - 1] = bl(c, row[ia - 1], ia - a)
    if last and b - ib > .02 and 0 <= ib < W:
        row[ib] = bl(c, row[ib], b - ib)


def put(row, a, b, c):
    if a < 0:
        a = 0
    if b > W:
        b = W
    if b > a:
        row[a:b] = [c] * (b - a)


def putl(row, a, lst):
    b = a + len(lst)
    lo = 0
    if a < 0:
        lo = -a
        a = 0
    if b > W:
        lst = lst[:len(lst) - (b - W)]
        b = W
    if b > a:
        row[a:b] = lst[lo:]


def putf(pix, y, a, b, c):
    if y < 0 or y >= W:
        return
    if a < 0:
        a = 0
    if b > W:
        b = W
    if b > a:
        o = y * W
        pix[o + a:o + b] = [c] * (b - a)


def make_ball(k):
    spans = []
    for dy in range(-BR, BR + 1):
        row, x0 = [], None
        for dx in range(-BR, BR + 1):
            nx, ny = dx / (BR + .5), dy / (BR + .5)
            d = nx * nx + ny * ny
            if d > 1:
                continue
            if x0 is None:
                x0 = dx
            nzz = math.sqrt(1 - d)
            dot = max(0.0, -.45 * nx - .55 * ny + .7 * nzz)
            st = int(math.floor((math.asin(ny) + k * math.pi / 4) / (math.pi / 4))) & 1
            base = (217, 138, 58) if st else (200, 205, 215)
            b = .3 + .7 * dot
            sp = (dot ** 18) * 200
            row.append(rgb((min(255, base[0] * b + sp), min(255, base[1] * b + sp), min(255, base[2] * b + sp))))
        if row:
            spans.append((dy, x0, row))
    return spans


def make_bg(curv, ph):
    pix = []
    cxf = HALF + curv * K * K * CF
    cxi = int(cxf)
    for y in range(HZ):
        row = RT[y][:]
        S = SK[y]
        L = len(S) // 2
        a = cxf - GHF[y]
        b = cxf + GHF[y]
        ia = int(math.ceil(a))
        ib = int(math.floor(b))
        x0 = max(0, ia)
        x1 = min(W, ib)
        if x1 > x0:
            row[x0:x1] = S[x0 - cxi + L:x1 - cxi + L]
        if 0 <= ia - 1 < W and ia - a > .02:
            row[ia - 1] = bl(S[ia - 1 - cxi + L], row[ia - 1], ia - a)
        if 0 <= ib < W and b - ib > .02:
            row[ib] = bl(S[ib - cxi + L], row[ib], b - ib)
        pix += row
    for y in range(HZ, W):
        hw = HWF[y]
        cen = HALF + curv * ZC[y]
        s = int((ph * (8.0 / PH) + ZD[y]) * .25) & 1
        sh, ru, rd, ln = T[y][s][1], T[y][s][2], T[y][s][3], T[y][s][4]
        row = WT[y][s][:]
        rw = hw / 6.0 + .6
        sw = hw / 3.0 + .6
        a0 = cen - hw - rw - sw
        put_aa(row, a0, a0 + sw, sh)
        put_aa(row, a0 + sw, a0 + sw + rw, ru)
        put_aa(row, cen - hw, cen + hw, rd)
        put_aa(row, cen + hw, cen + hw + rw, ru)
        put_aa(row, cen + hw + rw, cen + hw + rw + sw, sh, True)
        if s and hw > 3:
            lw = max(.6, hw * .035)
            put_aa(row, cen - lw, cen + lw, ln, True)
        pix += row
    return pix


def setup(w, nl=5, native=False, ph=4):
    global PH, HWF, GHF, NL, SP, CURV, W, HZ, G, K, PW, CF, OS, SCALE, BR, HALF, HW, ZD, ZC, T, WT, RT, SK, BALL, BG
    PH = ph
    BG = BALL = None
    free_native()
    gc.collect()
    NL = nl
    SP = 3.2 / (nl - 1)
    CURV = tuple((i - (nl - 1) / 2.0) * SP for i in range(nl))
    W = w
    HZ = int(w * .38)
    G = w - HZ
    K = G * ZP
    PW = .46 * w / G
    CF = .18 * w / (K * K)
    OS = .2 * w / G
    SCALE = 128 * 100 // w
    BR = max(2, int(w * .09))
    HALF = w / 2
    HW, ZD, ZC, T, WT, RT, SK = {}, {}, {}, {}, {}, {}, {}
    HWF, GHF = {}, []
    for y in range(HZ, W):
        n = y - HZ + 1
        HW[y] = max(1, int(n * PW))
        HWF[y] = n * PW
        ZD[y] = K / n
        ZC[y] = ZD[y] * ZD[y] * CF
        f = max(0.0, 1 - n / G) ** 1.5 * .85
        T[y], WT[y] = [], []
        for wl, sh, ru, rd in WALLSETS:
            T[y].append((rgb(mix(wl, FOG, f)), rgb(mix(sh, FOG, f)), rgb(mix(ru, FOG, f)),
                         rgb(mix(rd, FOG, f)), rgb(mix((255, 214, 120), FOG, f))))
            base = mix(wl, FOG, f)
            WT[y].append([shade(base, (1.0 if x < HALF else .7) * (1 + .025 * nz(x, y))) for x in range(W)])
    for y in range(HZ):
        u = y / HZ
        base = mix(mix((60, 28, 20), (125, 66, 40), u), FOG, u ** 3 * .7)
        st = 1.1 if (y // 2) & 1 else .95
        RT[y] = [shade(base, (1.0 if x < HALF else .7) * st * (1 + .03 * nz(x, y))) for x in range(W)]
        gh = W * (.10 + .22 * u)
        GHF.append(gh)
        L = int(gh) + 3
        sky = mix((40, 70, 140), (245, 190, 130), u ** 1.5)
        strip = []
        for i in range(-L, L + 1):
            d = math.sqrt(i * i + (y - (HZ - 3)) ** 2)
            g = max(0.0, 1 - d / (W * .22))
            strip.append(rgb((255, 250, 220)) if d < W * .045 else rgb(mix(sky, (255, 225, 160), g * g)))
        SK[y] = strip
    if native:
        make_native()
    else:
        BALL = [make_ball(k) for k in range(8)]
        BG = [[make_bg(c, p) for p in range(PH)] for c in CURV]
    gc.collect()


def draw_rock(pix, sx, y, s):
    putf(pix, y, sx - s // 2, sx + s // 2 + 1, rgb((30, 18, 14)))
    for j in range(s):
        hj = int(.55 * s * math.sqrt(1 - (j / s) ** 2))
        yy = y - 1 - j
        putf(pix, yy, sx - hj, sx + 1, rgb(RK[0]) if j >= s * .65 else rgb(RK[1]))
        putf(pix, yy, sx + 1, sx + hj + 1, rgb(RK[2]))


def draw_gem(pix, sx, y, s, k):
    g = max(1, s // 2)
    cy = y - g - 2
    lt, dk = rgb(GCOL[k]), shade(GCOL[k], .55)
    putf(pix, y, sx - g // 2, sx + g // 2 + 1, rgb((30, 18, 14)))
    for j in range(-g, g + 1):
        hj = g - abs(j)
        putf(pix, cy + j, sx - hj, sx + 1, lt)
        putf(pix, cy + j, sx + 1, sx + hj + 1, dk)
    if g >= 2:
        putf(pix, cy - g // 2, sx - 1, sx, rgb((255, 255, 255)))


def render(ci, ph, objs, pl, jy, ball_i, blink, flash):
    pix = BG[ci][ph][:]
    curv = CURV[ci]
    for o in reversed(objs):
        zd = o[0]
        if o[2] == 0 or zd < ZP or zd > K:
            continue
        n = int(K / zd)
        y = HZ + n - 1
        if y >= W or n < 1:
            continue
        sx = int(HALF + curv * zd * zd * CF + o[1] * n * PW)
        s = max(1, int(n * OS * (1.15 if o[2] == 1 else .9)))
        if o[2] == 1:
            draw_rock(pix, sx, y, s)
        else:
            draw_gem(pix, sx, y, s, o[2] - 2)
    bx = max(BR, min(W - BR - 1, int(HALF + pl * HW[W - 1])))
    by = W - 2 - BR - int(jy * .18 * W)
    putf(pix, W - 1, bx - BR + int(jy * 3), bx + BR + 1 - int(jy * 3), rgb((30, 18, 14)))
    if not blink:
        for dy, dx, cols in BALL[ball_i]:
            yy = by + dy
            xx = bx + dx
            if 0 <= yy < W and xx >= 0 and xx + len(cols) <= W:
                o = yy * W + xx
                pix[o:o + len(cols)] = cols
    if flash:
        for y in range(2):
            putf(pix, y, 0, W, rgb((255, 70, 40)))
    return pix


def free_native():
    global cur_bg, cur_ball, prev_used
    for sp in MADE:
        try:
            sp.delete()
        except Exception:
            pass
    del MADE[:]
    cur_bg = cur_ball = None
    prev_used = [0, 0, 0, 0]


def mk(bmp, w, h, pct=100):
    sp = cyberpi.sprite()
    MADE.append(sp)
    sp.draw_pixel(bmp, w, h)
    sp.set_size(pct)
    sp.hide()
    return sp


def probe():
    # which pixel value draws as transparent (0, None or -1)? returns (ok, value, note)
    cyberpi.background.fill(20, 8, 4)
    readable = True
    for v in (0, None, -1):
        try:
            sp = cyberpi.sprite()
            sp.draw_pixel([0xFF0000, v, v, v, 0x00FF00] * 5, 5, 5)
            sp.move_to(64, 64)
            cyberpi.screen.render()
            try:
                cols = [int(str(cyberpi.screen.color_get(x, 64)).replace('0x', ''), 16) for x in range(60, 69)]
            except Exception:
                cols = None
            sp.delete()
            cyberpi.screen.render()
            if cols is None or not any((c >> 16) > 200 and (c & 255) < 60 for c in cols):
                readable = False           # cannot see the test sprite at all: cannot verify
                break
            c = cols[4]
            if abs((c >> 16) - 20) < 10 and abs(((c >> 8) & 255) - 8) < 10 and abs((c & 255) - 4) < 10:
                return (True, v, '')
        except Exception:
            pass
    if not readable:
        return (True, 0, '?')              # cannot verify: assume 0 is the empty pixel
    return (False, None, 'no clear pixel')


def ball_bmp(k, r):
    TV = TRANS[1]
    out = []
    R_ = r + .5
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            nx, ny = dx / R_, dy / R_
            dd = math.sqrt(nx * nx + ny * ny)
            cov = max(0.0, min(1.0, R_ - dd * R_ + .5))
            if cov <= 0:
                out.append(TV)
                continue
            d = min(1.0, dd * dd)
            dot = max(0.0, -.45 * nx - .55 * ny + .7 * math.sqrt(1 - d))
            st = int(math.floor((math.asin(max(-1.0, min(1.0, ny))) + k * math.pi / 4) / (math.pi / 4))) & 1
            base = (217, 138, 58) if st else (200, 205, 215)
            b = .3 + .7 * dot
            sp = (dot ** 18) * 200
            col = rgb((min(255, base[0] * b + sp), min(255, base[1] * b + sp), min(255, base[2] * b + sp))) or 1
            out.append(col if cov >= 1 else bl(col, ROADC, cov))
    return out


def rock_bmp():
    TV = TRANS[1]
    out = []
    for y in range(RBH):
        for x in range(RBW):
            u = (x - (RBW - 1) / 2.0) / (RBW / 2.0)
            v = (RBH - 1 - y) / (RBH - 1.0)
            e = math.sqrt(max(0.0, 1 - u * u)) * .98
            cov = max(0.0, min(1.0, (e - v) * (RBH - 1) + .5))
            if cov <= 0:
                out.append(TV)
                continue
            if v < .1:
                col = rgb((34, 20, 16))
            else:
                f = (.5 + .7 * (.55 - .5 * u + .6 * v)) * (1 + .12 * nz(x, y))
                if v > e - .14:
                    f *= .7
                col = shade((150, 135, 125), f) or 1
            out.append(col if cov >= 1 else bl(col, ROADC, cov))
    return out


def gem_bmp(k):
    TV = TRANS[1]
    out = []
    for y in range(GBH):
        for x in range(GBW):
            d = abs(x - 7.5) / 8.0 + abs(y - 10.5) / 11.0
            cov = max(0.0, min(1.0, (1 - d) * 9 + .5))
            if cov <= 0:
                out.append(TV)
                continue
            f = 1.0 if x < 8 else .6
            if d > .82:
                f *= .55
            col = rgb((255, 255, 255)) if abs(x - 5) + abs(y - 6) <= 2 else (shade(GCOL[k], f) or 1)
            out.append(col if cov >= 1 else bl(col, ROADC, cov))
    return out


def make_native():
    global BGS, POOL, BALLS, SHAD, FLASHB, F
    F = 128.0 / W
    BGS = []
    for c in CURV:
        row = []
        for p in range(PH):
            sp = mk(make_bg(c, p), W, W, SCALE)
            sp.z_min()
            row.append(sp)
        BGS.append(row)
    rb, TV = rock_bmp(), TRANS[1]
    POOL = [[mk(rb, RBW, RBH) for _ in range(6)]]
    for k in range(3):
        gb = gem_bmp(k)
        POOL.append([mk(gb, GBW, GBH) for _ in range(4)])
    BALLS = [mk(ball_bmp(k / 2.0, BRN), 2 * BRN + 1, 2 * BRN + 1) for k in range(4)]
    sh = []
    for y in range(7):
        for x in range(2 * BRN + 1):
            u = (x - BRN) / (BRN + .5)
            v = (y - 3) / 3.5
            q_ = u * u + v * v
            sh.append(TV if q_ > 1.15 else bl(rgb((30, 18, 14)), ROADC, .7 * max(0.0, min(1.0, (1.15 - q_) * 4))))
    SHAD = mk(sh, 2 * BRN + 1, 7)
    FLASHB = mk([rgb((255, 70, 40))] * 128, 64, 2, 200)


def native_hide():
    global cur_bg, cur_ball, prev_used, flash_on
    if cur_bg is not None:
        cur_bg.hide()
    cur_bg = cur_ball = None
    for pool in POOL:
        for sp in pool:
            sp.hide()
    for sp in BALLS:
        sp.hide()
    SHAD.hide()
    FLASHB.hide()
    prev_used = [0, 0, 0, 0]
    flash_on = False


def frame_native(ci, ph, objs, pl, jy, ball_i, blink, flash):
    global cur_bg, cur_ball, prev_used, flash_on
    ball_i &= 3
    b = BGS[ci][ph]
    if b is not cur_bg:
        b.show()
        if cur_bg is not None:
            cur_bg.hide()
        cur_bg = b
    curv = CURV[ci]
    used = [0, 0, 0, 0]
    cnt = [0, 0, 0, 0]
    sel = []
    for o in objs:                     # nearest first, so near objects always get a sprite
        if o[2] == 0 or o[0] < ZP or o[0] > K:
            continue
        ix = 0 if o[2] == 1 else o[2] - 1
        if cnt[ix] < len(POOL[ix]):
            cnt[ix] += 1
            sel.append(o)
    for o in reversed(sel):            # draw far to near
        zd, kind = o[0], o[2]
        idx = 0 if kind == 1 else kind - 1
        pool = POOL[idx]
        u = used[idx]
        if u >= len(pool):
            continue
        n = K / zd
        wpx = n * OS * 1.27 * F
        if wpx < 2:
            continue
        sx = (HALF + curv * zd * zd * CF + o[1] * n * PW) * F
        yb = (HZ + n) * F
        if kind == 1:
            pct = max(1, int(100 * wpx / RBW))
            cy = yb - pct * RBH / 200.0
        else:
            pct = max(1, int(100 * wpx * .8 / GBW))
            cy = yb - pct * GBH * .0072
        sp = pool[u]
        sp.set_size(pct)
        sp.move_to(int(sx), int(cy))
        sp.show()
        sp.z_max()
        used[idx] = u + 1
    for i in range(4):
        for j in range(used[i], prev_used[i]):
            POOL[i][j].hide()
    prev_used = used
    if blink:
        if cur_ball is not None:
            BALLS[cur_ball].hide()
            cur_ball = None
        SHAD.hide()
    else:
        bx = int(max(BRN + 1, min(127 - BRN, (HALF + pl * HW[W - 1]) * F)))
        by = 120 - BRN - int(jy * .18 * 128)
        if ball_i != cur_ball:
            BALLS[ball_i].show()
            if cur_ball is not None:
                BALLS[cur_ball].hide()
            cur_ball = ball_i
        SHAD.set_size(int(100 * (1 - min(.5, jy * .35))))
        SHAD.move_to(bx, 124)
        SHAD.show()
        SHAD.z_max()
        BALLS[ball_i].move_to(bx, by)
        BALLS[ball_i].z_max()
    if flash != flash_on:
        flash_on = flash
        if flash:
            FLASHB.move_to(64, 2)
            FLASHB.show()
        else:
            FLASHB.hide()
    if flash:
        FLASHB.z_max()
    for h in (hud_s, hud_l, hud_c):
        h.z_max()


def now():
    try:
        return time.ticks_ms()
    except Exception:
        return int(time.time() * 1000)


def beep(n):
    if MUTED:
        return
    try:
        cyberpi.audio.play_music(n, 0.015)
    except Exception:
        pass


def drum():
    if MUTED:
        return
    try:
        cyberpi.audio.play_drum('snare', 0.05)
    except Exception:
        pass


def led(r, g, b):
    try:
        cyberpi.led.on(r, g, b, id='all')
    except Exception:
        pass


def bench(w):
    pix = [(i * 40503) & 0xFFFFFF for i in range(w * w)]
    sp = cyberpi.sprite()
    t0 = now()
    for _ in range(4):
        sp.draw_pixel(pix, w, w)
        sp.set_size(128 * 100 // w)
        cyberpi.screen.render()
    ms = (now() - t0) / 4.0
    sp.delete()
    return ms


cyberpi.screen.disable_autorender()
cyberpi.background.fill(20, 8, 4)
fr = cyberpi.sprite()
fr.z_min()
hud_s, hud_l, hud_c = cyberpi.sprite(), cyberpi.sprite(), cyberpi.sprite()
for sp_ in (hud_s, hud_l, hud_c):
    sp_.z_max()


def set_sound(on):
    global MUTED
    MUTED = not on
    try:
        cyberpi.audio.set_vol(VOL_ON if on else 0)
    except Exception:
        pass


def hide_game():
    fr.hide()
    if NATIVE:
        native_hide()
    for h in (hud_s, hud_l, hud_c):
        h.hide()


def text_sprites(lines):
    made = []
    for t, y, c in lines:
        s = cyberpi.sprite()
        s.draw_text(t)
        s.set_color(c[0], c[1], c[2])
        s.move_to(64, y)
        made.append(s)
        TMP.append(s)
    return made


def build_mode(w):
    for nl in (5, 3):          # fewer curve levels if memory is tight
        try:
            setup(w, nl)
            return True
        except MemoryError:
            gc.collect()
    return False


LADDER = ((96, 3, 4), (64, 5, 4), (64, 3, 4), (64, 3, 3), (48, 3, 3), (32, 3, 3))   # (size, curve levels, scroll phases) richest -> safest
START = 3                  # first run: 64x64, 3 curve levels, 3 phases (9 background sprites)
FLAG = '/cr_boot2.txt'      # remembers what worked / what crashed the board
BOOTI = START


def flag_get():
    try:
        f = open(FLAG)
        v = f.read().strip()
        f.close()
        if v:
            return v
    except Exception:
        pass
    try:
        import machine
        return bytes(machine.RTC().memory()).decode().strip()
    except Exception:
        return ''


def flag_set(v):
    try:
        f = open(FLAG, 'w')
        f.write(v)
        f.close()
    except Exception:
        pass
    try:
        import machine
        machine.RTC().memory(v.encode())
    except Exception:
        pass


def boot_start():
    try:
        if cyberpi.controller.is_press('b'):      # hold B while starting = safe mode
            flag_set('l')
            return len(LADDER)
    except Exception:
        pass
    v = flag_get()
    try:
        if v == 'l':
            return len(LADDER)                    # native mode failed before: stay in basic mode
        if v.startswith('b'):
            return int(v[1:]) + 1                 # the last build crashed the board: one step safer
        if v.startswith('ok'):
            return int(v[2:])                     # reuse what worked last time
    except Exception:
        pass
    return START


def apply_quality():
    global MODE_TXT, NATIVE, WHY, BOOTI
    hide_game()
    NATIVE = False
    msg = text_sprites((("Building...", 64, (255, 154, 60)),))
    cyberpi.screen.render()
    q = QUAL[QIDX]
    if q == 'AUTO':
        si = BOOTI
    else:
        si = len(LADDER)
        for i in range(len(LADDER)):
            if LADDER[i][0] == q:
                si = i
                break
    if TRANS[0]:
        for i in range(si, len(LADDER)):
            w_, nl, ph_ = LADDER[i]
            flag_set('b%d' % i)            # if the board reboots now, next boot skips this step
            try:
                setup(w_, nl, True, ph_)
                NATIVE = True
                BOOTI = i
                flag_set('ok%d' % i)
                MODE_TXT = 'Sprites %d%s' % (w_, TRANS[2])
                break
            except Exception as e:
                WHY = str(e)[:10]
                free_native()
                gc.collect()
    if not NATIVE:
        flag_set('l')
        cands = [64, 48, 32, 16] if q == 'AUTO' else [q if q != 16 else 16] + [x for x in (32, 16) if x < q]
        done = False
        for w_ in cands:
            ms = bench(w_)
            if q == 'AUTO' and ms > TARGET_MS and w_ != 16:
                continue
            if build_mode(w_):
                MODE_TXT = 'Basic %d %s' % (w_, WHY or TRANS[2])
                done = True
                break
        if not done:
            build_mode(16)
            MODE_TXT = 'Basic 16'
    for s_ in msg:
        s_.delete()


def settings():
    global QIDX, CUR_Q, SPD
    hide_game()
    made = text_sprites((("SETTINGS", 10, (255, 154, 60)), ("Up:snd L/R:qual", 100, (255, 255, 255)),
                         ("Dn:speed A:back", 118, (40, 220, 255))))
    snd, ql, sp_, md = cyberpi.sprite(), cyberpi.sprite(), cyberpi.sprite(), cyberpi.sprite()
    made += [snd, ql, sp_, md]
    last = None
    pa = pl_ = pr_ = pd = True
    while True:
        st = (MUTED, QIDX, MODE_TXT, SPD)
        if st != last:
            last = st
            snd.draw_text("Sound: OFF" if MUTED else "Sound: ON")
            if MUTED:
                snd.set_color(255, 90, 70)
            else:
                snd.set_color(90, 255, 120)
            snd.move_to(64, 28)
            ql.draw_text("Quality: %s" % QUAL[QIDX])
            ql.set_color(255, 200, 40)
            ql.move_to(64, 46)
            sp_.draw_text("Speed: %s" % SPEEDS[SPD][0])
            sp_.set_color(120, 200, 255)
            sp_.move_to(64, 64)
            md.draw_text(MODE_TXT)
            md.set_color(200, 200, 200)
            md.move_to(64, 82)
            cyberpi.screen.render()
        if cyberpi.controller.is_press('a'):
            break
        ps = cyberpi.controller.is_press('up') or cyberpi.controller.is_press('middle')
        l = cyberpi.controller.is_press('left')
        r = cyberpi.controller.is_press('right')
        d = cyberpi.controller.is_press('down')
        if ps and not pa:
            set_sound(MUTED)
            beep(72)
        if l and not pl_:
            QIDX = (QIDX - 1) % len(QUAL)
        if r and not pr_:
            QIDX = (QIDX + 1) % len(QUAL)
        if d and not pd:
            SPD = (SPD + 1) % len(SPEEDS)
        pa, pl_, pr_, pd = ps, l, r, d
        time.sleep(0.05)
    while cyberpi.controller.is_press('a'):
        time.sleep(0.05)
    for s in made:
        s.delete()
    if QIDX != CUR_Q:
        CUR_Q = QIDX
        apply_quality()


def say(lines):
    hide_game()
    made = text_sprites(lines)
    cyberpi.screen.render()
    time.sleep(0.4)
    while not cyberpi.controller.is_press('a'):
        if cyberpi.controller.is_press('b'):
            for s in made:
                s.hide()
            settings()
            for s in made:
                s.show()
            cyberpi.screen.render()
        time.sleep(0.05)
    for s in made:
        s.delete()
    if not NATIVE:
        fr.show()
    hud_s.show()
    hud_l.show()
    cyberpi.screen.render()


def play():
    dist = t = score = 0.0
    pl = vl = jy = vy = v = 0.0
    combo = ball_p = 0
    lives = 3
    inv = flash = 0.0
    objs = []
    far = 20.0
    last = now()
    shown = [None, None, None]
    frame = 0
    while lives > 0:
        n = now()
        dt = min(0.15, (n - last) / 1000.0)
        last = n
        t += dt
        curv = 1.5 * math.sin(dist * .011) + .6 * math.sin(dist * .027 + 1.3)
        ci = int(max(0.0, min(NL - .01, curv / SP + NL / 2.0)))
        boost = cyberpi.controller.is_press('b')
        target = SPEEDS[SPD][1] * min(55, 22 + t * .35) * (1.3 if boost else 1)
        v += (target - v) * min(1, dt * 2)
        dist += v * dt
        d = (1 if cyberpi.controller.is_press('right') else 0) - (1 if cyberpi.controller.is_press('left') else 0)
        vl += (d * 1.8 - vl) * min(1, dt * 6)
        pl += vl * dt - curv * (v / 40) * .5 * dt
        pl = max(-.95, min(.95, pl))
        if jy <= 0 and (cyberpi.controller.is_press('up') or cyberpi.controller.is_press('a')):
            vy = 6.2
            beep(76)
        if vy != 0 or jy > 0:
            vy -= 20 * dt
            jy += vy * dt
            if jy <= 0:
                jy = vy = 0.0
        while far < K + 8:
            far += random.randint(6, 9)
            lat = .6 * math.sin((dist + far) * .07)
            objs.append([far, lat, 1 if random.random() < .3 else 2 + random.randint(0, 2)])
            if random.random() < .5:
                q = random.uniform(-.9, .9)
                if abs(q - lat) > .35:
                    objs.append([far, q, 1])
        for o in objs:
            oz = o[0]
            o[0] = oz - v * dt
            if o[2] and oz >= ZP > o[0] and abs(o[1] - pl) < .3:
                if o[2] == 1:
                    if jy < .55 and inv <= 0:
                        lives -= 1
                        combo = 0
                        inv = 1.5
                        flash = .25
                        led(255, 40, 0)
                        drum()
                        o[2] = 0
                else:
                    combo += 1
                    score += 10 * (1 + min(4, combo // 5))
                    beep(72 + min(combo, 12))
                    o[2] = 0
        objs = [o for o in objs if o[0] > 1.0 and o[2]]
        far = objs[-1][0] if objs else far
        score += v * dt * .05
        inv = max(0.0, inv - dt)
        fl = flash > 0.12
        if flash > 0:
            flash -= dt
            if flash <= 0:
                led(0, 0, 0)
        ball_p += v * dt * .6
        ph = int((dist % 8.0) / (8.0 / PH)) % PH
        if NATIVE:
            frame_native(ci, ph, objs, pl, jy, int(ball_p) & 7, inv > 0 and int(inv * 10) & 1, fl)
        else:
            pix = render(ci, ph, objs, pl, jy, int(ball_p) & 7, inv > 0 and int(inv * 10) & 1, fl)
            fr.draw_pixel(pix, W, W)
            fr.set_size(SCALE)
        for i, (sp, txt, al, x, y, c) in enumerate((
                (hud_s, 'S%d' % int(score), 'top_left', 1, 0, (255, 255, 255)),
                (hud_l, 'L%d' % lives, 'top_right', 127, 0, (255, 100, 70)),
                (hud_c, 'x%d' % (1 + min(4, combo // 5)), 'top_mid', 64, 0, (255, 200, 40)))):
            if shown[i] != txt:
                shown[i] = txt
                sp.draw_text(txt)
                sp.set_color(c[0], c[1], c[2])
                sp.set_align(al)
                sp.move_to(x, y)
        if combo >= 5:
            hud_c.show()
        else:
            hud_c.hide()
        cyberpi.screen.render()
        frame += 1
        if frame % 40 == 0:
            gc.collect()
    led(0, 0, 0)
    return int(score)


# ---- startup: build the chosen (or auto-detected) resolution ----
TRANS = probe()
BOOTI = boot_start()
QIDX = QUAL.index(FORCE_W) if FORCE_W in QUAL else 0
CUR_Q = QIDX
apply_quality()

def clean_tmp():
    for sp in TMP:
        try:
            sp.delete()
        except Exception:
            pass
    del TMP[:]


def say_safe(lines):
    # never let a screen problem end the program (which makes the board restart)
    for _ in range(4):
        try:
            say(lines)
            del TMP[:]
            return
        except Exception:
            clean_tmp()
            gc.collect()
            time.sleep(0.3)
    time.sleep(1)


def flash(t1, t2=''):
    try:
        hide_game()
        sp = text_sprites(((t1, 50, (255, 90, 70)), (t2, 74, (255, 255, 255))))
        cyberpi.screen.render()
        time.sleep(2.5)
        for x in sp:
            x.delete()
        del TMP[:]
    except Exception:
        clean_tmp()


best = 0
set_sound(True)
say_safe([("CANYON ROLLER", 10, (255, 154, 60)), (MODE_TXT, 28, (255, 200, 40)),
          ("Stick: steer", 46, (255, 255, 255)), ("Up: jump", 64, (255, 255, 255)),
          ("Hold B: boost", 82, (255, 255, 255)), ("A: play", 100, (40, 220, 255)),
          ("B: settings", 118, (200, 200, 200))])
while True:
    try:
        s = play()
    except Exception as e:
        led(0, 0, 0)
        clean_tmp()
        gc.collect()
        flash('Error', str(e)[:14])
        s = 0
    best = max(best, s)
    gc.collect()
    say_safe([("WIPED OUT", 18, (255, 120, 60)), ("Score %d" % s, 42, (255, 255, 255)),
              ("Best %d" % best, 62, (255, 200, 40)), ("A: play again", 86, (40, 220, 255)),
              ("B: settings", 108, (200, 200, 200))])
