"""連続する2週の実績と当月の着地を基に、翌日から最大7日間の配分を比較する。"""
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


def midmonth():
    return json.loads(
        Path(__file__).with_name("midmonth.json").read_text(encoding="utf-8")
    )


def check(condition, message):
    if not condition:
        raise ValueError(message)


def count(n, label, minimum=0):
    check(type(n) is int and n >= minimum, label + "が未取得または範囲外")
    return n


def pacing(total, budget):
    count(budget, "月間予算", 1)
    check(type(total) in (int, F) and total >= 0, "月末見込みが範囲外")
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


def forecast(row, end, days):
    """手入力の各日見込み、または直近2回の同じ曜日の平均を使う。"""
    if "remaining" in row:
        check("history" not in row, "予測方式を一つに指定")
        check(len(row["remaining"]) == days, "月末までの残日数と予測日数が不一致")
        return [count(v, "予測費用") for v in row["remaining"]], None
    history = row.get("history")
    check(isinstance(history, dict), "曜日別の費用履歴なし")
    dates = [end - timedelta(days=i) for i in reversed(range(14))]
    check(
        set(history) == {day.isoformat() for day in dates},
        row["name"] + "の曜日別履歴不足または日付不一致。直近14日を確認",
    )
    actual = [count(history[day.isoformat()], "日別費用") for day in dates]
    check(
        sum(actual[:7]) == row["before"]["cost"]
        and sum(actual[7:]) == row["now"]["cost"],
        "日別と週別の費用が不一致",
    )
    averages = {
        day.weekday(): F(actual[i] + actual[i + 7], 2)
        for i, day in enumerate(dates[:7])
    }
    return [
        averages[(end + timedelta(days=i)).weekday()] for i in range(1, days + 1)
    ], actual


def assess(data):
    end = date.fromisoformat(data["as_of"])
    days = calendar.monthrange(end.year, end.month)[1] - end.day
    window = min(days, 7)
    rows = data["campaigns"]
    check(len(rows) >= 2 and len({r["name"] for r in rows}) == len(rows), "異なる2対象以上が必要")
    budget = count(data["budget"], "月間予算", 1)
    spent = count(data["spent_before_weeks"], "比較期間前の費用")
    check(end.day > 14 or spent == 0, "当月実績の重複を確認")
    base, later, sources = [], [], []
    for r in rows:
        costs = [count(r[w]["cost"], "週間費用") for w in ("before", "now")]
        future, history = forecast(r, end, days)
        if end.day < 14:
            check(history is not None, "月をまたぐ週は日別実績が必要")
            spent += sum(history[-end.day :])
        else:
            spent += sum(costs)
        base.append(sum(future[:window]))
        later.append(sum(future[window:]))
        sources.append("同じ曜日の直近2回の平均" if history is not None else "日別の入力値")
    total = spent + sum(base) + sum(later)
    band = pacing(total, budget)
    ratio = f"{float(F(total*100,budget)):.3f}".rstrip("0").rstrip(".")
    if (ratio == "100" and total > budget) or (ratio == "90" and band == "不足"):
        ratio = ("＞" if total > budget else "＜") + ratio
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
        f"案件全体・円建て。{end} までの実績 {yen(spent)} ＋ 残り{days}日の予測 {yen(sum(base)+sum(later))}。"
        f"月予算 {yen(budget)}、目標はその95%（{yen(F(95*budget,100))}）。",
        f"{adjustment}上限超過分は {yen(max(0,total-budget))}。",
        "",
        f"今週 {end-timedelta(days=6)} 〜 {end} ／ 前週 {end-timedelta(days=13)} 〜 {end-timedelta(days=7)}。"
        "集計条件は初回購入を一つの広告だけに割り当てること。",
    ]
    if days and (days != 7 or len(rows) > 2 or any("history" in r for r in rows)):
        tail = f"以降の{days-window}日間" if days > window else "期間後の当月費用"
        lines += [
            "",
            "## 月末までの費用予測",
            "",
            f"|対象|予測方法|翌日から{window}日間|{tail}|",
            "|---|---|---:|---:|",
        ]
        for row, method, first, rest in zip(rows, sources, base, later):
            lines.append(f"|{row['name']}|{method}|{yen(first)}|{yen(rest)}|")
        lines += [
            f"|合計|予測|{yen(sum(base))}|{yen(sum(later))}|",
            "",
            "季節性や販促による変化は未反映。表示額は円単位に丸め、判定には丸め前の値を使用。",
        ]
    try:
        evaluate(data, rows, lines, band, total, base, window)
    except (KeyError, ValueError, TypeError) as exc:
        lines.extend(["", f"**施策判断を保留**　{exc}。入力と計上状況を確認して再集計してください。"])
    source = (
        "midmonth.json" if any("history" in row for row in rows) else "example.json"
    )
    lines += ["", f"[判定条件と計算方法](README.md) ｜ [入力例]({source}) ｜ [集計処理](review.py)"]
    return lines


