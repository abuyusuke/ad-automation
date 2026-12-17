"""同一案件・月内の連続する2週と、残り7日間の費用案を比較する。"""
import calendar
import json
from datetime import date, timedelta
from fractions import Fraction as F
from pathlib import Path

POLICY = {
    "超過": ("増額を相談。承認までは現予算内に抑える", "低効率な対象の縮小・停止を検討", "悪化への寄与が大きい対象の縮小・停止を検討"),
    "許容内": ("継続", "継続", "低効率な対象を縮小し、好調な対象へ再配分を検討"),
    "不足": ("好調な対象を拡大", "相対的に良い対象から拡大", "低効率な対象を縮小し、削減額を上回る追加施策を検討"),
}


def sample():
    return json.loads(
        Path(__file__).with_name("example.json").read_text(encoding="utf-8")
    )


def check(condition, message):
    if not condition:
        raise ValueError(message)


def count(n, label, minimum=0):
    check(type(n) is int and n >= minimum, label + "が未取得または範囲外")
    return n


def pacing(total, budget):
    count(budget, "月間予算", 1)
    count(total, "月末見込み")
    return "不足" if total * 10 < budget * 9 else "超過" if total > budget else "許容内"


def grade(cpa, target, tolerance):
    delta = (cpa - target) * 100
    return 0 if delta < -target * tolerance else 2 if delta > target * tolerance else 1


def pct(x):
    return f"{float(x * 100):+.1f}%"


def yen(x):
    return f"{int(x + F(1, 2)):,}円"


def metrics(row):
    cost, orders, clicks, impressions = (
        count(row.get(k), label)
        for k, label in (
            ("cost", "費用"),
            ("orders", "購入数"),
            ("clicks", "クリック数"),
            ("impressions", "表示回数"),
        )
    )
    check(orders > 0, "購入ゼロ。計測・購入経路・計上の遅れを確認")
    check(cost and clicks and impressions, "費用・クリック・表示のいずれかがゼロ")
    return (
        F(cost, orders),
        F(cost * 1000, impressions),
        F(clicks, impressions),
        F(cost, clicks),
        F(orders, clicks),
    )


def assess(data):
    end = date.fromisoformat(data["as_of"])
    check(end.day + 7 == calendar.monthrange(end.year, end.month)[1], "月末まで7日必要")
    rows = data["campaigns"]
    check(len(rows) == 2 and len({r["name"] for r in rows}) == 2, "異なる2対象が必要")
    budget = count(data["budget"], "月間予算", 1)
    spent = count(data["spent_before_weeks"], "比較期間前の費用")
    for r in rows:
        check(len(r["remaining"]) == 7, "残日数と予測日数が不一致")
        spent += sum(count(r[w]["cost"], "週間費用") for w in ("before", "now"))
    base = [sum(count(v, "予測費用") for v in r["remaining"]) for r in rows]
    total = spent + sum(base)
    band = pacing(total, budget)
    ratio = f"{float(F(total*100,budget)):.3f}".rstrip("0").rstrip(".")
    gap = F(95 * budget, 100) - total
    adjustment = (
        "目標と一致。"
        if not gap
        else f"目標まであと{yen(gap)}。"
        if gap > 0
        else f"目標より{yen(-gap)}多い見込み。"
    )
    if spent > budget:
        adjustment += "実績だけで上限を超過。残期間の配分だけでは解消できません。"
    lines = [
        "# 週次レビュー｜食材宅配（架空）",
        "",
        f"**月末見込み {yen(total)}（予算比 {ratio}%・{band}）**",
        "",
        f"案件全体・円建て。{end} までの実績 {yen(spent)} ＋ 残り7日の予測 {yen(sum(base))}。"
        f"月予算 {yen(budget)}、目標はその95%（{yen(F(95*budget,100))}）。",
        f"{adjustment}上限超過分は {yen(max(0,total-budget))}。",
        "",
        f"今週 {end-timedelta(days=6)} 〜 {end} ／ 前週 {end-timedelta(days=13)} 〜 {end-timedelta(days=7)}。"
        "集計条件は初回購入を一つの広告だけに割り当てること。",
    ]
    try:
        evaluate(data, rows, lines, band, total, base)
    except (KeyError, ValueError, TypeError) as exc:
        lines.extend(["", f"**施策判断を保留**　{exc}。入力と計上状況を確認して再集計してください。"])
    lines += ["", "[判定条件と計算方法](README.md) ｜ [入力例](example.json) ｜ [集計処理](review.py)"]
    return lines


