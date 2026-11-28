"""Анализ раунда 2 (типы хуков, межгрупповой дизайн).

Вход: research/v2/data/r2_raw.json
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

from analyze_r1 import WATCH_SCORE, wilson

ROOT = Path(__file__).parent


def main(raw_path=ROOT / "data" / "r2_raw.json"):
    d = json.loads(Path(raw_path).read_text())
    cb, viewers = d["codebook"], {v["id"]: v for v in d["viewers"]}
    rows = []
    for g in d["results"]:
        for v in g["r"]["viewers"]:
            for c in v["cards"]:
                if c["code"] in cb:
                    rows.append({"v": viewers.get(v["viewer_id"], {}), "model": g["model"], **cb[c["code"]],
                                 "stop": bool(c["stop"]), "watch": WATCH_SCORE.get(c["watch"], 0),
                                 "seen": bool(c["seen_before"]), "thought": c["thought"]})
    ours = [r for r in rows if r["kind"] == "T"]
    dist = [r for r in rows if r["kind"] == "D"]

    def stat(rs):
        n = len(rs)
        k = sum(r["stop"] for r in rs)
        lo, hi = wilson(k, n)
        return {"n": n, "stop": k / n if n else 0, "ci": (lo, hi),
                "watch": sum(r["watch"] for r in rs) / n if n else 0,
                "seen": sum(r["seen"] for r in rs) / n if n else 0}

    def fmt(s):
        return (f"n={s['n']:>3}  стоп {s['stop']*100:>3.0f}% [{s['ci'][0]*100:>2.0f}–{s['ci'][1]*100:>3.0f}]  "
                f"досмотр {s['watch']*100:>3.0f}%  баян {s['seen']*100:>3.0f}%")

    hooks = sorted({r["hook"] for r in ours})
    topics = sorted({r["topic"] for r in ours})
    print(f"показов наших карточек: {len(ours)}, дистракторов: {len(dist)}")
    print(f"дистракторы в среднем: {fmt(stat(dist))}\n")

    out = {"by_hook": {}, "by_topic_hook": {}, "segments": {}, "models": {}}
    print("ТИП ХУКА (все темы):")
    for hk in hooks:
        s = stat([r for r in ours if r["hook"] == hk])
        out["by_hook"][hk] = s
        print(f"  {hk:16} {fmt(s)}")

    print("\nЭффект хука относительно A_вопрос внутри темы (п.п. стопа):")
    eff = defaultdict(list)
    for t in topics:
        base = stat([r for r in ours if r["topic"] == t and r["hook"] == "A_вопрос"])["stop"]
        for hk in hooks:
            eff[hk].append(stat([r for r in ours if r["topic"] == t and r["hook"] == hk])["stop"] - base)
    for hk in hooks:
        e = eff[hk]
        print(f"  {hk:16} среднее {sum(e)/len(e)*100:+.0f} п.п.; по темам: {', '.join(f'{x*100:+.0f}' for x in e)}  "
              f"(лучше A в {sum(x > 0 for x in e)}/{len(e)} темах)")

    print("\nТЕМА × ХУК (стоп % / досмотр %):")
    print(f"  {'':10}" + "".join(f"{hk:>18}" for hk in hooks))
    for t in topics:
        cells = []
        for hk in hooks:
            s = stat([r for r in ours if r["topic"] == t and r["hook"] == hk])
            out["by_topic_hook"][f"{t}|{hk}"] = s
            cells.append(f"{s['stop']*100:>5.0f} / {s['watch']*100:<3.0f} (n{s['n']})")
        print(f"  {t:10}" + "".join(f"{c:>18}" for c in cells))

    print("\nПо моделям (стоп по типу хука):")
    for m in sorted({r["model"] for r in ours}):
        line = {hk: stat([r for r in ours if r["model"] == m and r["hook"] == hk])["stop"] for hk in hooks}
        out["models"][m] = line
        print(f"  {m:7} " + "  ".join(f"{hk[:1]} {v*100:.0f}%" for hk, v in line.items()))

    segs = {
        "звук выкл": lambda r: r["v"].get("sound") == "off",
        "≤17 лет": lambda r: r["v"].get("age") in ("14 лет", "15 лет", "17 лет"),
        "18–27": lambda r: r["v"].get("age") in ("21 год", "23 года", "27 лет"),
        "36+": lambda r: r["v"].get("age") in ("36 лет", "48 лет"),
        "насмотренные": lambda r: str(r["v"].get("nauchpop", "")).startswith("насмотрен"),
        "уставшие": lambda r: str(r["v"].get("fatigue", "")).startswith("уставш"),
    }
    print("\nСегменты (стоп по типу хука):")
    for name, fn in segs.items():
        line = {hk: stat([r for r in ours if fn(r) and r["hook"] == hk]) for hk in hooks}
        out["segments"][name] = {hk: s["stop"] for hk, s in line.items()}
        print(f"  {name:13} " + "  ".join(f"{hk[:1]} {s['stop']*100:>3.0f}% (n{s['n']})" for hk, s in line.items()))

    print("\nПримеры мыслей:")
    for t in topics:
        for hk in hooks:
            th = [("+" if r["stop"] else "−") + r["thought"] for r in ours if r["topic"] == t and r["hook"] == hk][:4]
            print(f"  {t}/{hk[:1]}: {' / '.join(th)}")
    (ROOT / "data" / "r2_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(*(sys.argv[1:2] or []))
