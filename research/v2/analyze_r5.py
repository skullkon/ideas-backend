"""Анализ раунда 5 (проверка формулы: воронка лента → просмотр).

Вход: research/v2/data/r5_raw.json
Метрика «сек/показ»: смахнул в ленте = 1 с; остановился = секунды до ухода (кусок = 2.5 с, 10 кусков).
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

from analyze_r1 import wilson

ROOT = Path(__file__).parent
NCH, CH = 10, 2.5


def main(raw_path=ROOT / "data" / "r5_raw.json"):
    d = json.loads(Path(raw_path).read_text())
    cb = d["codebook"]
    imps = []  # показы наших карточек
    for g in d["results"]:
        watch = {}
        for w in (g.get("watch") or {}).get("views", []):
            watch[(w["viewer_id"], w["video"])] = w
        for v in (g.get("feedRes") or {}).get("viewers", []):
            for c in v["cards"]:
                meta = cb.get(c["code"])
                if not meta or meta["kind"] != "T":
                    continue
                rec = {"topic": meta["topic"], "arm": meta["arm"], "stop": bool(c["stop"]),
                       "model": g.get("feedModel"), "sec": 1.0, "finished": False,
                       "like": False, "share": False, "rewatch": False, "subscribe": False, "watched": False}
                if c["stop"]:
                    w = watch.get((v["viewer_id"], c["code"]))
                    if w:
                        ch = sorted(w["chunks"], key=lambda x: x["i"])
                        left = NCH + 1
                        for x in ch:
                            if not x["stay"]:
                                left = x["i"]
                                break
                        rec.update(watched=True, finished=left == NCH + 1, sec=min(left, NCH) * CH,
                                   **{k: bool(w[k]) for k in ("like", "share", "rewatch", "subscribe")})
                    else:
                        rec["sec"] = CH
                imps.append(rec)

    def s(rs):
        n = len(rs)
        st = [r for r in rs if r["stop"]]
        wt = [r for r in st if r["watched"]]
        k = len(st)
        return {"n": n, "stop": k / n if n else 0, "stop_ci": wilson(k, n),
                "finish_cond": sum(r["finished"] for r in wt) / len(wt) if wt else 0, "n_watch": len(wt),
                "sec_per_imp": sum(r["sec"] for r in rs) / n if n else 0,
                "finish_per_imp": sum(r["finished"] for r in rs) / n if n else 0,
                **{f"{k}_per100": 100 * sum(r[k] for r in rs) / n if n else 0 for k in ("like", "share", "rewatch", "subscribe")}}

    arms = ["K", "F1", "F2"]
    out = {"by_arm": {}, "by_topic_arm": {}, "by_model": {}}
    print(f"показов наших роликов: {len(imps)}\n")
    print("ВАРИАНТ          показы  стоп в ленте       досмотр|стоп  досмотр/показ  сек/показ  лайк/шер/пересм на 100 показов")
    names = {"K": "K контроль", "F1": "Ф1 хук+ответ сразу", "F2": "Ф2 хук+ложный ответ"}
    for a in arms:
        r = s([x for x in imps if x["arm"] == a])
        out["by_arm"][a] = r
        print(f"{names[a]:20} {r['n']:>3}   {r['stop']*100:>3.0f}% [{r['stop_ci'][0]*100:.0f}–{r['stop_ci'][1]*100:.0f}]   "
              f"{r['finish_cond']*100:>3.0f}% (n{r['n_watch']})     {r['finish_per_imp']*100:>4.1f}%      {r['sec_per_imp']:>4.1f}     "
              f"{r['like_per100']:.0f} / {r['share_per100']:.0f} / {r['rewatch_per100']:.0f}")

    print("\nТЕМА × ВАРИАНТ (стоп % / досмотр|стоп % / сек на показ):")
    for t in sorted({x["topic"] for x in imps}):
        cells = []
        for a in arms:
            r = s([x for x in imps if x["topic"] == t and x["arm"] == a])
            out["by_topic_arm"][f"{t}|{a}"] = r
            cells.append(f"{a:2} {r['stop']*100:>3.0f}/{r['finish_cond']*100:>3.0f}/{r['sec_per_imp']:>4.1f}s")
        print(f"  {t:9} " + "   ".join(cells))

    print("\nПо модели ленты (стоп и сек/показ):")
    for m in sorted({x["model"] for x in imps if x["model"]}):
        line = {a: s([x for x in imps if x["model"] == m and x["arm"] == a]) for a in arms}
        out["by_model"][m] = {a: {"stop": v["stop"], "sec": v["sec_per_imp"]} for a, v in line.items()}
        print(f"  {m:7} " + "  ".join(f"{a} стоп {v['stop']*100:.0f}% · {v['sec_per_imp']:.1f}с" for a, v in line.items()))

    wins = 0
    tot = 0
    for t in sorted({x["topic"] for x in imps}):
        k = s([x for x in imps if x["topic"] == t and x["arm"] == "K"])["sec_per_imp"]
        f = max(s([x for x in imps if x["topic"] == t and x["arm"] == a])["sec_per_imp"] for a in ("F1", "F2"))
        tot += 1
        wins += f > k
    print(f"\nЛучший Ф-вариант обгоняет контроль по сек/показ в {wins}/{tot} темах")
    Path(str(raw_path).replace("_raw", "_summary")).write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(*(sys.argv[1:2] or []))
