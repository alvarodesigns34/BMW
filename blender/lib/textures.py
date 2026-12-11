"""Procedural, tileable PBR texture generator (numpy + Pillow).

Every texture used by the Blender scenes and by the web simulator is generated
here, so the project ships no third-party image assets. Noise is produced in
the frequency domain, which makes every map seamlessly tileable by
construction.

Run:  python blender/lib/textures.py  [output_dir]
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "assets", "textures")
FONT_BOLD = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"
FONT_XB = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
FONT_REG = "/usr/share/fonts/opentype/inter/Inter-Regular.otf"
FONT_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

RNG = np.random.default_rng(1000)


# --------------------------------------------------------------------------- noise
def spectral_noise(n, beta=2.0, fmin=1.0, fmax=None, seed=None, aniso=(1.0, 1.0)):
    """Tileable 1/f^beta noise, normalised to [0,1]."""
    rng = np.random.default_rng(seed) if seed is not None else RNG
    fx = np.fft.fftfreq(n) * n
    fy = np.fft.fftfreq(n) * n
    FX, FY = np.meshgrid(fx * aniso[0], fy * aniso[1])
    f = np.sqrt(FX ** 2 + FY ** 2)
    f[0, 0] = 1.0
    amp = 1.0 / f ** (beta / 2.0)
    amp[f < fmin] = 0
    if fmax is not None:
        amp[f > fmax] = 0
    phase = rng.uniform(0, 2 * np.pi, (n, n))
    spec = amp * np.exp(1j * phase)
    img = np.real(np.fft.ifft2(spec))
    img -= img.min()
    img /= max(img.max(), 1e-9)
    return img


def blur_wrap(a, sigma):
    """Gaussian blur with wrap-around (keeps tiling) via FFT."""
    n0, n1 = a.shape
    fy = np.fft.fftfreq(n0)[:, None]
    fx = np.fft.fftfreq(n1)[None, :]
    g = np.exp(-2 * (np.pi * sigma) ** 2 * (fx ** 2 + fy ** 2))
    return np.real(np.fft.ifft2(np.fft.fft2(a) * g))


def normal_from_height(h, strength=2.0):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5
    nx = -dx * strength
    ny = dy * strength  # OpenGL convention (+Y up), as used by glTF and Blender
    nz = np.ones_like(h)
    l = np.sqrt(nx ** 2 + ny ** 2 + nz ** 2)
    n = np.stack([nx / l, ny / l, nz / l], -1)
    return ((n * 0.5 + 0.5) * 255).clip(0, 255).astype(np.uint8)


def save(arr, name, out, mode=None):
    if arr.dtype != np.uint8:
        arr = (np.clip(arr, 0, 1) * 255).astype(np.uint8)
    im = Image.fromarray(arr, mode) if mode else Image.fromarray(arr)
    path = os.path.join(out, name)
    if name.endswith(".jpg"):
        im.convert("RGB").save(path, quality=88, optimize=True)
    else:
        im.save(path, optimize=True)
    return path


def rgb(h, c0, c1):
    c0 = np.array(c0, float) / 255
    c1 = np.array(c1, float) / 255
    return h[..., None] * (c1 - c0) + c0


# --------------------------------------------------------------------------- materials
def carbon(out, n=1024, tows=16):
    """2x2 twill carbon weave: albedo, normal, roughness."""
    y, x = np.mgrid[0:n, 0:n] / n * tows
    cx = np.floor(x).astype(int)
    cy = np.floor(y).astype(int)
    fx = x - cx
    fy = y - cy
    warp = ((cx + cy) // 2) % 2 == 0  # 2x2 twill pattern
    # each tow is a lens shaped bundle; brightness depends on fibre direction
    along = np.where(warp, fy, fx)
    across = np.where(warp, fx, fy)
    bulge = np.sqrt(np.clip(1 - (2 * across - 1) ** 2, 0, 1))
    fibre = spectral_noise(n, 1.0, fmin=40, seed=3, aniso=(1, 0.08))
    fibre2 = spectral_noise(n, 1.0, fmin=40, seed=4, aniso=(0.08, 1))
    fib = np.where(warp, fibre, fibre2)
    height = bulge * 0.85 + fib * 0.15
    # anisotropic sheen differs between warp and weft tows
    sheen = np.where(warp, 0.55 + 0.45 * bulge, 0.25 + 0.3 * bulge)
    base = 0.035 + 0.06 * sheen * (0.7 + 0.3 * fib)
    alb = np.stack([base * 0.95, base * 0.98, base * 1.05], -1)
    save(alb, "carbon_albedo.png", out)
    save(normal_from_height(height, 5.0), "carbon_normal.png", out)
    rough = 0.28 + 0.12 * (1 - bulge) + 0.05 * fib
    save(np.stack([rough] * 3, -1), "carbon_rough.png", out)


def asphalt(out, n=1024):
    big = spectral_noise(n, 2.2, fmin=2, seed=10)
    mid = spectral_noise(n, 1.4, fmin=16, seed=11)
    grain = RNG.random((n, n))
    grain = blur_wrap(grain, 0.7)
    grain = (grain - grain.min()) / (grain.max() - grain.min())
    stones = (grain > 0.72).astype(float) * (0.5 + 0.5 * mid)
    tone = 0.20 + 0.10 * big + 0.06 * mid + 0.22 * stones
    tone -= 0.05 * (grain < 0.25)
    alb = rgb(np.clip(tone, 0, 1), (18, 18, 20), (150, 148, 145))
    save(alb, "asphalt_albedo.jpg", out)
    h = grain * 0.7 + mid * 0.3
    save(normal_from_height(h, 7.0), "asphalt_normal.jpg", out)
    rough = 0.72 + 0.18 * (1 - stones) - 0.12 * big
    save(np.stack([np.clip(rough, 0, 1)] * 3, -1), "asphalt_rough.jpg", out)


def grass(out, n=1024):
    a = spectral_noise(n, 2.0, fmin=2, seed=20)
    b = spectral_noise(n, 0.8, fmin=60, seed=21)
    blades = spectral_noise(n, 0.6, fmin=120, seed=22, aniso=(0.25, 1))
    t = 0.45 * a + 0.25 * b + 0.3 * blades
    c_dark = np.array([34, 58, 22]) / 255
    c_lite = np.array([104, 134, 52]) / 255
    c_dry = np.array([128, 120, 70]) / 255
    alb = t[..., None] * (c_lite - c_dark) + c_dark
    dry = np.clip((a - 0.62) * 4, 0, 1)[..., None] * 0.5
    alb = alb * (1 - dry) + c_dry * dry
    save(alb, "grass_albedo.jpg", out)
    save(normal_from_height(blades * 0.6 + b * 0.4, 4.0), "grass_normal.jpg", out)


def gravel(out, n=1024):
    pts = RNG.random((2600, 2)) * n
    rad = RNG.uniform(5, 13, 2600)
    tone = RNG.uniform(0.45, 1.0, 2600)
    h = np.zeros((n, n))
    col = np.zeros((n, n))
    yy, xx = np.mgrid[0:n, 0:n]
    for (px, py), r, t in zip(pts, rad, tone):
        x0, x1 = int(px - r) - 1, int(px + r) + 2
        y0, y1 = int(py - r) - 1, int(py + r) + 2
        xs = np.arange(x0, x1) % n
        ys = np.arange(y0, y1) % n
        gx, gy = np.meshgrid(np.arange(x0, x1) - px, np.arange(y0, y1) - py)
        d = 1 - (gx ** 2 + gy ** 2) / r ** 2
        m = d > 0
        hv = np.sqrt(np.clip(d, 0, 1)) * r / 13
        sub = h[np.ix_(ys, xs)]
        upd = m & (hv > sub)
        sub[upd] = hv[upd]
        h[np.ix_(ys, xs)] = sub
        csub = col[np.ix_(ys, xs)]
        csub[upd] = t
        col[np.ix_(ys, xs)] = csub
    base = np.array([176, 160, 130]) / 255
    alb = (0.35 + 0.65 * col)[..., None] * base * (0.55 + 0.45 * h[..., None])
    save(alb, "gravel_albedo.jpg", out)
    save(normal_from_height(h * 6, 3.0), "gravel_normal.jpg", out)


def concrete(out, n=512):
    a = spectral_noise(n, 2.0, fmin=2, seed=30)
    b = spectral_noise(n, 1.0, fmin=30, seed=31)
    t = 0.55 + 0.25 * a + 0.12 * b
    alb = rgb(t, (95, 95, 92), (205, 203, 198))
    save(alb, "concrete_albedo.jpg", out)
    save(normal_from_height(b, 2.0), "concrete_normal.jpg", out)


def brushed(out, n=512):
    lines = spectral_noise(n, 1.0, fmin=8, seed=40, aniso=(0.02, 1))
    save(normal_from_height(lines, 1.5), "brushed_normal.png", out)
    r = 0.25 + 0.15 * lines
    save(np.stack([r] * 3, -1), "brushed_rough.png", out)


def grime(out, n=512):
    """Low frequency mask used for subtle dirt / wear variation."""
    g = spectral_noise(n, 2.4, fmin=1, seed=50)
    s = spectral_noise(n, 1.2, fmin=40, seed=51)
    m = np.clip(0.6 * g + 0.4 * s, 0, 1)
    save(np.stack([m] * 3, -1), "grime.png", out)


def tire(out, w=2048, h=256):
    """Tread pattern height/normal for a sport tyre (u = around, v = across).

    Pattern: sparse swept grooves typical of track-focused road tyres; the
    centre band is slick, grooves start off-centre and sweep outwards.
    """
    hm = np.ones((h, w))
    v = np.linspace(-1, 1, h)[:, None]
    u = np.linspace(0, 1, w, endpoint=False)[None, :]
    reps = 18
    for side in (-1, 1):
        for k in range(reps):
            u0 = (k + 0.5 * (side > 0)) / reps
            # groove centre line: u = u0 + 0.06*(|v|-0.2)^1.4, |v| in [0.18,0.85]
            vv = np.abs(v)
            path = u0 + 0.075 * np.clip(vv - 0.18, 0, None) ** 1.2
            du = (u - path + 0.5) % 1.0 - 0.5
            inside = (vv > 0.18) & (vv < 0.86) & (np.sign(v) == side)
            g = np.exp(-(du / 0.0035) ** 2) * inside
            hm -= g
    hm = np.clip(hm, 0, 1)
    rub = spectral_noise(256, 1.0, fmin=20, seed=60)
    rub = np.tile(rub, (1, w // 256))[:h]
    n = normal_from_height(hm * 1.0 + rub * 0.04, 6.0)
    save(n, "tire_normal.png", out)
    rough = 0.82 + 0.1 * rub - 0.08 * (1 - np.abs(v))
    save(np.stack([np.clip(rough, 0, 1)] * 3, -1), "tire_rough.png", out)


def tire_sidewall(out, n=2048):
    """Sidewall lettering (raised rubber, shown via normal + slight albedo)."""
    im = Image.new("L", (n, 160), 0)
    d = ImageDraw.Draw(im)
    f_big = ImageFont.truetype(FONT_XB, 92)
    f_small = ImageFont.truetype(FONT_BOLD, 40)
    d.text((80, 30), "RACE COMPOUND", font=f_big, fill=255)
    d.text((900, 55), "200/55 ZR17 (78W) TL", font=f_small, fill=255)
    d.text((1450, 30), "SUPERSPORT", font=f_big, fill=255)
    a = np.asarray(im).astype(float) / 255
    a = blur_wrap(a, 1.0)
    save(normal_from_height(a, 3.0), "tire_sidewall_normal.png", out)
    alb = 0.05 + 0.04 * a
    save(np.stack([alb] * 3, -1), "tire_sidewall_albedo.png", out)


# --------------------------------------------------------------------------- graphics
M_LIGHT_BLUE = (0, 135, 205)
M_DARK_BLUE = (32, 44, 120)
M_RED = (220, 30, 40)


def roundel(out, n=1024):
    """BMW-style roundel decal (RGBA)."""
    ss = 2
    N = n * ss
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = N / 2
    d.ellipse([0, 0, N - 1, N - 1], fill=(15, 15, 15, 255))
    d.ellipse([N * 0.025, N * 0.025, N * 0.975, N * 0.975], fill=(200, 200, 205, 255))
    d.ellipse([N * 0.035, N * 0.035, N * 0.965, N * 0.965], fill=(10, 10, 12, 255))
    r_in = N * 0.31
    box = [c - r_in, c - r_in, c + r_in, c + r_in]
    d.ellipse([c - r_in - N * 0.012] * 2 + [c + r_in + N * 0.012] * 2, fill=(200, 200, 205, 255))
    blue = (0, 114, 188, 255)
    white = (248, 248, 248, 255)
    d.pieslice(box, 180, 270, fill=blue)
    d.pieslice(box, 270, 360, fill=white)
    d.pieslice(box, 0, 90, fill=blue)
    d.pieslice(box, 90, 180, fill=white)
    font = ImageFont.truetype(FONT_BOLD, int(N * 0.15))
    r_txt = N * 0.405
    for ch, ang in zip("BMW", (-38, 0, 38)):
        a = math.radians(ang)
        x = c + r_txt * math.sin(a)
        y = c - r_txt * math.cos(a)
        tile = Image.new("RGBA", (int(N * 0.2), int(N * 0.2)), (0, 0, 0, 0))
        td = ImageDraw.Draw(tile)
        td.text((N * 0.1, N * 0.1), ch, font=font, fill=(248, 248, 248, 255), anchor="mm")
        tile = tile.rotate(-ang, resample=Image.BICUBIC)
        im.alpha_composite(tile, (int(x - N * 0.1), int(y - N * 0.1)))
    im = im.resize((n, n), Image.LANCZOS)
    im.save(os.path.join(out, "decal_roundel.png"))


def m_stripes(out, w=2048, h=512):
    """Tri-colour M Motorsport stripe decal, slanted (RGBA)."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    sw = h * 0.22
    gap = h * 0.04
    slant = h * 0.55
    for i, col in enumerate((M_LIGHT_BLUE, M_DARK_BLUE, M_RED)):
        y0 = h * 0.1 + i * (sw + gap)
        y1 = y0 + sw
        d.polygon([(slant * (1 - y0 / h), y0), (w, y0), (w, y1), (slant * (1 - y1 / h), y1)],
                  fill=col + (255,))
    im = im.filter(ImageFilter.SMOOTH)
    im.save(os.path.join(out, "decal_mstripes.png"))