def evaluate(d, rows, lines, band, total, base, window):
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
    if not window:
        holds.append("月末のため当月の変更余地なし。翌月の予算を確認")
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
            compare_options(
                d, rows, lines, total, base, now, impacts, target, tol, window
            )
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


def compare_options(d, rows, lines, total, base, now, impacts, target, tol, window):
    check(total <= d["budget"], "予算上限を確認")
    rates = [metrics(x)[0] for x in now]
    options = sorted({count(m, "移動額", 1) for m in d["transfer_options"]})
    receivers = sorted(
        (
            i
            for i, rate in enumerate(rates)
            if grade(rate, target, tol) == 0 and base[i] > 0
        ),
        key=lambda i: (rates[i], rows[i]["name"]),
    )
    donors = sorted(
        (
            i
            for i, rate in enumerate(rates)
            if grade(rate, target, tol) == 2 and impacts[i] > 0 and base[i] > 0
        ),
        key=lambda i: (-impacts[i], rows[i]["name"]),
    )
    check(receivers and donors, "拡大先または悪化への寄与が不明")
    pairs = [
        (i, j)
        for j in donors
        for i in receivers
        if any(
            m <= count(rows[i]["extra_capacity"], "拡大余地") and m < base[j]
            for m in options
        )
    ]
    check(pairs, "実行可能な移動額なし")
    good, bad = pairs[0]
    high = rates[bad]
    moves = [0] + [
        m for m in options if m <= rows[good]["extra_capacity"] and m < base[bad]
    ]
    order = [good, bad] + [i for i in range(len(rows)) if i not in (good, bad)]
    heading = "|".join(rows[i]["name"] for i in order)
    end = date.fromisoformat(d["as_of"])
    period = (
        "残り"
        if end.day + window == calendar.monthrange(end.year, end.month)[1]
        else "翌日から"
    )
    baseline = sum(amount / rate for amount, rate in zip(base, rates))
    trial = baseline + moves[1] / rates[good] - moves[1] / rates[bad]
    lines += [
        "",
        "各商品の初回購入1件を同じ価値と仮定します。粗利や継続率が異なる場合は、配分を変える前に商品別の許容CPAを確認します。",
        "",
        f"**試す案**　{rows[bad]['name']}から{rows[good]['name']}へ最小の変更額 {yen(moves[1])} を移す。"
        "追加枠でも今週の平均CPAが続く仮定なので、小さく試して増額余地を確かめる。",
        "",
        f"## {period}{window}日間の配分案",
        "",
        f"|移動額|{heading}|購入見込み|期間CPA|月末着地|",
        "|" + "---:|" * (len(rows) + 4),
    ]
    for move in moves:
        allocation = base.copy()
        allocation[good] += move
        allocation[bad] -= move
        check(sum(allocation) == sum(base) and min(allocation) >= 0, "配分総額を確認")
        expected = sum(amount / rate for amount, rate in zip(allocation, rates))
        amounts = "|".join(yen(allocation[i]) for i in order)
        lines.append(
            f"|{yen(move)}|{amounts}|{float(expected):.1f}件|{yen(sum(base)/expected)}|{yen(total)}|"
        )
    needed = F(sum(base), target)
    best = expected
    if best < needed:
        lines += [
            "",
            f"目標CPAに必要な購入数は少なくとも {-(-needed.numerator//needed.denominator)}件。今回の配分案では届かないため、購入率の改善も検討します。",
        ]
    lines += [
        "",
        f"縮小する部分のCPAを {yen(high)} と仮定すると、追加分のCPAがこれ以上なら購入増は見込めない。"
        f"翌日は消化額と配信状態を確認。{window}日分の計上確定後に合計購入数とCPAを再評価し、悪化時は元の配分も検討する。",
        "",
        f"維持案の{float(baseline):.1f}件は未観測の試算です。変更後の実績が試算の{float(trial):.1f}件と一致しても、"
        "差を配分変更の効果とは断定できません。追加増額は保留し、計上確定後に販促、検索需要、同時期の他の変更を確認します。"
        "同じ曜日構成で比較期間を延ばし、再評価します。",
    ]


def report(data):
    try:
        return "\n".join(assess(data))
    except (ValueError, KeyError, TypeError) as exc:
        return f"判断保留。予算・対象期間・費用を確認してください（{exc}）。"


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--midmonth", action="store_true", help="月中の3対象の例")
    print(report(midmonth() if parser.parse_args().midmonth else sample()))