def evaluate(d, rows, lines, band, total, base):
    check(d["deduplicated"] is True, "注文の重複を未確認")
    check(d["comparable"] is True, "計測条件・設定変更・曜日構成を確認")
    target = count(d["target_cpa"], "目標CPA", 1)
    tol = count(d["tolerance_percent"], "許容幅")
    check(tol < 100, "許容幅が過大")
    holds = []
    for r in rows:
        name = r["name"]
        check(r["pending"] is False, name + "は計上待ちまたは確定状況が不明")
        for w in ("before", "now"):
            row = r[w]
            try:
                metrics(row)
            except ValueError as exc:
                raise ValueError(f"{name}（{'今週' if w=='now' else '前週'}）{exc}") from exc
            if row["orders"] < count(d["min_orders"], "最低購入数", 1) or row[
                "clicks"
            ] < count(d["min_clicks"], "最低クリック数", 1):
                holds.append(name + "は母数不足。設定変更を確認し、2〜3週の累計でも比較")
        if r["recovering"] is not False:
            holds.append(name + "は回復傾向を再確認。直近の費用配分・CPM・CPAを点検")
        if r["frequency_up"] is not False:
            holds.append(name + "は接触頻度を確認。同期間のリーチと素材別の反応を比較")
    old, now = [[r[w] for r in rows] for w in ("before", "now")]
    prev, cur = [
        F(sum(x["cost"] for x in period), sum(x["orders"] for x in period))
        for period in (old, now)
    ]
    state = grade(cur, target, tol)
    lines[2] += f"　**今週CPA {yen(cur)}**"
    lines += [
        "",
        f"今週 {yen(sum(x['cost'] for x in now))} ÷ {sum(x['orders'] for x in now)}件。"
        f"目標 {yen(target)} 比 {pct(cur/target-1)} ／ 前週 {yen(prev)} 比 {pct(cur/prev-1)}。",
        "",
        f"暫定基準は目標の±{tol}%以内を同程度、各週・各対象で購入{d['min_orders']}件、クリック{d['min_clicks']}回以上。",
    ]
    if holds:
        lines += ["", "**判断保留**"] + ["- " + s for s in dict.fromkeys(holds)]
    else:
        lines += ["", f"**方針**　{POLICY[band][state]}。"]
    orders = sum(x["orders"] for x in now)
    impacts = [
        (b["cost"] - a["cost"] - prev * (b["orders"] - a["orders"])) / orders
        for a, b in zip(old, now)
    ]
    try:
        if not holds and band == "許容内" and state == 2:
            compare_options(d, rows, lines, total, base, now, impacts, target, tol)
    finally:
        breakdown(lines, rows, old, now, impacts)


def breakdown(lines, rows, old, now, impacts):
    lines += [
        "",
        "## 変化の内訳",
        "",
        "|対象|費用 前週→今週|購入|CPA|全体CPAへの寄与|",
        "|---|---:|---:|---:|---:|",
    ]
    for r, a, b, effect in zip(rows, old, now, impacts):
        lines.append(
            f"|{r['name']}|{yen(a['cost'])} → {yen(b['cost'])}|{a['orders']} → {b['orders']}|"
            f"{yen(metrics(a)[0])} → {yen(metrics(b)[0])}|{float(effect):+,.1f}円|"
        )
    lines += [
        "",
        "寄与額の合計は全体CPAの前週差（表示は丸め）。正の値ほど悪化に寄与。",
        "",
        "|対象|CPM|CTR|CPC|購入率（クリック基準）|",
        "|---|---:|---:|---:|---:|",
    ]
    for r, a, b in zip(rows, old, now):
        pairs = zip(
            metrics(a)[1:],
            metrics(b)[1:],
            (yen, lambda v: f"{float(v):.2%}", yen, lambda v: f"{float(v):.2%}"),
        )
        lines.append(
            "|"
            + r["name"]
            + "|"
            + "|".join(f"{fmt(x)} → {fmt(y)}" for x, y, fmt in pairs)
            + "|"
        )
    for r, a, b in zip(rows, old, now):
        old_cpa, _, _, old_cpc, old_rate = metrics(a)
        new_cpa, _, _, new_cpc, new_rate = metrics(b)
        if new_cpa > old_cpa:
            factors = []
            if new_cpc > old_cpc:
                factors.append("クリック単価の上昇（入札・配信先の構成を確認）")
            if new_rate < old_rate:
                factors.append("購入率の低下（流入の内訳・購入画面・計測を確認）")
            lines += [
                "",
                r["name"] + "のCPA上昇に関係した変化は" + "、".join(factors) + "。原因の特定には追加確認が必要です。",
            ]


def compare_options(d, rows, lines, total, base, now, impacts, target, tol):
    good, bad = sorted(range(2), key=lambda i: metrics(now[i])[0])
    low, high = (metrics(now[i])[0] for i in (good, bad))
    check(grade(low, target, tol) == 0 and impacts[bad] > 0, "拡大先または悪化への寄与が不明")
    check(min(base) > 0, "残期間の配信予定を確認")
    capacity = count(rows[good]["extra_capacity"], "拡大余地")
    moves = sorted({count(m, "移動額", 1) for m in d["transfer_options"]})
    moves = [0] + [m for m in moves if m <= capacity and m < base[bad]]
    check(len(moves) > 1, "実行可能な移動額なし")
    lines += [
        "",
        f"**試す案**　{rows[bad]['name']}から{rows[good]['name']}へ最小の変更額 {yen(moves[1])} を移す。"
        "追加枠でも今週の平均CPAが続く仮定なので、小さく試して増額余地を確かめる。",
        "",
        "## 残り7日間の配分案",
        "",
        f"|移動額|{rows[good]['name']}|{rows[bad]['name']}|購入見込み|期間CPA|月末着地|",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for move in moves:
        up, down = base[good] + move, base[bad] - move
        expected = up / low + down / high
        lines.append(
            f"|{yen(move)}|{yen(up)}|{yen(down)}|{float(expected):.1f}件|"
            f"{yen((up+down)/expected)}|{yen(total)}|"
        )
    needed = F(sum(base), target)
    best = (base[good] + moves[-1]) / low + (base[bad] - moves[-1]) / high
    if best < needed:
        lines += [
            "",
            f"目標CPAに必要な購入数は少なくとも {-(-needed.numerator//needed.denominator)}件。今回の配分案では届かないため、購入率の改善も検討します。",
        ]
    lines += [
        "",
        f"縮小する部分のCPAを {yen(high)} と仮定すると、追加分のCPAがこれ以上なら購入増は見込めない。"
        "翌日は消化額と配信状態を確認。7日分の計上確定後に合計購入数とCPAを再評価し、悪化時は元の配分も検討する。",
    ]


def report(data):
    try:
        return "\n".join(assess(data))
    except (ValueError, KeyError, TypeError) as exc:
        return f"判断保留。予算・対象期間・費用を確認してください（{exc}）。"


if __name__ == "__main__":
    print(report(sample()))