def m_logo(out, w=1024, h=512):
    """'M 1000 RR' type with tri-colour bars (RGBA, for fairings / tail)."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    bar_w, bar_h = 70, 300
    for i, col in enumerate((M_LIGHT_BLUE, M_DARK_BLUE, M_RED)):
        x0 = 40 + i * (bar_w + 12)
        d.polygon([(x0 + 60, 90), (x0 + 60 + bar_w, 90), (x0 + bar_w, 90 + bar_h), (x0, 90 + bar_h)],
                  fill=col + (255,))
    f = ImageFont.truetype(FONT_XB, 280)
    d.text((290, 240), "M", font=f, fill=(25, 25, 28, 255), anchor="lm")
    x_end = d.textbbox((290, 240), "M", font=f, anchor="lm")[2]
    f2 = ImageFont.truetype(FONT_BOLD, 105)
    d.text((x_end + 30, 290), "1000 RR", font=f2, fill=(25, 25, 28, 255), anchor="lm")
    im.save(os.path.join(out, "decal_mlogo.png"))


def dash(out, w=1024, h=640):
    """TFT instrument screen (emissive) in the M race layout."""
    im = Image.new("RGB", (w, h), (6, 8, 12))
    d = ImageDraw.Draw(im)
    # rpm bar
    for i in range(60):
        x = 40 + i * 15.5
        hh = 30 + i * 1.6
        col = (235, 235, 240) if i < 44 else ((255, 180, 0) if i < 52 else (230, 30, 40))
        if i > 38:
            col = tuple(int(c * 0.35) for c in col)
        d.rectangle([x, 140 - hh, x + 10, 140], fill=col)
    f = ImageFont.truetype(FONT_XB, 230)
    d.text((520, 360), "186", font=f, fill=(245, 245, 250), anchor="mm")
    d.text((520, 500), "km/h", font=ImageFont.truetype(FONT_BOLD, 50), fill=(150, 160, 175), anchor="mm")
    d.rectangle([820, 220, 990, 470], outline=(0, 135, 205), width=6)
    d.text((905, 345), "4", font=ImageFont.truetype(FONT_XB, 200), fill=(0, 160, 230), anchor="mm")
    fm = ImageFont.truetype(FONT_MONO, 40)
    d.text((40, 560), "LAP 1:42.318", font=fm, fill=(200, 205, 215))
    d.text((560, 560), "RACE PRO 1", font=fm, fill=(220, 30, 40))
    d.text((40, 200), "DTC 3  ABS PRO  WHEELIE 2", font=ImageFont.truetype(FONT_MONO, 28), fill=(120, 130, 145))
    im.save(os.path.join(out, "dash_screen.png"))


def billboards(out):
    """Fictional trackside sponsors (no real brands)."""
    ads = [
        ("APEX LUBRICANTS", (12, 16, 24), (240, 190, 20)),
        ("VELOCE TYRES", (180, 20, 30), (255, 255, 255)),
        ("NORDKAP ENERGY", (8, 40, 90), (255, 255, 255)),
        ("KESTREL TIMING", (240, 240, 240), (20, 20, 20)),
        ("FERRO BRAKES", (25, 25, 25), (230, 60, 40)),
        ("ALTAMIRA BANK", (0, 95, 70), (255, 255, 255)),
        ("SIERRA AZUL CIRCUIT", (0, 110, 190), (255, 255, 255)),
        ("TORQUE HELMETS", (250, 200, 0), (15, 15, 15)),
    ]
    w, h = 2048, 256
    im = Image.new("RGB", (w, h * len(ads)))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT_XB, 150)
    for i, (txt, bg, fg) in enumerate(ads):
        d.rectangle([0, i * h, w, (i + 1) * h], fill=bg)
        d.text((w / 2, i * h + h / 2), txt, font=f, fill=fg, anchor="mm")
        d.rectangle([0, i * h, w, i * h + 10], fill=fg)
        d.rectangle([0, (i + 1) * h - 10, w, (i + 1) * h], fill=fg)
    im = im.resize((1024, 128 * len(ads)), Image.LANCZOS)
    im.save(os.path.join(out, "billboards.jpg"), quality=90)


def kerb(out, w=512, h=64):
    """Red/white kerb with painted wear (u along track, two blocks per tile)."""
    a = np.zeros((h, w, 3))
    u = np.arange(w)[None, :] / w
    red = ((u * 2) % 1.0) < 0.5
    a[:] = np.where(red[..., None], np.array([200, 28, 30]) / 255, np.array([238, 238, 232]) / 255)
    wear = spectral_noise(w, 1.5, fmin=4, seed=70)[:h]
    a *= (0.82 + 0.18 * wear)[..., None]
    save(a, "kerb_albedo.jpg", out)


def track_lines(out, w=64, h=1024):
    a = np.ones((h, w, 3)) * 0.92
    n = spectral_noise(1024, 1.2, fmin=8, seed=80)[:h, :w]
    a *= (0.8 + 0.2 * n)[..., None]
    save(a, "paint_albedo.jpg", out)


def tree_card(out, n=512):
    """Alpha-tested conifer / broadleaf canopy texture for billboard trees."""
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rng = np.random.default_rng(90)
    for _ in range(2200):
        y = rng.uniform(0.04, 0.95) * n
        spread = (y / n) * 0.42 * n
        x = n / 2 + rng.normal(0, 0.45) * spread
        r = rng.uniform(4, 11)
        g = rng.uniform(0.6, 1.0)
        d.ellipse([x - r, y - r, x + r, y + r],
                  fill=(int(28 * g), int(62 * g), int(30 * g), 255))
    d.rectangle([n / 2 - 6, n * 0.9, n / 2 + 6, n], fill=(60, 42, 30, 255))
    im.save(os.path.join(out, "tree_conifer.png"))
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for _ in range(2600):
        a = rng.uniform(0, 2 * np.pi)
        rr = np.sqrt(rng.uniform(0, 1)) * n * 0.40
        x = n / 2 + np.cos(a) * rr
        y = n * 0.42 + np.sin(a) * rr * 0.85
        r = rng.uniform(5, 13)
        g = rng.uniform(0.55, 1.0)
        d.ellipse([x - r, y - r, x + r, y + r],
                  fill=(int(52 * g), int(84 * g), int(34 * g), 255))
    d.rectangle([n / 2 - 9, n * 0.7, n / 2 + 9, n], fill=(70, 52, 38, 255))
    im.save(os.path.join(out, "tree_broadleaf.png"))


def crowd(out, w=1024, h=256):
    rng = np.random.default_rng(95)
    im = Image.new("RGB", (w, h), (40, 40, 45))
    d = ImageDraw.Draw(im)
    rows = 8
    for r in range(rows):
        y = r * h / rows
        for i in range(70):
            x = i * w / 70 + rng.uniform(-3, 3)
            col = tuple(int(c) for c in rng.integers(30, 240, 3))
            if rng.random() < 0.25:
                col = (0, 110, 200) if rng.random() < 0.5 else (220, 220, 220)
            d.rectangle([x + 2, y + 12, x + 12, y + h / rows - 2], fill=col)
            d.ellipse([x + 3, y + 3, x + 11, y + 12], fill=(int(rng.uniform(150, 230)), int(rng.uniform(110, 180)), 120))
    im.save(os.path.join(out, "crowd.jpg"), quality=88)


def fence(out, n=256):
    """Chain-link catch fence (RGBA, alpha-tested)."""
    a = np.zeros((n, n, 4), np.uint8)
    yy, xx = np.mgrid[0:n, 0:n]
    cell = 32
    d1 = np.abs(((xx + yy) % cell) - cell / 2)
    d2 = np.abs(((xx - yy) % cell) - cell / 2)
    wire = (np.minimum(d1, d2) > cell / 2 - 1.6)
    a[..., 0:3] = 150
    a[..., 3] = (wire * 255).astype(np.uint8)
    Image.fromarray(a, "RGBA").save(os.path.join(out, "fence.png"))


def pit_facade(out, w=2048, h=512):
    """Pit building facade: garage doors, glass hospitality floor, team boards."""
    im = Image.new("RGB", (w, h), (205, 208, 212))
    d = ImageDraw.Draw(im)
    rng = np.random.default_rng(7)
    # upper glazing band
    d.rectangle([0, 0, w, h * 0.42], fill=(38, 52, 66))
    for x in range(0, w, 64):
        d.line([(x, 0), (x, h * 0.42)], fill=(150, 155, 160), width=4)
    d.rectangle([0, h * 0.42, w, h * 0.47], fill=(235, 236, 238))
    garages = 8
    gw = w / garages
    teams = [(0, 100, 190), (200, 30, 40), (20, 20, 20), (240, 180, 0), (0, 130, 90), (90, 40, 140),
             (230, 230, 230), (255, 110, 0)]
    f = ImageFont.truetype(FONT_BOLD, 36)
    for g in range(garages):
        x0 = g * gw + 14
        x1 = (g + 1) * gw - 14
        col = teams[g % len(teams)]
        d.rectangle([x0, h * 0.50, x1, h * 0.60], fill=col)
        d.text(((x0 + x1) / 2, h * 0.55), "TEAM %02d" % (g + 1), font=f, fill=(255, 255, 255), anchor="mm")
        # open garage: dark interior with lit back wall
        d.rectangle([x0, h * 0.62, x1, h], fill=(30, 32, 36))
        d.rectangle([x0 + 10, h * 0.66, x1 - 10, h * 0.80], fill=(int(col[0] * 0.5 + 60), int(col[1] * 0.5 + 60),
                                                                   int(col[2] * 0.5 + 60)))
        for k in range(3):
            xx = x0 + 30 + k * (x1 - x0 - 60) / 2
            d.rectangle([xx - 18, h * 0.86, xx + 18, h * 0.99], fill=(60, 62, 70))
    im.save(os.path.join(out, "pit_facade.jpg"), quality=88)


def mountains(out, w=2048, h=256):
    """Distant mountain ridge texture (sky-blended, RGBA)."""
    a = np.zeros((h, w, 4))
    ridge = spectral_noise(w, 2.0, fmin=2, seed=99)[0]
    ridge2 = spectral_noise(w, 1.6, fmin=8, seed=98)[0]
    top = (0.25 + 0.55 * ridge + 0.15 * ridge2) * h
    yy = np.arange(h)[:, None]
    mask = yy > (h - top[None, :])
    haze = np.clip((yy - (h - top[None, :])) / (h * 0.8), 0, 1)
    col_far = np.array([0.48, 0.56, 0.66])
    col_near = np.array([0.30, 0.38, 0.36])
    rgb = col_far + (col_near - col_far) * haze[..., None]
    a[..., :3] = rgb
    a[..., 3] = mask
    save((a * 255).astype(np.uint8), "mountains.png", out)


def main(out=OUT):
    os.makedirs(out, exist_ok=True)
    for fn in (carbon, asphalt, grass, gravel, concrete, brushed, grime, tire, tire_sidewall,
               roundel, m_stripes, m_logo, dash, billboards, kerb, track_lines, tree_card, crowd,
               fence, pit_facade, mountains):
        fn(out)
        print("texture:", fn.__name__)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else OUT)
