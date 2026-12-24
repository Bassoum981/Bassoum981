#!/usr/bin/env python3
"""
Génère les cartes SVG du README de profil (style pixel, base sombre + accent vert).

Usage :
    GITHUB_TOKEN=xxx python scripts/generate.py            # données réelles
    python scripts/generate.py --mock                       # aperçu hors ligne

Sorties : les cartes SVG de assets/ (liste dans main()).
Dépendances : Python 3.10+, Pillow.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import random
import re
import sys
import textwrap
import urllib.request
from dataclasses import dataclass, field
from datetime import date, timedelta
from html import unescape
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageEnhance, ImageOps

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
USERNAME = os.environ.get("PROFILE_USERNAME", "Bassoum981")
# Compte secondaire dont les stats sont fusionnées (sans mention sur les cartes).
# Chaîne vide = un seul compte.
SECONDARY_USERNAME = os.environ.get("SECONDARY_USERNAME", "Ibrahim-bassoum")
OUT_DIR = Path(__file__).resolve().parent.parent / "assets"

FIRST_NAME = "IBRAHIM"
LAST_NAME = "BASSOUM"
TAGLINE = "Développeur full-stack & mobile"
SUBLINE = "Laravel · Livewire · Flutter · Spring Boot"
LOCATION = "Bamako, Mali"
SITE = "ibassoum.dev"
PORTFOLIO_URL = "https://www.ibassoum.dev"
# L'adresse email n'est volontairement pas dans le script : elle ne figure que
# dans le lien mailto: du README.

ABOUT_LOG = [
    ("HEAD → main", "refonte de ibassoum.dev — portfolio Laravel + Livewire"),
    (None, "mémoire : billetterie numérique & gestion de flotte urbaine (Malitrans)"),
    (None, "ship: Cash-Flow — API Laravel 12 + app Flutter en Clean Architecture"),
    (None, "ship: Gestion_ferme — app web de gestion d'une ferme d'élevage"),
    (None, "feat: ouvert aux stages et aux missions freelance"),
    (None, "init: développeur full-stack, Génie Logiciel @ INTEC SUP, Bamako"),
]

# (nom affiché, fichier de scripts/icons/ sans .svg ou None, couleur de marque)
# Icônes : Simple Icons (CC0). Java et Riverpod n'y figurent pas : OpenJDK
# recoloré en orange Java, et pastille-monogramme pour Riverpod.
STACK = {
    "backend": [
        ("PHP", "php", "#777BB4"),
        ("Laravel", "laravel", "#FF2D20"),
        ("Livewire", "livewire", "#4E56A6"),
        ("Java", "openjdk", "#ED8B00"),
        ("Spring Boot", "springboot", "#6DB33F"),
    ],
    "mobile": [
        ("Dart", "dart", "#0175C2"),
        ("Flutter", "flutter", "#02569B"),
        ("Riverpod", None, "#2DB5F5"),
    ],
    "données": [
        ("MySQL", "mysql", "#4479A1"),
        ("PostgreSQL", "postgresql", "#4169E1"),
    ],
    "ops & outils": [
        ("Docker", "docker", "#2496ED"),
        ("Git", "git", "#F05032"),
        ("Linux", "linux", "#FCC624"),
        ("Coolify", "coolify", "#6B16ED"),
        ("Figma", "figma", "#F24E1E"),
    ],
}
ICON_DIR = Path(__file__).resolve().parent / "icons"

# Photo du header : prioritaire sur l'avatar GitHub si le fichier existe.
# AVATAR_CROP = (gauche, haut, droite, bas) en px dans la photo source, carré
# de préférence (ici tête + épaules du portrait 800x1200 détouré).
AVATAR_PATH = Path(__file__).resolve().parent / "avatar.png"
AVATAR_CROP: tuple[int, int, int, int] | None = (140, 225, 640, 725)
AVATAR_BRIGHTNESS = 1.12  # photo détourée rendue en couleur : éclaircissement
AVATAR_COLORS = 24        # taille de la palette du portrait pixel

# Palette : base sombre monochrome + accent vert GitHub
BG = "#0a0a0a"
BORDER = "#1f1f1f"
TXT = "#e5e5e5"
DIM = "#8a8a8a"
FAINT = "#4a4a4a"
ACCENT = "#39d353"
GRAYS = ["#161616", "#3a3a3a", "#5e5e5e", "#8a8a8a", "#b8b8b8", "#f0f0f0"]
HEAT = ["#161616", "#0e4429", "#006d32", "#26a641", "#39d353"]  # échelle GitHub (dark)

# Couleurs des langages (GitHub Linguist) ; inconnu → gris
LANG_COLORS = {
    "PHP": "#4F5D95", "Dart": "#00B4AB", "Java": "#b07219", "Blade": "#f7523f",
    "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "CSS": "#663399",
    "SCSS": "#c6538c", "HTML": "#e34c26", "Kotlin": "#A97BFF", "Swift": "#F05138",
    "Python": "#3572A5", "Shell": "#89e051", "Dockerfile": "#384d54",
    "Vue": "#41b883", "C++": "#f34b7d", "C": "#555555", "Hack": "#878787",
    "Objective-C": "#438eff", "CMake": "#DA3434", "Go": "#00ADD8",
}
OTHER_LANG = "#3a3a3a"

# Langages ignorés : code généré par les templates Flutter (runners desktop/iOS),
# pas du code écrit à la main.
EXCLUDED_LANGS = {"C++", "C", "CMake", "Swift", "Objective-C", "Kotlin", "Ruby"}

MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"
W = 1000  # largeur commune des cartes

# --------------------------------------------------------------------------- #
# Police bitmap 5x7
# --------------------------------------------------------------------------- #
FONT = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    " ": ["00000"] * 7,
}


# --------------------------------------------------------------------------- #
# Données
# --------------------------------------------------------------------------- #
@dataclass
class Stats:
    avatar: Image.Image
    commits: int = 0
    prs: int = 0
    issues: int = 0
    stars: int = 0
    repos: int = 0
    followers: int = 0
    total_contrib: int = 0
    lang_count: int = 0
    private_repos: int = 0  # > 0 : le token voit les repos privés
    languages: list[tuple[str, float]] = field(default_factory=list)
    days: list[tuple[date, int]] = field(default_factory=list)


QUERY = """
query($login: String!) {
  user(login: $login) {
    avatarUrl(size: 400)
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100) {
      totalCount
      nodes {
        isPrivate
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def _http(url: str, data: bytes | None = None, headers: dict | None = None) -> bytes:
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (URL fixe)
        return resp.read()


@dataclass
class Account:
    """Données brutes d'un compte, avant fusion."""
    login: str
    avatar_url: str
    commits: int
    prs: int
    issues: int
    stars: int
    repos: int
    private_repos: int
    followers: int
    total_contrib: int
    lang_sizes: dict[str, int]
    days: dict[date, int]


def fetch_account(login: str, token: str) -> Account:
    """Interroge l'API GraphQL pour un compte. Le privé n'est visible que si le
    token appartient à ce compte ; sinon seules les données publiques remontent."""
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    raw = _http(
        "https://api.github.com/graphql",
        data=body,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-profile-readme",
        },
    )
    payload = json.loads(raw)
    if "errors" in payload:
        raise RuntimeError(f"GraphQL ({login}) : {payload['errors']}")
    u = payload["data"]["user"]
    if u is None:
        raise RuntimeError(f"Compte GitHub introuvable : {login}")

    lang_sizes: dict[str, int] = {}
    stars = private_repos = 0
    for repo in u["repositories"]["nodes"]:
        stars += repo["stargazerCount"]
        private_repos += repo["isPrivate"]
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in EXCLUDED_LANGS:
                continue
            lang_sizes[name] = lang_sizes.get(name, 0) + edge["size"]

    cc = u["contributionsCollection"]
    days = {
        date.fromisoformat(d["date"]): d["contributionCount"]
        for w in cc["contributionCalendar"]["weeks"]
        for d in w["contributionDays"]
    }
    return Account(
        login=login,
        avatar_url=u["avatarUrl"],
        commits=cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        prs=u["pullRequests"]["totalCount"],
        issues=u["issues"]["totalCount"],
        stars=stars,
        repos=u["repositories"]["totalCount"],
        private_repos=private_repos,
        followers=u["followers"]["totalCount"],
        total_contrib=cc["contributionCalendar"]["totalContributions"],
        lang_sizes=lang_sizes,
        days=days,
    )


def merge_accounts(accounts: list[Account], avatar: Image.Image) -> Stats:
    """Additionne les comptes : compteurs, tailles de langages, calendriers jour par jour."""
    lang_sizes: dict[str, int] = {}
    days: dict[date, int] = {}
    for a in accounts:
        for name, size in a.lang_sizes.items():
            lang_sizes[name] = lang_sizes.get(name, 0) + size
        for d, c in a.days.items():
            days[d] = days.get(d, 0) + c
    total = sum(lang_sizes.values()) or 1
    languages = sorted(((n, s / total) for n, s in lang_sizes.items()), key=lambda x: -x[1])
    return Stats(
        avatar=avatar,
        commits=sum(a.commits for a in accounts),
        prs=sum(a.prs for a in accounts),
        issues=sum(a.issues for a in accounts),
        stars=sum(a.stars for a in accounts),
        repos=sum(a.repos for a in accounts),
        followers=sum(a.followers for a in accounts),
        total_contrib=sum(a.total_contrib for a in accounts),
        lang_count=len(languages),
        private_repos=sum(a.private_repos for a in accounts),
        languages=languages,
        days=sorted(days.items()),
    )


def fetch_stats(primary_token: str, secondary_token: str | None) -> Stats:
    accounts = [fetch_account(USERNAME, primary_token)]
    if SECONDARY_USERNAME:
        # sans token propre au 2e compte : données publiques via le token principal
        accounts.append(fetch_account(SECONDARY_USERNAME, secondary_token or primary_token))
    avatar = local_avatar() or Image.open(io.BytesIO(_http(accounts[0].avatar_url)))
    return merge_accounts(accounts, avatar)


@dataclass
class Achievement:
    """Badge GitHub (Pull Shark, YOLO…) et son illustration officielle."""
    slug: str
    name: str
    tier: int  # 1 = palier de base, 2+ = affiché « x2 », « x3 »…
    image: Image.Image


def parse_achievements(page: str) -> list[tuple[str, str, int, str]]:
    """Extrait (slug, nom, palier, URL de l'image) de la page ?tab=achievements."""
    found = []
    for block in page.split('data-achievement-slug="')[1:]:
        slug = block.split('"', 1)[0]
        img = re.search(
            r'<img src="(https://github\.githubassets\.com/assets/[^"]+\.png)"[^>]*alt="Achievement: ([^"]+)"', block)
        if not img:
            raise ValueError(f"badge illisible : {slug}")
        tier = re.search(r'achievement-tier-label[^>]*>\s*x(\d+)', block)
        found.append((slug, unescape(img.group(2)), int(tier.group(1)) if tier else 1, img.group(1)))
    return found


def fetch_achievements(logins: list[str]) -> list[Achievement]:
    """Badges fusionnés des comptes, lus sur leur page publique (absents de QUERY).
    Un badge présent sur plusieurs comptes n'est gardé qu'à son meilleur palier."""
    best: dict[str, tuple[str, str, int, str]] = {}
    for login in logins:
        page = _http(f"https://github.com/{login}?tab=achievements",
                     headers={"User-Agent": "profile-readme"}).decode("utf-8")
        for item in parse_achievements(page):
            if item[0] not in best or item[2] > best[item[0]][2]:
                best[item[0]] = item
    if not best:
        raise ValueError("aucun badge trouvé (page GitHub modifiée ?)")
    return [
        Achievement(slug, name, tier, Image.open(io.BytesIO(_http(url, headers={"User-Agent": "profile-readme"}))))
        for slug, name, tier, url in best.values()
    ]


def mock_achievements() -> list[Achievement]:
    """Badges factices (disques unis) pour l'aperçu hors ligne."""
    out = []
    for name, tier, color in (("Pull Shark", 2, "#58a6ff"), ("YOLO", 1, "#f778ba"),
                              ("Pair Extraordinaire", 1, "#d29922")):
        img = Image.new("RGBA", (296, 296), (0, 0, 0, 0))
        ImageDraw.Draw(img).ellipse((8, 8, 288, 288), fill=color)
        out.append(Achievement(name.lower().replace(" ", "-"), name, tier, img))
    return out


def local_avatar() -> Image.Image | None:
    """Photo locale (scripts/avatar.png) si présente, sinon None → avatar GitHub."""
    return Image.open(AVATAR_PATH) if AVATAR_PATH.exists() else None


def mock_stats() -> Stats:
    """Données factices pour prévisualiser sans réseau."""
    rnd = random.Random(42)
    img = Image.new("L", (200, 200), 20)
    px = img.load()
    for y in range(200):
        for x in range(200):
            dx, dy = x - 100, y - 85
            if dx * dx / 1.0 + dy * dy / 1.4 < 55 * 55:
                px[x, y] = 170 - abs(dx)
            if y > 150 and abs(dx) < 80 - (200 - y) // 3:
                px[x, y] = 90
    end = date.today()
    start = end - timedelta(days=end.weekday() + 1 + 52 * 7)
    days = []
    d = start
    while d <= end:
        days.append((d, rnd.choice([0, 0, 0, 1, 2, 3, 5, 8, 12])))
        d += timedelta(days=1)
    return Stats(
        avatar=local_avatar() or img, commits=642, prs=37, issues=12, stars=18, repos=29, followers=21,
        total_contrib=sum(c for _, c in days), lang_count=6,
        languages=[("PHP", 0.38), ("Dart", 0.24), ("Java", 0.16), ("Blade", 0.12),
                   ("JavaScript", 0.06), ("CSS", 0.04)],
        days=days,
    )


# --------------------------------------------------------------------------- #
# Primitives SVG
# --------------------------------------------------------------------------- #
def svg_doc(height: int, body: str, title: str, extra_css: str = "",
            width: int = W, radius: int = 14) -> str:
    css = f"""
    text {{ font-family: {MONO}; }}
    .fade {{ animation: fade .6s ease-out both; }}
    .rise {{ animation: rise .5s ease-out both; }}
    .blink {{ animation: blink 1.1s steps(1) infinite; }}
    @keyframes fade {{ from {{ opacity: 0; }} }}
    @keyframes rise {{ from {{ opacity: 0; transform: translateY(6px); }} }}
    @keyframes blink {{ 50% {{ opacity: 0; }} }}
    @media (prefers-reduced-motion: reduce) {{
      .fade, .rise {{ animation: none; }}
      .blink {{ animation: none; }}
    }}
    {extra_css}
    """
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">'
        f"<title>{escape(title)}</title><style>{css}</style>"
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="{radius}" '
        f'fill="{BG}" stroke="{BORDER}"/>'
        f"{body}</svg>"
    )


def _luminance(hex_color: str) -> float:
    def ch(v: int) -> float:
        s = v / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def readable(hex_color: str, min_ratio: float = 3.0) -> str:
    """Éclaircit une couleur de marque jusqu'à un contraste suffisant sur BG."""
    bg_l = _luminance(BG)
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    for _ in range(20):
        c = f"#{r:02x}{g:02x}{b:02x}"
        if (_luminance(c) + 0.05) / (bg_l + 0.05) >= min_ratio:
            return c
        r, g, b = (round(v + (255 - v) * 0.12) for v in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def load_icon(name: str) -> str:
    """Retourne le tracé (attribut d) d'une icône Simple Icons 24x24."""
    raw = (ICON_DIR / f"{name}.svg").read_text(encoding="utf-8")
    m = re.search(r'<path[^>]*\sd="([^"]+)"', raw)
    if not m:
        raise ValueError(f"Icône invalide : {name}.svg")
    return m.group(1)


def section_label(x: int, y: int, name: str, cmd: str = "") -> str:
    out = f'<rect x="{x}" y="{y - 9}" width="9" height="9" fill="{ACCENT}"/>'
    out += f'<text x="{x + 18}" y="{y}" font-size="14" font-weight="700" fill="{TXT}">{escape(name)}</text>'
    if cmd:
        out += f'<text x="{x + 30 + len(name) * 8.6}" y="{y}" font-size="13" fill="{DIM}">{escape(cmd)}</text>'
    return out


def pixel_text(text: str, x: float, y: float, cell: float, color: str, base_delay: float) -> str:
    out = []
    gap = cell * 0.14
    for i, ch in enumerate(text):
        glyph = FONT.get(ch, FONT[" "])
        ox = x + i * 6 * cell
        rects = []
        for r, row in enumerate(glyph):
            for c, bit in enumerate(row):
                if bit == "1":
                    rects.append(
                        f'<rect x="{ox + c * cell:.1f}" y="{y + r * cell:.1f}" '
                        f'width="{cell - gap:.1f}" height="{cell - gap:.1f}"/>'
                    )
        delay = base_delay + i * 0.08
        out.append(f'<g class="fade" fill="{color}" style="animation-delay:{delay:.2f}s">{"".join(rects)}</g>')
    return "".join(out)


# --------------------------------------------------------------------------- #
# Cartes
# --------------------------------------------------------------------------- #
def render_header(stats: Stats) -> str:
    H = 400
    grid, cell, ox, oy = 40, 8, 40, 40
    src = ImageOps.exif_transpose(stats.avatar)
    if AVATAR_PATH.exists() and AVATAR_CROP:
        src = src.crop(AVATAR_CROP)
    rgba = ImageOps.fit(src.convert("RGBA"), (grid, grid), Image.LANCZOS)
    alpha = rgba.getchannel("A")
    cutout = alpha.getextrema()[0] < 128  # photo détourée : on suit la silhouette
    mask = alpha.point(lambda a: 255 if a >= 128 else 0)
    pa = mask.load()
    if cutout:
        # photo détourée : vraies couleurs, éclaircies pour ressortir sur le fond
        # sombre, puis réduites à une petite palette pour l'effet pixel art
        rgb = ImageEnhance.Brightness(rgba.convert("RGB")).enhance(AVATAR_BRIGHTNESS)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.05)
        pc = rgb.quantize(colors=AVATAR_COLORS, method=Image.Quantize.MEDIANCUT).convert("RGB").load()
    else:
        # avatar GitHub carré : niveaux de gris + vignette circulaire
        px = ImageOps.autocontrast(rgba.convert("L"), cutoff=2).load()

    rows = []
    c = (grid - 1) / 2
    for y in range(grid):
        rects = []
        for x in range(grid):
            if cutout:
                if not pa[x, y]:
                    continue
                fill = "#%02x%02x%02x" % pc[x, y]
            else:
                # vignette circulaire douce
                dist = ((x - c) ** 2 + (y - c) ** 2) ** 0.5 / (grid / 2)
                v = px[x, y] / 255 * max(0.0, 1.15 - dist * 0.9)
                if dist > 1.02:
                    continue
                level = min(5, int(v * 6))
                if level == 0:
                    continue
                fill = GRAYS[level]
            rects.append(
                f'<rect x="{ox + x * cell}" y="{oy + y * cell}" width="{cell - 1}" '
                f'height="{cell - 1}" fill="{fill}"/>'
            )
        rows.append(f'<g class="fade" style="animation-delay:{y * 0.025:.3f}s">{"".join(rects)}</g>')

    body = "".join(rows)
    tx = 400
    body += f'<text x="{tx}" y="58" font-size="12" fill="{FAINT}">~/{USERNAME.lower()} / README.md</text>'
    body += pixel_text(FIRST_NAME, tx, 78, 13, TXT, 0.4)
    body += pixel_text(LAST_NAME, tx, 186, 13, DIM, 0.9)
    body += (
        f'<g class="rise" style="animation-delay:1.6s">'
        f'<text x="{tx}" y="318" font-size="17" font-weight="700" fill="{TXT}">{escape(TAGLINE)}</text>'
        f'<text x="{tx}" y="343" font-size="14" fill="{DIM}">{escape(SUBLINE)}</text>'
        f'<rect x="{tx}" y="358" width="8" height="8" fill="{ACCENT}"/>'
        f'<text x="{tx + 16}" y="366" font-size="13" fill="{DIM}">{escape(LOCATION)}  ·  {escape(SITE)}</text>'
        f'<rect class="blink" x="{tx + 16 + (len(LOCATION) + len(SITE) + 5) * 7.9:.0f}" y="354" width="8" height="15" fill="{ACCENT}"/>'
        f"</g>"
    )
    return svg_doc(H, body, f"{FIRST_NAME.title()} {LAST_NAME.title()} — {TAGLINE}")


def render_about() -> str:
    lh = 34
    H = 70 + len(ABOUT_LOG) * lh + 10
    body = section_label(40, 44, "about", "git log --graph")
    x_graph = 52
    y0 = 84
    body += f'<line x1="{x_graph + 4}" y1="{y0}" x2="{x_graph + 4}" y2="{y0 + (len(ABOUT_LOG) - 1) * lh}" stroke="{FAINT}" stroke-width="2"/>'
    for i, (ref, msg) in enumerate(ABOUT_LOG):
        y = y0 + i * lh
        sha = hashlib.sha1(msg.encode()).hexdigest()[:7]
        node_fill = ACCENT if i == 0 else BG
        line = (
            f'<rect x="{x_graph - 1}" y="{y - 5}" width="10" height="10" fill="{node_fill}" stroke="{ACCENT if i == 0 else TXT}" stroke-width="1.5"/>'
            f'<text x="{x_graph + 26}" y="{y + 5}" font-size="14" fill="{DIM}">{sha}</text>'
        )
        tx = x_graph + 26 + 7 * 8.6 + 12
        if ref:
            line += f'<text x="{tx}" y="{y + 5}" font-size="14" font-weight="700" fill="{TXT}">({escape(ref)})</text>'
            tx += (len(ref) + 2) * 8.6 + 12
        line += f'<text x="{tx:.0f}" y="{y + 5}" font-size="14" fill="{TXT if i == 0 else "#cfcfcf"}">{escape(msg)}</text>'
        body += f'<g class="rise" style="animation-delay:{0.2 + i * 0.18:.2f}s">{line}</g>'
    return svg_doc(H, body, "About — " + " / ".join(m for _, m in ABOUT_LOG))


def render_stack() -> str:
    total = sum(len(v) for v in STACK.values())
    col_w = (W - 80) / len(STACK)
    max_items = max(len(v) for v in STACK.values())
    row_h, pill_h, icon = 36, 28, 18
    H = 110 + max_items * row_h + 10
    body = section_label(40, 44, "stack", f"ls ~/stack | wc -l   {total}")
    for ci, (group, items) in enumerate(STACK.items()):
        x = 40 + ci * col_w
        body += f'<text x="{x:.0f}" y="90" font-size="11" letter-spacing="2" fill="{FAINT}">{escape(group.upper())}</text>'
        for ri, (name, icon_name, brand) in enumerate(items):
            color = readable(brand)
            top = 106 + ri * row_h
            mid = top + pill_h / 2
            ix, iy = x + 10, mid - icon / 2
            if icon_name:
                logo = (
                    f'<svg x="{ix:.0f}" y="{iy:.0f}" width="{icon}" height="{icon}" viewBox="0 0 24 24">'
                    f'<path fill="{color}" d="{load_icon(icon_name)}"/></svg>'
                )
            else:  # pas de logo disponible : monogramme
                logo = (
                    f'<rect x="{ix:.0f}" y="{iy:.0f}" width="{icon}" height="{icon}" rx="4" fill="{color}"/>'
                    f'<text x="{ix + icon / 2:.0f}" y="{iy + 13.5:.1f}" font-size="12" font-weight="700" '
                    f'fill="{BG}" text-anchor="middle">{escape(name[0])}</text>'
                )
            delay = 0.2 + ci * 0.12 + ri * 0.07
            body += (
                f'<g class="rise" style="animation-delay:{delay:.2f}s">'
                f'<rect x="{x:.0f}" y="{top}" width="{col_w - 24:.0f}" height="{pill_h}" rx="5" '
                f'fill="{color}" fill-opacity=".07" stroke="{color}" stroke-opacity=".35"/>'
                f'{logo}'
                f'<text x="{ix + icon + 10:.0f}" y="{mid + 4.5:.1f}" font-size="13" fill="{TXT}">{escape(name)}</text></g>'
            )
    return svg_doc(H, body, "Stack : " + ", ".join(n for v in STACK.values() for n, _, _ in v))


def render_stats(stats: Stats) -> str:
    H = 350
    body = section_label(40, 44, "stats", "gh api /users/" + USERNAME)
    scope = "repos publics + privés" if stats.private_repos else "repos publics"
    metrics = [("commits", stats.commits), ("contribs", stats.total_contrib),
               ("repos", stats.repos), ("langages", stats.lang_count),
               ("followers", stats.followers)]
    peak = max(v for _, v in metrics) or 1
    sq, gap, max_sq = 14, 3, 11
    base_y = 280
    for i, (label, val) in enumerate(metrics):
        x = 50 + i * 82
        n = max(1, round((val / peak) ** 0.5 * max_sq)) if val else 0  # échelle racine : lisible même si les commits écrasent le reste
        squares = "".join(
            f'<rect x="{x + c * (sq + gap)}" y="{base_y - (r + 1) * (sq + gap)}" width="{sq}" height="{sq}" '
            f'fill="{HEAT[4] if r >= n - 1 else HEAT[3 if r > n // 2 else 2]}"/>'
            for r in range(n) for c in range(3)
        )
        top = base_y - n * (sq + gap) - 10
        body += (
            f'<g class="rise" style="animation-delay:{0.2 + i * 0.12:.2f}s">{squares}'
            f'<text x="{x + 24}" y="{top}" font-size="15" font-weight="700" fill="{TXT}" text-anchor="middle">{fmt(val)}</text>'
            f'<text x="{x + 24}" y="{base_y + 22}" font-size="12" fill="{DIM}" text-anchor="middle">{label}</text></g>'
        )
    body += f'<text x="50" y="{H - 16}" font-size="11" fill="{FAINT}">12 derniers mois · échelle racine · {scope}</text>'

    # Langages : grille 10x10
    lx, ly = 500, 44
    body += section_label(lx, ly, "langages")
    langs = stats.languages[:5]
    other = 1 - sum(p for _, p in langs)
    if other > 0.005:
        langs = langs + [("Autres", other)]
    shades = [LANG_COLORS.get(name, OTHER_LANG) for name, _ in langs]
    cells: list[str] = []
    for idx, (_, p) in enumerate(langs):
        cells += [shades[idx]] * round(p * 100)
    cells = (cells + ["#1c1c1c"] * 100)[:100]  # arrondis : cases vides
    cs = 19
    gx, gy = lx, 74
    grid = []
    for k, color in enumerate(cells):
        r, c = divmod(k, 10)
        grid.append(f'<rect x="{gx + c * (cs + 2)}" y="{gy + r * (cs + 2)}" width="{cs}" height="{cs}" fill="{color}"/>')
    body += f'<g class="fade" style="animation-delay:.5s">{"".join(grid)}</g>'
    leg_x = gx + 10 * (cs + 2) + 30
    for i, (name, p) in enumerate(langs):
        y = gy + 14 + i * 32
        body += (
            f'<g class="rise" style="animation-delay:{0.7 + i * 0.1:.2f}s">'
            f'<rect x="{leg_x}" y="{y - 10}" width="12" height="12" rx="2" fill="{shades[i]}"/>'
            f'<text x="{leg_x + 22}" y="{y}" font-size="13" fill="{TXT}">{escape(name)}</text>'
            f'<text x="{W - 40}" y="{y}" font-size="13" fill="{DIM}" text-anchor="end">{p * 100:.1f}%</text></g>'
        )
    title = "Stats : " + ", ".join(f"{v} {k}" for k, v in metrics)
    return svg_doc(H, body, title)


def render_achievements(items: list[Achievement]) -> str:
    """Badges GitHub, illustrations d'origine intégrées en base64 (un SVG affiché
    via <img> ne peut pas charger d'image externe)."""
    cols = min(3, len(items))
    gap, tile_h, size = 20, 116, 88
    tile_w = (W - 80 - (cols - 1) * gap) / cols
    n_rows = (len(items) + cols - 1) // cols
    H = 70 + n_rows * (tile_h + gap) + 20
    body = section_label(40, 44, "achievements", f"ls ~/badges | wc -l   {len(items)}")
    for i, item in enumerate(items):
        row, col = divmod(i, cols)
        x, y = 40 + col * (tile_w + gap), 70 + row * (tile_h + gap)
        buf = io.BytesIO()
        # 2x la taille affichée : net sur écran Retina
        item.image.convert("RGBA").resize((size * 2, size * 2), Image.LANCZOS).save(buf, "PNG", optimize=True)
        data = base64.b64encode(buf.getvalue()).decode("ascii")
        lines = textwrap.wrap(item.name, 17)
        tx = x + 14 + size + 18
        ty = y + tile_h / 2 + 5 - (len(lines) - 1) * 10 - (11 if item.tier > 1 else 0)
        label = "".join(
            f'<text x="{tx:.0f}" y="{ty + k * 20:.0f}" font-size="15" font-weight="700" fill="{TXT}">{escape(line)}</text>'
            for k, line in enumerate(lines)
        )
        if item.tier > 1:
            label += f'<text x="{tx:.0f}" y="{ty + len(lines) * 20 + 2:.0f}" font-size="13" fill="{ACCENT}">x{item.tier}</text>'
        body += (
            f'<g class="rise" style="animation-delay:{0.2 + i * 0.12:.2f}s">'
            f'<rect x="{x:.0f}" y="{y}" width="{tile_w:.0f}" height="{tile_h}" rx="10" fill="{TXT}" '
            f'fill-opacity=".03" stroke="{BORDER}"/>'
            f'<image x="{x + 14:.0f}" y="{y + (tile_h - size) / 2:.0f}" width="{size}" height="{size}" '
            f'href="data:image/png;base64,{data}"/>{label}</g>'
        )
    names = ", ".join(a.name + (f" x{a.tier}" if a.tier > 1 else "") for a in items)
    return svg_doc(H, body, f"Badges GitHub : {names}")


def fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def streaks(days: list[tuple[date, int]]) -> tuple[int, int]:
    longest = run = 0
    for _, c in days:
        run = run + 1 if c > 0 else 0
        longest = max(longest, run)
    current = 0
    seq = list(days)
    if seq and seq[-1][1] == 0:  # aujourd'hui pas encore contribué : on ne casse pas la série
        seq = seq[:-1]
    for _, c in reversed(seq):
        if c == 0:
            break
        current += 1
    return current, longest


MONTHS_FR = ["janv", "févr", "mars", "avr", "mai", "juin", "juil", "août", "sept", "oct", "nov", "déc"]


def render_streak(stats: Stats) -> str:
    H = 250
    body = section_label(40, 44, "streak", f"{fmt(stats.total_contrib)} contributions sur 12 mois")
    days = stats.days
    if not days:
        return svg_doc(H, body, "Streak")
    counts = sorted(c for _, c in days if c > 0)

    def level(c: int) -> int:
        if c == 0 or not counts:
            return 0
        q = [counts[int(len(counts) * f)] for f in (0.25, 0.5, 0.75)]
        return 1 + sum(c > t for t in q)

    cs, gap = 11, 2
    gx, gy = 80, 90
    first = days[0][0]
    offset = (first.weekday() + 1) % 7  # dimanche = 0, comme GitHub
    cols: dict[int, list[str]] = {}
    last_month = None
    labels = []
    for i, (d, c) in enumerate(days):
        idx = i + offset
        col, row = divmod(idx, 7)
        cols.setdefault(col, []).append(
            f'<rect x="{gx + col * (cs + gap)}" y="{gy + row * (cs + gap)}" width="{cs}" height="{cs}" rx="1.5" fill="{HEAT[level(c)]}"/>'
        )
        if d.day <= 7 and d.month != last_month and row == 0:
            last_month = d.month
            labels.append(f'<text x="{gx + col * (cs + gap)}" y="{gy - 10}" font-size="10" fill="{DIM}">{MONTHS_FR[d.month - 1]}</text>')
    body += "".join(labels)
    for i, name in ((1, "lun"), (3, "mer"), (5, "ven")):
        body += f'<text x="{gx - 34}" y="{gy + i * (cs + gap) + 9}" font-size="10" fill="{DIM}">{name}</text>'
    for col, rects in sorted(cols.items()):
        body += f'<g class="fade" style="animation-delay:{0.15 + col * 0.022:.3f}s">{"".join(rects)}</g>'
    # légende
    ly = gy + 7 * (cs + gap) + 22
    body += f'<text x="{gx}" y="{ly + 9}" font-size="10" fill="{DIM}">moins</text>'
    for i, color in enumerate(HEAT):
        body += f'<rect x="{gx + 40 + i * (cs + gap)}" y="{ly}" width="{cs}" height="{cs}" rx="1.5" fill="{color}"/>'
    body += f'<text x="{gx + 40 + 5 * (cs + gap) + 6}" y="{ly + 9}" font-size="10" fill="{DIM}">plus</text>'

    current, longest = streaks(days)
    rx = 820
    for i, (val, label) in enumerate([(current, "série actuelle"), (longest, "plus longue série")]):
        y = 112 + i * 70
        body += (
            f'<g class="rise" style="animation-delay:{1.2 + i * 0.2:.1f}s">'
            f'<text x="{rx}" y="{y}" font-size="30" font-weight="700" fill="{ACCENT if i == 0 else TXT}">{val}'
            f'<tspan dx="8" font-size="14" font-weight="400" fill="{DIM}">jours</tspan></text>'
            f'<text x="{rx}" y="{y + 22}" font-size="12" fill="{FAINT}">{label}</text></g>'
        )
    return svg_doc(H, body, f"{stats.total_contrib} contributions, série actuelle {current} jours, record {longest} jours")


def render_contact() -> str:
    """Carte d'appel vers le portfolio : toute l'image est cliquable dans le README."""
    H = 220
    host = PORTFOLIO_URL.split("://", 1)[-1]
    body = section_label(40, 44, "contact", f"open {PORTFOLIO_URL}")
    body += (
        f'<g class="rise" style="animation-delay:.2s">'
        f'<text x="40" y="108" font-size="24" font-weight="700" fill="{TXT}">Envie de voir ce que je construis ?</text>'
        f'<text x="40" y="140" font-size="14" fill="{DIM}">Projets, études de cas et CV sur mon portfolio.</text>'
        f'<text x="40" y="182" font-size="14" fill="{ACCENT}">→ {escape(host)}</text>'
        f'<rect class="blink" x="{40 + (len(host) + 3) * 8.4:.0f}" y="170" width="8" height="15" fill="{ACCENT}"/>'
        f"</g>"
    )
    bx, by, bw, bh = 630, 86, 330, 66
    body += (
        f'<g class="rise" style="animation-delay:.5s">'
        f'<rect class="pulse" x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="12" fill="none" stroke="{ACCENT}" stroke-width="2"/>'
        f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="12" fill="{ACCENT}"/>'
        f'<text x="{bx + bw / 2:.0f}" y="{by + 41}" font-size="19" font-weight="700" fill="{BG}" '
        f'text-anchor="middle">Voir mon portfolio  →</text>'
        f'<text x="{bx + bw / 2:.0f}" y="{by + bh + 28}" font-size="12" fill="{FAINT}" '
        f'text-anchor="middle">cliquez n’importe où sur la carte</text>'
        f"</g>"
    )
    pulse_css = (
        ".pulse { transform-box: fill-box; transform-origin: center;"
        " animation: pulse 2.4s ease-out 1.2s infinite; opacity: 0; }"
        " @keyframes pulse { 0% { opacity: .7; transform: scale(1); }"
        " 100% { opacity: 0; transform: scale(1.12, 1.35); } }"
        " @media (prefers-reduced-motion: reduce) { .pulse { animation: none; } }"
    )
    return svg_doc(H, body, f"Voir mon portfolio : {host}", extra_css=pulse_css)


def render_button(label: str, icon_name: str, icon_color: str) -> str:
    """Petit bouton (icône + libellé), à placer dans un lien du README."""
    h, icon = 44, 18
    width = int(48 + len(label) * 8.4 + 20)
    body = (
        f'<svg x="16" y="{(h - icon) / 2:.0f}" width="{icon}" height="{icon}" viewBox="0 0 24 24">'
        f'<path fill="{readable(icon_color)}" d="{load_icon(icon_name)}"/></svg>'
        f'<text x="46" y="{h / 2 + 5:.0f}" font-size="14" fill="{TXT}">{escape(label)}</text>'
    )
    return svg_doc(h, body, label, width=width, radius=10)


# --------------------------------------------------------------------------- #
def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock", action="store_true", help="données factices, sans réseau")
    args = parser.parse_args()

    if args.mock:
        stats = mock_stats()
    else:
        token = os.environ.get("GH_STATS_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not token:
            print("GITHUB_TOKEN manquant (ou utilisez --mock).", file=sys.stderr)
            return 1
        stats = fetch_stats(token, os.environ.get("GH_STATS_TOKEN_2"))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    files = {
        "header.svg": render_header(stats),
        "about.svg": render_about(),
        "stack.svg": render_stack(),
        "stats.svg": render_stats(stats),
        "streak.svg": render_streak(stats),
        "contact.svg": render_contact(),
        "btn-email.svg": render_button("Me contacter par email", "gmail", "#EA4335"),
    }
    if SECONDARY_USERNAME:
        files["btn-github.svg"] = render_button(f"GitHub @{SECONDARY_USERNAME}", "github", TXT)
    # Source fragile (HTML public) : en cas d'échec, la carte existante est conservée.
    try:
        achievements = mock_achievements() if args.mock else fetch_achievements(
            [login for login in (USERNAME, SECONDARY_USERNAME) if login])
        files["achievements.svg"] = render_achievements(achievements)
    except (OSError, ValueError) as exc:
        print(f"⚠ achievements.svg conservé tel quel : {exc}", file=sys.stderr)
    for name, content in files.items():
        (OUT_DIR / name).write_text(content, encoding="utf-8")
        print(f"✓ assets/{name} ({len(content) // 1024} Ko)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
