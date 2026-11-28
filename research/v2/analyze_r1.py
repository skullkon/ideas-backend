"""Анализ раунда 1 (темы в ленте).

Вход: research/v2/data/r1_raw.json  ({codebook, viewers, results})
Выход: печать таблиц + research/v2/data/r1_summary.json
"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent
RAW = ROOT / "data" / "r1_raw.json"
WATCH_SCORE = {"swipe": 0.0, "lt5s": 0.1, "half": 0.5, "end": 1.0}


def spearman(a, b):
    def ranks(x):
        order = sorted(range(len(x)), key=lambda i: x[i])
        r = [0.0] * len(x)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r

    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = math.sqrt(sum((x - ma) ** 2 for x in ra))
    vb = math.sqrt(sum((y - mb) ** 2 for y in rb))
    return cov / (va * vb) if va and vb else float("nan")


def wilson(k, n, z=1.96):
    if n == 0:
        return (0, 0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - m) / d, (c + m) / d)


def bradley_terry(wins, items, iters=500):
    """wins[(a,b)] = сколько раз a предпочли b. MM-алгоритм Хантера."""
    p = {i: 1.0 for i in items}
    w = defaultdict(float)
    n = defaultdict(float)
    for (a, b), c in wins.items():
        w[a] += c
        n[frozenset((a, b))] += c
    for _ in range(iters):
        new = {}
        for i in items:
            denom = 0.0
            for j in items:
                if i == j:
                    continue
                nij = n.get(frozenset((i, j)), 0)
                if nij:
                    denom += nij / (p[i] + p[j])
            new[i] = (w[i] + 0.5) / denom if denom else p[i]
        s = sum(new.values())
        p = {i: v * len(items) / s for i, v in new.items()}
    return p


def main(raw_path=RAW):
    data = json.loads(Path(raw_path).read_text())
    codebook = data["codebook"]
    viewers = {v["id"]: v for v in data["viewers"]}
    rows = []  # (viewer_id, model, group, code, stop, watch, seen)
    feeds = {}
    top3s = {}
    for g in data["results"]:
        for v in g["r"]["viewers"]:
            vid = v["viewer_id"]
            feeds[vid] = [c["code"] for c in v["cards"]]
            top3s[vid] = v["top3"]
            for c in v["cards"]:
                if c["code"] not in codebook:
                    continue
                rows.append((vid, g["model"], g["group"], c["code"], c["stop"], c["watch"], c["seen_before"]))

    def agg(filter_fn=lambda r: True):
        st = defaultdict(lambda: [0, 0, 0.0, 0])
        for r in rows:
            if not filter_fn(r):
                continue
            s = st[r[3]]
            s[0] += 1
            s[1] += int(r[4])
            s[2] += WATCH_SCORE.get(r[5], 0)
            s[3] += int(r[6])
        return st

    allst = agg()
    # Bradley–Terry по top3: каждый из top3 побеждает все не-top3 карточки ленты, и выше стоящий в top3 — нижестоящих
    wins = defaultdict(float)
    for vid, feed in feeds.items():
        t3 = [c for c in top3s.get(vid, []) if c in feed]
        rest = [c for c in feed if c not in t3]
        for i, a in enumerate(t3):
            for b in t3[i + 1:]:
                wins[(a, b)] += 1
            for b in rest:
                wins[(a, b)] += 1
    items = sorted({c for f in feeds.values() for c in f if c in codebook})
    bt = bradley_terry(wins, items)

    table = []
    for code in items:
        n, k, ws, seen = allst[code]
        lo, hi = wilson(k, n)
        table.append({
            "code": code, "name": codebook[code], "n": n,
            "stop": k / n if n else 0, "stop_ci": [lo, hi],
            "watch": ws / n if n else 0, "seen": seen / n if n else 0,
            "bt": bt[code],
        })
    table.sort(key=lambda r: -r["stop"])

    print(f"зрителей: {len(feeds)}, показов: {len(rows)}\n")
    print(f"{'карточка':58} {'n':>3} {'стоп':>5} {'95% ДИ':>11} {'досм':>5} {'баян':>5} {'BT':>5}")
    for r in table:
        print(f"{r['name'][:58]:58} {r['n']:>3} {r['stop']*100:>4.0f}% "
              f"{r['stop_ci'][0]*100:>4.0f}–{r['stop_ci'][1]*100:<4.0f}% {r['watch']*100:>4.0f}% "
              f"{r['seen']*100:>4.0f}% {r['bt']:>5.2f}")

    # Сегменты
    segs = {
        "без звука": lambda r: viewers[r[0]]["sound"] == "off",
        "≤17 лет": lambda r: viewers[r[0]]["age"] in ("14 лет", "15 лет", "17 лет"),
        "36+ лет": lambda r: viewers[r[0]]["age"] in ("36 лет", "48 лет"),
        "насмотренные": lambda r: viewers[r[0]]["nauchpop"].startswith("насмотрен"),
        "женщины": lambda r: viewers[r[0]]["gender"] == "ж",
        "мужчины": lambda r: viewers[r[0]]["gender"] == "м",
    }
    seg_out = {}
    print("\nСегменты (доля стопа по нашим темам, топ-5 / дно-3):")
    for name, fn in segs.items():
        st = agg(fn)
        lst = [(codebook[c], st[c][1] / st[c][0], st[c][0]) for c in st if codebook[c].startswith("T") and st[c][0] >= 2]
        lst.sort(key=lambda x: -x[1])
        seg_out[name] = lst
        print(f"  {name}: топ {[f'{x[0][4:40]} {x[1]*100:.0f}%' for x in lst[:5]]}")
        print(f"  {' '*len(name)}  дно {[f'{x[0][4:40]} {x[1]*100:.0f}%' for x in lst[-3:]]}")

    # Надёжность: согласие моделей и половин панели (по темам T)
    def rate_by(fn):
        st = agg(fn)
        return {c: st[c][1] / st[c][0] for c in st if st[c][0] and codebook[c].startswith("T")}

    rel = {}
    for label, f1, f2 in [
        ("haiku vs sonnet", lambda r: r[1] == "haiku", lambda r: r[1] == "sonnet"),
        # половины, в каждой поровну haiku и sonnet
        ("половина A vs половина B", lambda r: r[2] in (0, 3, 4, 7), lambda r: r[2] in (1, 2, 5, 6)),
    ]:
        a, b = rate_by(f1), rate_by(f2)
        common = sorted(set(a) & set(b))
        rel[label] = spearman([a[c] for c in common], [b[c] for c in common])
        print(f"\nСогласие {label}: Spearman = {rel[label]:.2f} (по {len(common)} темам)")

    base = sum(r[4] for r in rows) / len(rows)
    print(f"\nОбщая доля стопа: {base*100:.0f}%")
    out = {"table": table, "segments": seg_out, "reliability": rel, "base_stop": base}
    (ROOT / "data" / "r1_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(*(sys.argv[1:2] or []))
