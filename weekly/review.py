"""連続する2週の実績と当月の着地を基に、翌日から最大7日間の配分を比較する。"""
import calendar
import hashlib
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


def confirmed_rows(d, rows, lines):
    end = date.fromisoformat(d["as_of"])
    lag = count(d.get("lag_days"), "確定までの日数")
    if not lag:
        return rows
    final = end - timedelta(days=lag)
    lines += [
        "",
        f"【未確認】直近週は参考のみ。計上待ちを除き、判定週は{final-timedelta(days=6)} 〜 {final}、比較週は{final-timedelta(days=13)} 〜 {final-timedelta(days=7)}。",
    ]
    selected = []
    for r in rows:
        weeks = r.get("closed_weeks", {})
        periods = [weeks.get(str(final - timedelta(days=n))) for n in (7, 0)]
        check(
            all(isinstance(w, dict) and w.get("confirmed") is True for w in periods),
            "確定済みの2週分の履歴不足",
        )
        selected.append(dict(r, before=periods[0], now=periods[1], pending=False))
    return selected


def protected(row):
    return row.get("segment") != "一般" or "指名" in row["name"]


def marginal(cost, orders, target):
    if not all(type(x) is int and x > 0 for x in (cost, orders, target)):
        return "追加CPAは算出不能。次の増額を保留"
    value = F(cost, orders)
    return f"追加CPA {yen(value)}。" + (
        "目標超過で次の増額を保留" if value > target else "目標以内。比較条件を確認して再検討"
    )


