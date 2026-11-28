"""Анализ раунда 3 (посекундный просмотр структур).

Вход: research/v2/data/r3_raw.json
"""
import json
import sys
from collections import defaultdict, Counter
from pathlib import Path

from analyze_r1 import wilson

ROOT = Path(__file__).parent
NCH = 12


def main(raw_path=ROOT / "data" / "r3_raw.json"):
    d = json.loads(Path(raw_path).read_text())
    cb = d["codebook"]
    views = []
    for g in d["results"]:
        for v in g["r"]["views"]:
            if v["video"] not in cb:
                continue
            ch = sorted(v["chunks"], key=lambda c: c["i"])
            left = NCH + 1  # досмотрел
            for c in ch:
                if not c["stay"]:
                    left = c["i"]
                    break
            if not v["finished"] and left == NCH + 1:
                left = (ch[-1]["i"] if ch else 2)
            views.append({**cb[v["video"]], "model": g["model"], "left": left, "chunks": ch,
                          "finished": left == NCH + 1,
                          **{k: bool(v[k]) for k in ("like", "share", "rewatch", "subscribe")}})

    def curve(vs):
        # доля оставшихся ПОСЛЕ куска i (i=1 — хук, все 100%)
        return [sum(v["left"] > i for v in vs) / len(vs) for i in range(1, NCH + 1)]

    def summary(vs):
        n = len(vs)
        fin = sum(v["finished"] for v in vs)
        lo, hi = wilson(fin, n)
        avg_sec = sum(min(v["left"], NCH) * 2.5 for v in vs) / n
        return {"n": n, "finish": fin / n, "ci": (lo, hi), "avg_pct": avg_sec / 30,
                **{k: sum(v[k] for v in vs) / n for k in ("like", "share", "rewatch", "subscribe")},
                "curve": curve(vs)}

    structs = ["S1_ответ_сразу", "S2_ложный_ответ", "S4_ответ_в_конце", "S0_лекция"]
    topics = sorted({v["topic"] for v in views})
    out = {"by_struct": {}, "by_topic_struct": {}, "models": {}}
    print(f"просмотров: {len(views)}\n")
    print("СТРУКТУРА: досмотр, средний % просмотра, реакции")
    for s in structs:
        sm = summary([v for v in views if v["struct"] == s])
        out["by_struct"][s] = sm
        print(f"  {s:18} n={sm['n']:>3} досмотр {sm['finish']*100:>3.0f}% [{sm['ci'][0]*100:.0f}–{sm['ci'][1]*100:.0f}]  "
              f"ср.просмотр {sm['avg_pct']*100:>3.0f}%  лайк {sm['like']*100:>3.0f}%  шер {sm['share']*100:>3.0f}%  "
              f"пересмотр {sm['rewatch']*100:>3.0f}%  подписка {sm['subscribe']*100:>3.0f}%")

    print("\nКРИВЫЕ УДЕРЖАНИЯ (% оставшихся после куска; кусок = 2.5 с):")
    print("  " + " " * 18 + "".join(f"{(i+1)*2.5:>6.1f}" for i in range(NCH)))
    for s in structs:
        c = out["by_struct"][s]["curve"]
        print(f"  {s:18}" + "".join(f"{x*100:>6.0f}" for x in c))

    print("\nТЕМА × СТРУКТУРА (досмотр % / ср. просмотр %):")
    for t in topics:
        cells = []
        for s in structs:
            sm = summary([v for v in views if v["topic"] == t and v["struct"] == s])
            out["by_topic_struct"][f"{t}|{s}"] = sm
            cells.append(f"{s[:2]} {sm['finish']*100:>3.0f}/{sm['avg_pct']*100:<3.0f}(n{sm['n']})")
        print(f"  {t:8} " + "   ".join(cells))

    print("\nПо моделям (досмотр по структурам):")
    for m in sorted({v["model"] for v in views}):
        line = {s: summary([v for v in views if v["model"] == m and v["struct"] == s])["finish"] for s in structs}
        out["models"][m] = line
        print(f"  {m:7} " + "  ".join(f"{s[:2]} {x*100:.0f}%" for s, x in line.items()))

    print("\nТОЧКИ ОТВАЛА (кусок → сколько ушло; мысли уходящих):")
    for t in topics:
        for s in structs:
            vs = [v for v in views if v["topic"] == t and v["struct"] == s]
            exits = Counter(v["left"] for v in vs if not v["finished"])
            th = defaultdict(list)
            for v in vs:
                for c in v["chunks"]:
                    if not c["stay"]:
                        th[c["i"]].append(c["thought"])
            top = exits.most_common(2)
            desc = "; ".join(f"#{i}×{k}: {' / '.join(th[i][:2])}" for i, k in top)
            print(f"  {t}/{s[:2]}: {desc}")

    print("\nСредняя скука по кускам (все структуры, среди ещё смотрящих):")
    for s in structs:
        b = defaultdict(list)
        for v in views:
            if v["struct"] == s:
                for c in v["chunks"]:
                    b[c["i"]].append(c["boredom"])
        print(f"  {s:18}" + "".join(f"{(sum(b[i])/len(b[i]) if b[i] else float('nan')):>6.1f}" for i in range(2, NCH + 1)))

    out["factcheck"] = d.get("factcheck")
    (ROOT / "data" / "r3_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(*(sys.argv[1:2] or []))
