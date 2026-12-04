#!/usr/bin/env python3
"""Ville Git : un fichier = un bâtiment, une ligne = un étage, un dossier = un quartier.

À poser à la racine du dossier qui contient tes projets git :

  python3 git_city.py                      liste les dépôts trouvés ici
  python3 git_city.py clear-soken          ville du dernier pull (HEAD@{1} → HEAD)
  python3 git_city.py clear-soken/ring     seulement le quartier ring/
  python3 git_city.py clear-soken 2207303 c7a8a45
  python3 git_city.py --tous               une ville par dépôt
  --sans-histoire                          sans l'animation depuis le 1er commit
  options : -o fichier.html

Variables d'environnement (facultatives) :
  GIT_CITY_DIR    dossier des pages générées (défaut : villes/ à côté du script),
                  ex. /home/nico/villes servi sur cities.touplitoui.me (make cities-proxy)
  GIT_CITY_REPOS  dossier qui contient les dépôts (défaut : celui du script)
Chaque génération met à jour <GIT_CITY_DIR>/index.html, la liste des villes.
"""
import argparse, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPOS = os.path.abspath(os.path.expanduser(os.environ.get("GIT_CITY_REPOS") or HERE))
OUT_DIR = os.path.abspath(os.path.expanduser(os.environ.get("GIT_CITY_DIR") or os.path.join(HERE, "villes")))

def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, check=True).stdout

def try_git(repo, *args):
    try:
        return git(repo, *args).decode().strip()
    except subprocess.CalledProcessError:
        return None

def find_repos(base):
    return sorted(d for d in os.listdir(base)
                  if os.path.isdir(os.path.join(base, d, ".git")))

def resolve(target):
    """dossier cible → (racine du dépôt, préfixe relatif ou '')."""
    path = os.path.abspath(target if os.path.isabs(target) else os.path.join(REPOS, target))
    if not os.path.isdir(path):
        path = os.path.abspath(target)
    if not os.path.isdir(path):
        sys.exit(f"Dossier introuvable : {target}")
    top = try_git(path, "rev-parse", "--show-toplevel")
    if not top:
        sys.exit(f"{target} n'est pas dans un dépôt git")
    prefix = os.path.relpath(path, top).replace(os.sep, "/")
    return top, "" if prefix == "." else prefix + "/"

def default_range(repo):
    """Avant/après du dernier pull : HEAD@{1} si le reflog l'a, sinon HEAD~1."""
    for before in ("HEAD@{1}", "HEAD~1"):
        if try_git(repo, "rev-parse", "--verify", "-q", before):
            return before, "HEAD"
    sys.exit("Pas d'historique : précise <avant> <après>")

def line_counts(repo, rev, prefix):
    out = {}
    args = ["ls-tree", "-r", "-z", rev] + (["--", prefix] if prefix else [])
    for entry in git(repo, *args).split(b"\0"):
        if not entry:
            continue
        meta, path = entry.split(b"\t", 1)
        _, kind, sha = meta.split()
        if kind != b"blob":
            continue
        data = git(repo, "cat-file", "blob", sha.decode())
        if b"\0" in data[:8000]:              # binaire : pas d'étages
            continue
        n = data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)
        out[path.decode("utf-8", "replace")[len(prefix):]] = n
    return out

def history(repo, prefix, upto):
    """Tous les commits (1er parent) jusqu'à upto : [(hash, sujet, {chemin: (ajouts, retraits)})]."""
    args = ["log", "--reverse", "--first-parent", "-m", "--numstat", "--no-renames",
            "--format=%x00%h %s", upto] + (["--", prefix] if prefix else [])
    out = []
    for rec in git(repo, *args).decode("utf-8", "replace").split("\0")[1:]:
        lines = rec.strip("\n").split("\n")
        h, _, subj = lines[0].partition(" ")
        ch = {}
        for row in lines[1:]:
            parts = row.split("\t", 2)
            if len(parts) == 3 and parts[0] != "-":
                ch[parts[2][len(prefix):]] = (int(parts[0]), int(parts[1]))
        out.append((h, subj, ch))
    return out