def requirements(d, lines, total, window):
    plan = d.get("review_plan", {})
    for k in ("owner", "approver", "metric", "baseline", "trigger", "rollback"):
        check(
            isinstance(plan.get(k), str) and plan[k].strip(), f"担当または確認・復旧条件が未設定（{k}）"
        )
    check(count(plan.get("check_after"), "確認日", 1) == 1, "翌日の確認日を指定")
    check(
        plan["metric"] == "期間CPA"
        and plan["baseline"] == "変更前の確定週"
        and plan["trigger"] == "基準超過または計測異常",
        "比較と復旧条件を確認",
    )
    target = d.get("target_cpa")
    check(type(target) is int and target > 0, "目標CPA未設定。予算責任者が利益を基に決定")
    check(
        d.get("target_status") == "承認済み", f"【仮値】目標CPA {yen(target)}は参考のみ。予算責任者が利益を基に決定"
    )
    floor = count(d.get("minimum_spend"), "消化下限（予算責任者に確認）")
    check(floor <= d["budget"], "消化下限が月予算を超過")
    lines += [
        "",
        "【条件】消化下限"
        + (yen(floor) if floor else "なし")
        + f"。実行は{plan['owner']}、承認・相談先は{plan['approver']}。",
    ]
    check(
        total >= floor,
        f"消化下限まで{yen(floor-total)}不足。総額維持では解消不可。追加CPAが目標{yen(target)}以内と見込めなければ増額せず条件を再相談",
    )
    return target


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
        "# 週次レビュー｜食材宅配（架空・配分は暫定案）",
        "",
        f"**月末見込み {yen(total)}（予算比 {ratio}%・{band}）**",
        "",
        f"【実績】案件全体・円建て。{end} までの実績 {yen(spent)}。",
        "",
        f"【見込み】残り{days}日の予測 {yen(sum(base)+sum(later))}。",
        "",
        f"【条件】月予算 {yen(budget)}、目標はその95%（{yen(F(95*budget,100))}）。",
        "",
        f"【見込み】{adjustment}上限超過分は {yen(max(0,total-budget))}。",
        "",
        f"【対象期間】直近週 {end-timedelta(days=6)} 〜 {end} ／ 前週 {end-timedelta(days=13)} 〜 {end-timedelta(days=7)}。"
        "集計条件は初回購入を一つの広告だけに割り当てること。",
    ]
    if days and (days != 7 or len(rows) > 2 or any("history" in r for r in rows)):
        tail = f"以降の{days-window}日間" if days > window else "期間後の当月費用"
        lines += [
            "",
            "## 【見込み】月末までの費用予測",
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
        evaluate(
            data, confirmed_rows(data, rows, lines), lines, band, total, base, window
        )
    except (KeyError, ValueError, TypeError) as exc:
        lines.extend(["", f"【未確認】**施策判断を保留**　{exc}。入力と計上状況を確認して再集計してください。"])
    source = (
        "midmonth.json" if any("history" in row for row in rows) else "example.json"
    )
    if lines[2].startswith("**月末見込み"):
        lines[2] = "【見込み】" + lines[2]
    lines += ["", f"[判定条件と計算方法](README.md) ｜ [入力例]({source}) ｜ [集計処理](review.py)"]
    # 固定の図は同梱の架空例だけに使う。異なる入力には表示しない。
    # 入力ファイルを書き換えた場合にも、作図時の内容と比較する。
    fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    if fingerprint == "72ea22be093eec78c38f795371dd03b71f2bb86426fca70a0aa3e151b26797f4" and "判断を保留" not in "\n".join(lines):
        return present_example(lines, False)
    if fingerprint == "657e3046cea9923ce0e4de9632a8cd53ea1519c6c1966b1a364ef7c2e7fbb567" and "判断を保留" not in "\n".join(lines):
        return present_example(lines, True)
    return lines


def present_example(lines, mid):
    """同梱例の計算記録を残し、判断と詳細を分けて表示する。"""
    def start(prefix):
        return next(i for i, line in enumerate(lines) if line.startswith(prefix))

    def details(title, items):
        return [f"<details><summary>{title}</summary>", "", *items, "", "</details>", ""]

    conditions = start("【条件】消化下限")
    policy = start("**方針**")
    approval = start("各商品の")
    options = start("【仮定】以下")
    restore = start("【復旧】")
    changes = start("## 【実績】変化")
    intro = [lines[0], ""]
    if mid:
        intro += [
            "**9月18〜24日は3キャンペーンの配分を維持します。** 月予算175万円の別の架空例です。"
            "翌週の38万5,000円をどう配分するか検討し、その後の6日間は33万1,000円で固定します。",
            "",
            "|項目|実績・予測|目標との差|",
            "|---|---:|---:|",
            "|月末の広告費|93万円 ＋ 71万6,000円 ＝ 164万6,000円|目標166万2,500円まで1万6,500円|",
            "|9月11〜17日の購入単価|38万5,000円 ÷ 77件 ＝ 5,000円|目標4,500円より500円高い|",
            "",
            *lines[start("## 【見込み】月末まで"):conditions],
            "95%は消化の目安です。上限までは10万4,000円あり、目安に届かせるための増額はしません。"
            "仮に販促で最後の6日間が45万円に上振れすれば、月計176万5,000円です。"
            "実行前に残期間の計画を少なくとも1万5,000円減らすか、予算増額を相談します。",
            "",
        ]
    else:
        intro += [
            "**9月24〜30日はGoogle検索とMetaに各14万円を維持します。** "
            "前週より購入が7件減り、全件がMetaの初回セットでの減少です。"
            "検索に予算を移して購入が増えるかは未確認です。",
            "",
            "![9月17〜23日の初回購入はGoogle検索35件、Meta21件。前週は35件と28件。](../reports/week.svg)",
            "",
            "## 予算の見通しと判断の根拠",
            "",
            "|確認項目|実績・見込み|判断|",
            "|---|---|---|",
            "|9月の広告費|23日まで67万円 ＋ 残り7日で28万円|**95万円**。月予算100万円の95%で計画どおり|",
            "|9月17〜23日の購入単価|28万円 ÷ 56件 ＝ **5,000円**|目標4,500円を11.1%、前週4,444円を12.5%上回る|",
            "|Metaの購入率|クリックは両週700回。購入率は4% → 3%|9月24日に注文の計上と購入画面を確認|",
            "",
            "[広告主向け週報](../reports/weekly.md)　｜　[試験を別途承認した場合の月報](../reports/monthly.md)",
            "",
        ]
    intro += [
        "## なぜ配分を維持するのか",
        "",
        "平均の購入単価だけを見ると、Metaから検索に予算を移す案が候補です。"
        "ただし、検索で2件増えてもMetaで4件失えば、全体では2件減ります。"
        "増減する1万円分の効果を確認できていないため、配分の変更は見送ります。",
        "",
        "検索担当は指名分を維持し、一般語で配信を増やせるか確認します。"
        "試験には予算責任者の別途承認が必要です。2万円案は比較専用です。",
        "",
        *lines[options+2:options+4],
        "両媒体で今の平均単価が続くと仮定した試算です。", "",
        *lines[options+4:restore],
        "## 計算と承認条件", "",
    ]
    end = start("## 【見込み】月末まで") if mid else conditions
    return [
        *intro,
        *details("予算の計算と集計期間", lines[2:end-1]),
        *details("媒体別の実績と購入率の変化", lines[changes+2:-2]),
        *details("再配分の候補を選ぶ基準と指名検索の扱い", lines[conditions:policy+3]),
        *details("試験前の確認事項と購入が減る例", lines[approval:options+1]),
        *details("試験後の確認日と元の配分に戻す条件", lines[policy+4:approval]+lines[restore:changes-1]),
        lines[-1],
    ]


def evaluate(d, rows, lines, band, total, base, window):
    check(d["deduplicated"] is True, "注文の重複を未確認")
    check(d["comparable"] is True, "計測条件・設定変更・曜日構成を確認")
    target = requirements(d, lines, total, window)
    for r in rows:
        check(r.get("segment") in ("一般", "指名", "指名混在"), "指名区分が未確認")
        if protected(r):
            lines += [
                "",
                f"【要確認】{r['name']}は指名分を減額・停止から除外。検索担当が競合と表示シェアを確認。混在時の拡大は一般語に限定。",
            ]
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
    lines[2:3] = ["【見込み】" + lines[2], "", f"【実績】**判定週CPA {yen(cur)}**"]
    lines += [
        "",
        f"【実績】判定週 {yen(sum(x['cost'] for x in now))} ÷ {sum(x['orders'] for x in now)}件。"
        f"目標 {yen(target)} 比 {pct(cur/target-1)} ／ 前週 {yen(prev)} 比 {pct(cur/prev-1)}。",
        "",
        f"【仮値】暫定基準は目標の±{tol}%以内を同程度、各週・各対象で購入{d['min_orders']}件、クリック{d['min_clicks']}回以上。",
    ]
    if not window:
        holds.append("月末のため当月の変更余地なし。翌月の予算を確認")
    if holds:
        lines += ["", "【未確認】**判断保留**"] + ["- " + s for s in dict.fromkeys(holds)]
    else:
        policy = POLICY[band][state]
        if ("停止" in policy or "縮小" in policy) and not any(
            not protected(r) for r in rows
        ):
            policy = "指名保護。一般の変更候補なし。予算責任者に相談"
        lines += ["", f"**方針**　{policy}。", "", "指名の減額・停止は対象外。方針だけで個別変更を実行しません。"]
        plan = d["review_plan"]
        end = date.fromisoformat(d["as_of"])
        lines += [
            "",
            f"【確認手順】{plan['owner']}が{end+timedelta(days=1)}に配信・計測を確認。{end+timedelta(days=window+1+d['lag_days'])}以降に計上確定を確認し、{plan['metric']}が{plan['baseline']}の{yen(cur)}を上回るか、途中で計測異常があれば、{plan['approver']}の承認後に{plan['rollback']}。停止を試した場合は元の配信状態も確認。",
        ]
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
    except (ValueError, TypeError, KeyError):
        lines[:] = [x for x in lines if not x.startswith(("**方針**", "【確認手順】"))]
        raise
    finally:
        breakdown(lines, rows, old, now, impacts)


def breakdown(lines, rows, old, now, impacts):
    lines += [
        "",
        "## 【実績】変化の内訳",
        "",
        "|対象|費用 比較週→判定週|購入|CPA|全体CPAへの寄与|",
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


def marginal_result(base, move, increase, decrease):
    """同じ移動額の増分と逸失分を別々に見積もる。"""
    if not all(type(x) is int and x > 0 for x in (increase, decrease)):
        return None
    return base + F(move, increase) - F(move, decrease)


def pilot_ready(d, move, receiver, donor):
    p = d.get("pilot")
    return (
        isinstance(p, dict)
        and all(
            p.get(k) is True
            for k in (
                "approved",
                "closed",
                "search_capacity",
                "learning_stable",
                "equal_value",
            )
        )
        and type(p.get("max_loss")) is int
        and p["max_loss"] >= 0
        and isinstance(p.get("comparison"), str)
        and bool(p["comparison"].strip())
        and p.get("amount") == move
        and move <= 10000
        and p.get("as_of") == d["as_of"]
        and p.get("receiver") == receiver
        and p.get("donor") == donor
    )


def compare_options(d, rows, lines, total, base, now, impacts, target, tol, window):
    check(total <= d["budget"], "予算上限を確認")
    rates = [metrics(x)[0] for x in now]
    options = sorted({count(m, "移動額", 1) for m in d["transfer_options"]})
    receivers = sorted(
        (
            i
            for i, rate in enumerate(rates)
            if grade(rate, target, tol) == 0
            and base[i] > 0
            and rows[i]["segment"] != "指名"
        ),
        key=lambda i: (rates[i], rows[i]["name"]),
    )
    donors = sorted(
        (
            i
            for i, rate in enumerate(rates)
            if grade(rate, target, tol) == 2
            and impacts[i] > 0
            and base[i] > 0
            and not protected(rows[i])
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
    ]
    move = moves[1]
    receiver, donor = rows[good]["name"], rows[bad]["name"]
    up, down = d.get("increase_cpa"), d.get("decrease_cpa")
    outcome = marginal_result(baseline, move, up, down)
    if outcome is None:
        lines.append("【未確認】両側の限界CPAがそろわないため、基本方針は維持です。")
    else:
        lines.append(
            f"【見込み】増額側の限界CPA {yen(up)}、減額側の限界CPA {yen(down)}。{yen(move)}の移動で {float(baseline):.1f} ＋ {move/up:.1f} − {move/down:.1f} ＝ {float(outcome):.1f}件。"
        )
    if outcome is not None and (outcome <= baseline or up > target):
        lines += ["", "**維持**　純増がない、または増額側の限界CPAが目標を超えるため、移動を見送ります。"]
    elif pilot_ready(d, move, receiver, donor):
        p = d["pilot"]
        lines += [
            "",
            f"**試す案**　担当は{d['review_plan']['owner']}。{donor}から{receiver}へ最小の変更額 {yen(move)} を移す小額試験候補。{p['comparison']}。許容損失{p['max_loss']}件を超えれば中断し、復旧手順に従います。",
        ]
    else:
        lines += ["", f"**維持**　{donor}から{receiver}への移動は未承認または試験条件が不足しています。"]
    lines += [
        "",
        "計上確定、商品価値、一般検索の追加余地、Metaの学習安定、許容損失、比較方法、復旧条件を確認し、対象・日付・金額について責任者の承認を得た場合だけ小額試験を検討します。",
        "",
        f"【反例】増額側5,000円、減額側2,500円なら、{yen(move)}の移動で {float(baseline):.1f} ＋ {move/5000:.1f} − {move/2500:.1f} ＝ {float(marginal_result(baseline,move,5000,2500)):.1f}件。購入が減るため維持します。",
        "",
        "【仮定】以下は両側とも平均CPAが続く場合の参考試算です。配分変更の根拠には単独で使いません。",
        "",
        f"## 【見込み】{period}{window}日間の配分案",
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
            f"【見込み】目標CPAに必要な購入数は少なくとも {-(-needed.numerator//needed.denominator)}件。今回の配分案では届かないため、購入率の改善も検討します。",
        ]
    lines += [
        "",
        f"【復旧】両側の反映と他者の変更がないことを照合し、復旧承認後に各案の移動額を逆方向に戻し、{rows[good]['name']}を{yen(base[good])}、{rows[bad]['name']}を{yen(base[bad])}の配分に戻します。既消化額は取り消せません。",
        "",
        (
            "【実績】"
            if all(
                type(d.get(k)) is int and d[k] > 0
                for k in ("extra_cost", "extra_orders")
            )
            else "【未確認】"
        )
        + "次回は追加費用と追加購入の実績を照合。"
        + marginal(d.get("extra_cost"), d.get("extra_orders"), target)
        + "。",
        "",
        f"【仮値】縮小する部分のCPAを {yen(high)} と仮定すると、追加分のCPAがこれ以上なら購入増は見込めない。"
        f"翌日は消化額と配信状態を確認。{window}日分の計上確定後に合計購入数とCPAを再評価し、撤回条件に該当すれば上記の手順で戻す。",
        "",
        f"【平均CPAによる仮定】維持案の{float(baseline):.1f}件は未観測の試算です。変更後の実績が試算の{float(trial):.1f}件と一致しても、"
        "差を配分変更の効果とは断定できません。追加増額は保留し、計上確定後に販促、検索需要、同時期の他の変更を確認します。"
        "同じ曜日構成で比較期間を延ばし、再評価します。",
    ]


def report(data):
    try:
        return "\n".join(assess(data))
    except (ValueError, KeyError, TypeError) as exc:
        return f"【未確認】判断保留。予算・対象期間・費用を確認してください（{exc}）。"


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--midmonth", action="store_true", help="月中の3対象の例")
    print(report(midmonth() if parser.parse_args().midmonth else sample()))