def build(repo, prefix, a, b, with_history=True):
    before, after = line_counts(repo, a, prefix), line_counts(repo, b, prefix)
    hist = history(repo, prefix, b) if with_history else []
    stat = {}
    args = ["diff", "--numstat", "--no-renames", a, b] + (["--", prefix] if prefix else [])
    for row in git(repo, *args).decode().splitlines():
        add, rem, path = row.split("\t", 2)
        if add != "-":
            stat[path[len(prefix):]] = (int(add), int(rem))
    files = [{"p": p, "b": before.get(p, 0), "a": after.get(p, 0),
              "add": stat.get(p, (0, 0))[0], "rem": stat.get(p, (0, 0))[1]}
             for p in sorted(set(before) | set(after) | {p for c in hist for p in c[2]})]
    index = {f["p"]: i for i, f in enumerate(files)}
    timeline = [[h, subj, [[index[p], ad, rm] for p, (ad, rm) in ch.items()]] for h, subj, ch in hist]
    log_args = ["log", "--format=%h %s", f"{a}..{b}"] + (["--", prefix] if prefix else [])
    name = os.path.basename(repo) + ("/" + prefix.rstrip("/") if prefix else "")
    return {"repo": name,
            "from": git(repo, "rev-parse", "--short", a).decode().strip(),
            "to": git(repo, "rev-parse", "--short", b).decode().strip(),
            "commits": git(repo, *log_args).decode().strip().splitlines(),
            "files": files, "timeline": timeline}

def render(data, out):
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(TEMPLATE.replace("/*__DATA__*/null", payload))
    chg = sum(1 for f in data["files"] if f["add"] or f["rem"])
    write_index(os.path.dirname(os.path.abspath(out)))
    print(f"🏙️  {data['repo']}  {data['from']} → {data['to']}  "
          f"{sum(1 for f in data['files'] if f['a'])} bâtiments, {chg} chantiers  →  {os.path.relpath(out)}")

def write_index(folder):
    """index.html : la liste des villes du dossier, la plus récente en haut."""
    import html, re, time
    rows = []
    for name in os.listdir(folder):
        if not name.endswith(".html") or name == "index.html":
            continue
        path = os.path.join(folder, name)
        with open(path, encoding="utf-8", errors="replace") as fh:
            head = fh.read()
        m = re.search(r'const DATA = (\{.*?\});\n', head, re.S)
        info = ""
        if m:
            try:
                d = json.loads(m.group(1).replace("<\\/", "</"))
                chg = [f for f in d["files"] if f["add"] or f["rem"]]
                add, rem = sum(f["add"] for f in chg), sum(f["rem"] for f in chg)
                info = (f'{d["from"]} → {d["to"]} · {sum(1 for f in d["files"] if f["a"])} bâtiments · {len(chg)} chantiers · '
                        f'<span class="g">+{add}</span> <span class="r">−{rem}</span>')
            except (ValueError, KeyError):
                pass
        rows.append((os.path.getmtime(path), name, info))
    rows.sort(reverse=True)
    items = "".join(
        f'<a href="{html.escape(n, quote=True)}"><b>{html.escape(n[:-5])}</b>'
        f'<small>{time.strftime("%d/%m/%Y %H:%M", time.localtime(t))}</small><span>{i}</span></a>'
        for t, n, i in rows) or "<p>Aucune ville pour l'instant : lance git_city.py.</p>"
    page = INDEX.replace("<!--ITEMS-->", items)
    with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(page)

INDEX = """<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Villes Git</title>
<style>body{margin:0;background:#0f1218;color:#e6e9ef;font:15px/1.4 system-ui,sans-serif;padding:16px}
h1{font-size:20px;margin:4px 0 14px}a{display:block;background:#181c25;border:1px solid #2a3040;border-radius:10px;
padding:11px 12px;margin-bottom:8px;color:inherit;text-decoration:none}a:active{border-color:#7aa2ff}
b{font-size:15px}small{float:right;color:#8a93a6;font-size:12px}span{display:block;color:#8a93a6;font-size:12px;margin-top:3px}
.g{display:inline;color:#3ecf6e}.r{display:inline;color:#ff5d5d}</style></head>
<body><h1>🏙️ Villes Git</h1><!--ITEMS--></body></html>"""

def city(target, a=None, b=None, out=None, with_history=True):
    repo, prefix = resolve(target)
    if not (a and b):
        a, b = default_range(repo)
    data = build(repo, prefix, a, b, with_history)
    slug = data["repo"].replace("/", "-")
    render(data, out or os.path.join(OUT_DIR, f"{slug}.html"))

def main():
    ap = argparse.ArgumentParser(description="Ville Git", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("dossier", nargs="?", help="dépôt ou sous-dossier d'un dépôt")
    ap.add_argument("avant", nargs="?", help="commit de départ (défaut HEAD@{1})")
    ap.add_argument("apres", nargs="?", help="commit d'arrivée (défaut HEAD)")
    ap.add_argument("-o", "--out", help="fichier HTML de sortie")
    ap.add_argument("--sans-histoire", action="store_true", help="pas d'animation depuis le 1er commit (pages plus légères)")
    ap.add_argument("--tous", action="store_true", help="une ville par dépôt du dossier")
    args = ap.parse_args()
    if args.tous:
        for r in find_repos(REPOS):
            try:
                city(r, with_history=not args.sans_histoire)
            except SystemExit as e:
                print(f"⚠️  {r} : {e}")
        return
    if not args.dossier:
        repos = find_repos(REPOS)
        print("Dépôts trouvés :" if repos else "Aucun dépôt git ici.")
        for r in repos:
            print("  -", r)
        print("\nUsage : python3 git_city.py <dossier> [avant] [après]")
        return
    if bool(args.avant) != bool(args.apres):
        sys.exit("Donne les deux commits <avant> <après>, ou aucun")
    city(args.dossier, args.avant, args.apres, args.out, not args.sans_histoire)

TEMPLATE = r'''
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>Ville Git</title>
<style>
:root{--bg:#0f1218;--panel:#181c25;--line:#2a3040;--txt:#e6e9ef;--mut:#8a93a6;--add:#3ecf6e;--rem:#ff5d5d;--acc:#7aa2ff}
*{box-sizing:border-box}html,body{margin:0;background:var(--bg);color:var(--txt);font:14px/1.4 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{padding:10px 12px 6px}
h1{font-size:17px;margin:0}
.sub{color:var(--mut);font-size:12px;margin-top:2px}
.sub b{color:var(--txt);font-weight:600}
.stats{display:flex;gap:6px;margin-top:8px;flex-wrap:wrap}
.chip{background:var(--panel);border:1px solid var(--line);border-radius:999px;padding:3px 9px;font-size:12px}
.chip .g{color:var(--add)}.chip .r{color:var(--rem)}
.bar{display:flex;gap:6px;padding:6px 12px;flex-wrap:wrap}
.seg{display:flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}
.seg button{background:var(--panel);color:var(--mut);border:0;padding:6px 10px;font:inherit;font-size:12px}
.seg button.on{background:var(--acc);color:#0b0e14;font-weight:600}
#wrap{position:relative;height:min(62vh,105vw);min-height:300px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);touch-action:none;overflow:hidden}
canvas{display:block;width:100%;height:100%}
#info{position:absolute;left:8px;right:8px;bottom:8px;background:rgba(24,28,37,.95);border:1px solid var(--line);border-radius:10px;padding:8px 10px;font-size:12px;display:none}
#info .p{font-weight:600;word-break:break-all;font-size:13px}
#hint{position:absolute;top:6px;right:8px;color:var(--mut);font-size:11px;pointer-events:none}
.play{display:none;align-items:center;gap:8px;padding:2px 12px 8px}
.play.on{display:flex}
.play button{background:var(--add);color:#0b0e14;border:0;border-radius:8px;padding:8px 12px;font:inherit;font-weight:700;font-size:13px;white-space:nowrap}
.play button.sec{background:var(--panel);color:var(--txt);border:1px solid var(--line);font-weight:500}
.play select{background:var(--panel);color:var(--txt);border:1px solid var(--line);border-radius:8px;padding:7px 4px;font:inherit;font-size:12px}
.play input{flex:1;accent-color:var(--add)}
#tl{position:absolute;top:34px;left:8px;right:8px;font-size:12px;color:var(--txt);pointer-events:none;display:none;text-shadow:0 1px 3px #000}
#tl b{color:var(--add)}#tl .m{color:var(--mut);display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#reset{position:absolute;top:6px;left:8px;background:var(--panel);color:var(--txt);border:1px solid var(--line);border-radius:6px;font-size:11px;padding:3px 7px}
.legend{display:flex;gap:12px;padding:8px 12px;color:var(--mut);font-size:12px;flex-wrap:wrap}
.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;vertical-align:-1px}
section{padding:4px 12px 20px}
h2{font-size:14px;margin:8px 0 6px}
.row{display:flex;align-items:center;gap:8px;padding:7px 0;border-bottom:1px solid var(--line);font-size:12px}
.row .n{flex:1;word-break:break-all}
.row .d{white-space:nowrap;font-variant-numeric:tabular-nums}
.tag{font-size:10px;padding:1px 5px;border-radius:4px;background:#23402e;color:var(--add)}
.tag.del{background:#46252a;color:var(--rem)}
.commits{color:var(--mut);font-size:12px;margin:0;padding-left:16px}
</style>
</head>
<body>
<header>
  <h1 id="title">Ville Git</h1>
  <div class="sub" id="range"></div>
  <div class="stats" id="stats"></div>
</header>
<div class="bar">
  <div class="seg" id="state"><button data-v="b">Avant</button><button data-v="a" class="on">Après</button></div>
  <div class="seg" id="scale"><button data-v="sqrt" class="on">Hauteur √</button><button data-v="lin">Linéaire</button></div>
  <div class="seg" id="focus"><button data-v="all" class="on">Tout</button><button data-v="chg">Modifiés</button></div>
</div>
<div class="play" id="play">
  <button id="pbtn">▶ Construire</button>
  <select id="speed" aria-label="Vitesse"><option value="1000">1 s</option><option value="500" selected>0,5 s</option><option value="200">0,2 s</option><option value="60">turbo</option></select>
  <input type="range" id="scrub" min="0" value="0" aria-label="Commit">
  <button class="sec" id="pexit" style="display:none">↺</button>
</div>
<div id="wrap"><canvas id="cv"></canvas><button id="reset">Recentrer</button><div id="hint">glisser · pincer · toucher</div><div id="tl"></div><div id="info"></div></div>
<div class="legend">
  <span><i class="sw" style="background:#9aa3b5"></i>étages conservés</span>
  <span><i class="sw" style="background:var(--add)"></i>étages ajoutés</span>
  <span><i class="sw" style="background:var(--rem);opacity:.6"></i>étages démolis</span>
</div>
<section>
  <h2>Chantiers de l'itération</h2>
  <div id="list"></div>
  <h2>Commits</h2>
  <ul class="commits" id="commits"></ul>
</section>
<script>
const DATA = /*__DATA__*/null;
const $ = s => document.querySelector(s);
const esc = t => String(t).replace(/&/g,'&amp;').replace(/</g,'&lt;');
const opt = { state: 'a', scale: 'sqrt', focus: 'all' };

/* ---------- arbre des dossiers = quartiers ---------- */
function tree(files) {
  const root = { name: DATA.repo, path: '', dirs: {}, files: [] };
  for (const f of files) {
    const parts = f.p.split('/'); let n = root;
    for (let i = 0; i < parts.length - 1; i++) {
      n = n.dirs[parts[i]] ||= { name: parts[i], path: parts.slice(0, i + 1).join('/'), dirs: {}, files: [] };
    }
    n.files.push(f);
  }
  return root;
}
const LOT = 1, PAD = 0.55;          // un lot par bâtiment, une rue autour de chaque quartier
function pack(n, depth) {           // calcule w,h et positions relatives (shelf packing)
  n.depth = depth;
  const items = Object.values(n.dirs).map(d => (pack(d, depth + 1), { k: 'd', o: d, w: d.w, h: d.h }));
  n.files.sort((x, y) => x.p.localeCompare(y.p));
  for (const f of n.files) items.push({ k: 'f', o: f, w: LOT, h: LOT });
  const area = items.reduce((s, i) => s + i.w * i.h, 0);
  const maxW = Math.max(...items.map(i => i.w), Math.sqrt(area) * 1.15);
  items.sort((x, y) => (y.h - x.h) || (y.w - x.w));
  let x = 0, y = 0, rowH = 0, W = 0;
  for (const it of items) {
    if (x > 0 && x + it.w > maxW + 1e-6) { y += rowH; x = 0; rowH = 0; }
    it.x = x; it.y = y; x += it.w; rowH = Math.max(rowH, it.h); W = Math.max(W, x);
  }
  n.items = items; n.w = W + PAD * 2; n.h = y + rowH + PAD * 2;
}
const districts = [], buildings = [];
function place(n, ox, oy) {
  n.x = ox; n.y = oy; districts.push(n);
  for (const it of n.items) {
    const x = ox + PAD + it.x, y = oy + PAD + it.y;
    if (it.k === 'd') place(it.o, x, y);
    else buildings.push({ f: it.o, i: DATA.files.indexOf(it.o), x: x + 0.15, y: y + 0.15, w: 0.7, d: 0.7, n });
  }
}
const root = tree(DATA.files); pack(root, 0); place(root, 0, 0);
/* ---------- chronologie : construction commit par commit ---------- */
const TLD = DATA.timeline || [];
const TL = { on: false, k: -1, counts: new Int32Array(DATA.files.length), last: new Map(), timer: null };
let peak = 0;
{ const c = new Int32Array(DATA.files.length);
  for (const [, , ch] of TLD) for (const [i, ad, rm] of ch) { c[i] += ad - rm; if (c[i] > peak) peak = c[i]; } }
function tlGoto(k) {                     // état de la ville juste après le commit k
  TL.counts.fill(0);
  for (let j = 0; j <= k; j++) for (const [i, ad, rm] of TLD[j][2]) TL.counts[i] = Math.max(0, TL.counts[i] + ad - rm);
  TL.k = k; TL.last = new Map((TLD[k] ? TLD[k][2] : []).map(([i, ad, rm]) => [i, [ad, rm]]));
}
function tlStep() {
  const k = TL.k + 1; if (k >= TLD.length) return false;
  for (const [i, ad, rm] of TLD[k][2]) TL.counts[i] = Math.max(0, TL.counts[i] + ad - rm);
  TL.k = k; TL.last = new Map(TLD[k][2].map(([i, ad, rm]) => [i, [ad, rm]])); return true;
}
function cur(b) {
  if (!TL.on) return b.f;
  const n = TL.counts[b.i], [ad, rm] = TL.last.get(b.i) || [0, 0];
  return { p: b.f.p, a: n, b: Math.max(0, n - ad + rm), add: ad, rem: rm };
}
const maxLines = Math.max(1, peak, ...DATA.files.map(f => Math.max(f.a, f.b)));
const hue = p => { let h = 0; for (const c of p) h = (h * 31 + c.charCodeAt(0)) % 360; return h; };

/* ---------- rendu isométrique ---------- */
const cv = $('#cv'), ctx = cv.getContext('2d'), wrap = $('#wrap');
let view = { s: 20, tx: 0, ty: 0 }, sel = null, DPR = 1;
const C30 = Math.cos(Math.PI / 6);
const iso = (x, y, z = 0) => [(x - y) * C30 * view.s + view.tx, (x + y) * 0.5 * view.s - z * view.s + view.ty];
const H = lines => lines <= 0 ? 0 : opt.scale === 'sqrt' ? Math.sqrt(lines / maxLines) * 9 : (lines / maxLines) * 12;

function fit() {
  const r = wrap.getBoundingClientRect(); DPR = devicePixelRatio || 1;
  cv.width = r.width * DPR; cv.height = r.height * DPR;
  const W = root.w, Hh = root.h, sw = (W + Hh) * C30, sh = (W + Hh) * 0.5 + 10;
  view.s = Math.min(r.width / sw, r.height / sh) * 0.95;
  view.tx = r.width / 2 - (W - Hh) * C30 * view.s / 2;
  view.ty = (r.height - (W + Hh) * 0.5 * view.s) / 2 + 9 * view.s * 0.5;
  draw();
}
function poly(pts, fill, stroke) {
  ctx.beginPath(); pts.forEach((p, i) => i ? ctx.lineTo(...p) : ctx.moveTo(...p)); ctx.closePath();
  if (fill) { ctx.fillStyle = fill; ctx.fill(); }
  if (stroke) { ctx.strokeStyle = stroke; ctx.stroke(); }
}
function shade(rgb, k) { return `rgb(${rgb.map(v => Math.round(v * k)).join(',')})`; }
function box(b, z0, z1, rgb, alpha = 1, outline) {
  if (z1 <= z0) return;
  const { x, y, w, d } = b; ctx.globalAlpha = alpha;
  const A = iso(x + w, y, z0), B = iso(x + w, y + d, z0), Cc = iso(x, y + d, z0);
  const A1 = iso(x + w, y, z1), B1 = iso(x + w, y + d, z1), C1 = iso(x, y + d, z1), D1 = iso(x, y, z1);
  const st = outline || null;
  poly([Cc, B, B1, C1], shade(rgb, .72), st);      // façade gauche
  poly([B, A, A1, B1], shade(rgb, .9), st);        // façade droite
  poly([D1, A1, B1, C1], shade(rgb, 1.08), st);    // toit
  ctx.globalAlpha = 1;
}
function floorsLines(b, z0, z1) {                   // traits d'étages quand on zoome
  const px = (z1 - z0) * view.s; const n = cur(b)[st()];
  if (n < 2 || px / n < 3.5) return;
  ctx.strokeStyle = 'rgba(0,0,0,.18)'; ctx.lineWidth = 1;
  for (let i = 1; i < n; i++) {
    const z = z0 + (z1 - z0) * i / n;
    const p = [iso(b.x, b.y + b.d, z), iso(b.x + b.w, b.y + b.d, z), iso(b.x + b.w, b.y, z)];
    ctx.beginPath(); ctx.moveTo(...p[0]); ctx.lineTo(...p[1]); ctx.lineTo(...p[2]); ctx.stroke();
  }
}
const changed = f => f.add || f.rem || f.a !== f.b;
const st = () => TL.on ? 'a' : opt.state;
function draw() {
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0); ctx.clearRect(0, 0, cv.width, cv.height); ctx.lineWidth = 1;
  // sols des quartiers (les plus profonds par-dessus)
  for (const n of districts) {
    const h = hue(n.path || '/'), l = 14 + n.depth * 5;
    poly([iso(n.x, n.y), iso(n.x + n.w, n.y), iso(n.x + n.w, n.y + n.h), iso(n.x, n.y + n.h)],
      n.depth ? `hsl(${h} 30% ${l}%)` : '#151922', n.depth ? `hsl(${h} 45% ${l + 14}%)` : '#2a3040');
  }
  // bâtiments du fond vers l'avant
  const order = buildings.slice().sort((p, q) => (p.x + p.y) - (q.x + q.y));
  for (const b of order) {
    const f = cur(b), dim = opt.focus === 'chg' && !changed(f);
    const base = [154, 163, 181], green = [62, 207, 110], red = [255, 93, 93];
    const a = dim ? .18 : 1, out = sel === b ? '#fff' : null;
    if (st() === 'b') {
      const kept = f.b - f.rem;
      box(b, 0, H(kept), base, a, out);
      box(b, H(kept), H(f.b), red, a * (f.a === 0 ? .55 : .85), out);
      floorsLines(b, 0, H(f.b));
    } else {
      const kept = f.a - f.add;
      box(b, 0, H(kept), base, a, out);
      box(b, H(kept), H(f.a), green, a, out);
      if (f.rem && !dim) box(b, H(f.a), H(f.a + f.rem), red, .28, 'rgba(255,93,93,.7)');
      if (f.a === 0 && f.b > 0) box(b, 0, H(f.b), red, dim ? .08 : .22, 'rgba(255,93,93,.8)');
      floorsLines(b, 0, H(f.a));
    }
    if (f.b === 0 && f.a > 0 && st() === 'a' && !dim) {   // permis de construire : nouveau fichier
      const [px, py] = iso(b.x + b.w / 2, b.y + b.d / 2, H(f.a)); ctx.fillStyle = '#3ecf6e';
      ctx.beginPath(); ctx.arc(px, py - 5, 2.6, 0, 7); ctx.fill();
    }
  }
  // noms des quartiers
  ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
  for (const n of districts) {
    if (!n.depth) continue;
    const fs = Math.max(9, Math.min(14, view.s * 0.55 * (n.depth === 1 ? 1.15 : 0.9)));
    if (n.depth > 1 && view.s < 22) continue;
    const [px, py] = iso(n.x, n.y + n.h);
    ctx.font = `${n.depth === 1 ? 700 : 500} ${fs}px system-ui,sans-serif`;
    ctx.fillStyle = `hsl(${hue(n.path)} 70% 78%)`;
    ctx.fillText(n.name + '/', px + 4, py - fs * .2);
  }
}

/* ---------- interactions tactiles ---------- */
function hit(mx, my) {
  const order = buildings.slice().sort((p, q) => (q.x + q.y) - (p.x + p.y));
  for (const b of order) {
    const f = cur(b), z = H(Math.max(f[st()], st() === 'a' && f.a === 0 ? f.b : 0));
    if (z <= 0) continue;
    const pts = [iso(b.x, b.y, z), iso(b.x + b.w, b.y, z), iso(b.x + b.w, b.y, 0), iso(b.x + b.w, b.y + b.d, 0), iso(b.x, b.y + b.d, 0), iso(b.x, b.y + b.d, z)];
    ctx.beginPath(); pts.forEach((p, i) => i ? ctx.lineTo(...p) : ctx.moveTo(...p)); ctx.closePath();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    if (ctx.isPointInPath(mx, my)) return b;
  }
  return null;
}
function showInfo(b) {
  sel = b; const el = $('#info');
  if (!b) { el.style.display = 'none'; draw(); return; }
  const f = cur(b), delta = f.a - f.b;
  const status = f.b === 0 ? '🏗️ nouveau bâtiment' : f.a === 0 ? '💥 démoli' : changed(f) ? '🔧 en travaux' : 'inchangé';
  const where = TL.on ? `au commit <b>${esc(TLD[TL.k][0])}</b> · ` : '';
  el.innerHTML = `<div class="p">${esc(f.p)}</div>${where}${status} · quartier <b>${b.n.path || '/'}</b><br>
  ${f.b} → <b>${f.a}</b> étages <span style="color:${delta >= 0 ? 'var(--add)' : 'var(--rem)'}">(${delta >= 0 ? '+' : ''}${delta})</span>
  · <span style="color:var(--add)">+${f.add}</span> <span style="color:var(--rem)">−${f.rem}</span>`;
  el.style.display = 'block'; draw();
}
const pts = new Map(); let last = null, moved = 0;
wrap.addEventListener('pointerdown', e => { if (e.target.id === 'reset') return; wrap.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.offsetX, e.offsetY]); moved = 0; last = null; });
wrap.addEventListener('pointermove', e => {
  if (!pts.has(e.pointerId)) return;
  const prev = pts.get(e.pointerId); pts.set(e.pointerId, [e.offsetX, e.offsetY]);
  if (pts.size === 1) { view.tx += e.offsetX - prev[0]; view.ty += e.offsetY - prev[1]; moved += Math.abs(e.offsetX - prev[0]) + Math.abs(e.offsetY - prev[1]); }
  else if (pts.size === 2) {
    const [p, q] = [...pts.values()], dist = Math.hypot(p[0] - q[0], p[1] - q[1]), cx = (p[0] + q[0]) / 2, cy = (p[1] + q[1]) / 2;
    if (last) zoomAt(cx, cy, dist / last); last = dist; moved = 99;
  }
  draw();
});
const up = e => {
  if (pts.size === 1 && moved < 6 && pts.has(e.pointerId)) showInfo(hit(e.offsetX * DPR, e.offsetY * DPR));
  pts.delete(e.pointerId); last = null;
};
wrap.addEventListener('pointerup', up); wrap.addEventListener('pointercancel', up);
wrap.addEventListener('wheel', e => { e.preventDefault(); zoomAt(e.offsetX, e.offsetY, e.deltaY < 0 ? 1.12 : 1 / 1.12); draw(); }, { passive: false });
function zoomAt(cx, cy, k) {
  const ns = Math.max(4, Math.min(160, view.s * k)); k = ns / view.s;
  view.tx = cx - (cx - view.tx) * k; view.ty = cy - (cy - view.ty) * k; view.s = ns;
}
function focusOn(b) {
  const r = wrap.getBoundingClientRect(); view.s = Math.max(view.s, 45);
  view.tx = 0; view.ty = 0; const [px, py] = iso(b.x + .35, b.y + .35, H(cur(b).a) / 2);
  view.tx = r.width / 2 - px; view.ty = r.height / 2 - py; showInfo(b);
  wrap.scrollIntoView({ behavior: 'smooth', block: 'center' });
}
$('#reset').onclick = () => { showInfo(null); fit(); };
for (const id of ['state', 'scale', 'focus'])
  $('#' + id).onclick = e => { const v = e.target.dataset.v; if (!v) return; opt[id] = v;
    $('#' + id).querySelectorAll('button').forEach(x => x.classList.toggle('on', x.dataset.v === v)); draw(); };

/* ---------- textes ---------- */
const chg = DATA.files.filter(changed).sort((p, q) => (q.add + q.rem) - (p.add + p.rem));
const tot = chg.reduce((s, f) => [s[0] + f.add, s[1] + f.rem], [0, 0]);
$('#title').textContent = `🏙️ ${DATA.repo}`;
$('#range').innerHTML = `itération <b>${DATA.from}</b> → <b>${DATA.to}</b> · ${DATA.commits.length} commits`;
$('#stats').innerHTML = `<span class="chip">${DATA.files.filter(f => f.a > 0).length} bâtiments</span><span class="chip">${districts.length - 1} quartiers</span>
<span class="chip">${chg.length} chantiers</span><span class="chip"><span class="g">+${tot[0]}</span> / <span class="r">−${tot[1]}</span> étages</span>`;
$('#list').innerHTML = chg.map((f, i) => `<div class="row" data-i="${DATA.files.indexOf(f)}"><span class="n">${esc(f.p)}
${f.b === 0 ? ' <span class="tag">neuf</span>' : f.a === 0 ? ' <span class="tag del">démoli</span>' : ''}</span>
<span class="d">${f.b}→${f.a} <span style="color:var(--add)">+${f.add}</span> <span style="color:var(--rem)">−${f.rem}</span></span></div>`).join('');
$('#list').onclick = e => { const r = e.target.closest('.row'); if (r) focusOn(buildings.find(b => b.f === DATA.files[+r.dataset.i])); };
$('#commits').innerHTML = DATA.commits.map(c => `<li>${c.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</li>`).join('');
const pbtn = $('#pbtn'), scrub = $('#scrub'), pexit = $('#pexit'), tlEl = $('#tl');
function tlShow() {
  const c = TLD[TL.k]; scrub.value = TL.k;
  tlEl.style.display = 'block';
  tlEl.innerHTML = `commit <b>${TL.k + 1}</b> / ${TLD.length} · ${esc(c[0])} · ${c[2].length} fichier(s)<span class="m">${esc(c[1])}</span>`;
  if (sel) showInfo(sel); else draw();
}
function tlStop() { clearInterval(TL.timer); TL.timer = null; pbtn.textContent = TL.k >= TLD.length - 1 ? '▶ Rejouer' : '▶ Reprendre'; }
function tlPlay() {
  if (!TL.on || TL.k >= TLD.length - 1) { TL.on = true; tlGoto(0); }
  pexit.style.display = ''; pbtn.textContent = '❚❚ Pause'; tlShow();
  TL.timer = setInterval(() => { if (tlStep()) tlShow(); else tlStop(); }, +$('#speed').value);
}
pbtn.onclick = () => TL.timer ? tlStop() : tlPlay();
$('#speed').onchange = () => { if (TL.timer) { tlStop(); tlPlay(); } };
scrub.oninput = () => { if (TL.timer) tlStop(); TL.on = true; pexit.style.display = ''; tlGoto(+scrub.value); tlShow(); };
pexit.onclick = () => { tlStop(); TL.on = false; tlEl.style.display = 'none'; pexit.style.display = 'none'; pbtn.textContent = '▶ Construire'; showInfo(null); };
if (TLD.length > 1) { $('#play').classList.add('on'); scrub.max = TLD.length - 1; }
addEventListener('resize', fit); fit();
</script>
</body>
</html>
'''

if __name__ == "__main__":
    main()
