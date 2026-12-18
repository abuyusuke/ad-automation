"""食材宅配の架空例。日次から四半期までの判断を時点別に再現する。"""
import hashlib
import json
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ACTIONS = {
    "計上待ち": "集計担当が注文の反映を待ち、元の日付の件数を置き換える",
    "計測異常": "計測担当が注文台帳と購入イベントを照合し、重複・欠落を解消する",
    "設定変更": "運用担当が変更履歴を確認し、変更前後を分けて同条件の7日間を取り直す",
}


def read(name="input.json"):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def valid(pair):
    return (
        isinstance(pair, list)
        and len(pair) == 2
        and all(type(x) is int and x >= 0 for x in pair)
    )


def add(*pairs):
    return [sum(values) for values in zip(*pairs)]


def summary(pair):
    cost, orders = pair
    cpa = f"{(2*cost+orders)//(2*orders):,}円" if orders else "算出不可"
    return f"{cost:,}円|{orders}件|{cpa}"


def daily(days):
    dates = [(date(2026, 9, 17) + timedelta(days=i)).isoformat() for i in range(7)]
    if len(days) != 7 or sorted(str(r.get("date")) for r in days) != dates:
        return ["集計担当が対象日の欠損・重複を確認する"]
    issues = []
    for row in days:
        status = row.get("status")
        if status != "確定":
            issues.append(
                f"{row['date']} {status}。" + ACTIONS.get(status, "集計担当が確定状況を確認する")
            )
        if not all(valid(row.get(k)) for k in ("search", "social")):
            issues.append(f"{row['date']} 未取得。集計担当が元の費用・注文を再取得する")
    return issues


def exclusion(d):
    query = "食材宅配 求人"
    existing, active = d.get("negatives"), d.get("active_keywords")
    prefix = f"検索担当が9月24日に確認する除外候補は完全一致 [{query}]。"
    if not all(
        isinstance(x, list) and all(isinstance(k, str) and k.strip() for k in x)
        for x in (existing, active)
    ):
        return prefix + "登録一覧なし・不明のため保留。"
    normalize = lambda s: " ".join(s.split()).strip("[]")
    if query in map(normalize, existing):
        return prefix + "既存の除外語と重複。追加不要。"
    if (
        query in map(normalize, active)
        or type(d.get("query_orders")) is not int
        or d["query_orders"] != 0
    ):
        return prefix + "配信キーワードとの競合、購入実績または成果不明のため保留。"
    return (
        prefix
        + "登録語との完全一致の重複なし。求人目的かを確認し、「求人」単独の除外は避けます。購入語句への影響があれば追加を見送り、登録後なら当該除外だけを解除します。"
    )


def trial_status(pairs):
    if (
        not isinstance(pairs, list)
        or len(pairs) != 2
        or not all(valid(p) for p in pairs)
    ):
        return "比較内訳が未確認。採否を保留。"
    bounds = " ／ ".join(f"確定{n}件・未確定{m}件（{n}〜{n+m}件）" for n, m in pairs)
    return f"【参考】別の広告文テストの例（集計外）。{bounds}。未確定注文が全て無効または全て有効な場合の幅です。件数差だけで採否を決めず、各案の試行上限は6万円。運用担当が10月12日に計上と同条件の費用を確認し、CPAが4,500円を超えるか計測異常があれば試験を中断し元の広告文へ戻します。"


def spend_table(d, days, early, late, month):
    a, b = d.get("early_costs"), d.get("late_costs")
    if (
        not isinstance(a, list)
        or not isinstance(b, list)
        or len(a) != 16
        or len(b) != 7
        or not all(valid(x) for x in a + b)
    ):
        return None
    if sum(add(*a)) != early[0] or sum(add(*b)) != late[0]:
        return None
    middle = [[r["search"][0], r["social"][0]] for r in days]
    x, y = add(*(a + middle + b))
    if x + y != month[0]:
        return None
    return f"【実績】9月1〜30日の費用内訳（同一案件）　定期便 {x:,}円 ／ 初回セット {y:,}円 ／ 合計 {x+y:,}円。週次の配分案は7日分の予測なので月計には加えません。"


def report(d):
    lines = [
        "# 食材宅配の運用記録｜2026年7〜9月（架空）",
        "",
        "9月23日に翌週の配分を検討し、10月に結果を見直す例です。各時点で確認できた情報だけを使います。月次・四半期の手順は提案段階です。",
        "",
        "[保留時の例](exceptions.md) ｜ [判断の根拠と再現手順](README.md)",
        "",
        "## 9月23日　日次から週次へ",
        "",
    ]
    days = sorted(d.get("days") or [], key=lambda r: str(r.get("date")))
    issues = daily(days)
    if issues:
        return "\n".join(
            lines
            + ["**週次の変更・9月と四半期の評価を保留**", ""]
            + ["- " + x for x in issues]
            + ["", "9月24日に再確認。解消まで配分は維持し、未確定日をゼロ扱いしたり除外して比較したりしません。"]
        )
    search, social = [add(*(r[k] for r in days)) for k in ("search", "social")]
    week = add(search, social)
    lines += [
        f"9月23日の実績は検索とMetaの合計で {summary(add(days[-1]['search'],days[-1]['social'])).replace('|',' ／ ')}（費用・初回購入・CPA）。単日で配分を変えず、週次へ引き渡します。",
        "",
        "7日分の費用と初回購入が確定。注文は重複なく一つの広告に割り当てた想定です。",
        "",
        "|9月17〜23日|費用|購入|CPA|",
        "|---|---:|---:|---:|",
        f"|検索・定期便|{summary(search)}|",
        f"|Meta・初回セット|{summary(social)}|",
        f"|合計|{summary(week)}|",
        "",
    ]
    config = read("../weekly/example.json")
    rows = config["campaigns"]
    if config["as_of"] != days[-1]["date"] or any(
        pair != [r["now"]["cost"], r["now"]["orders"]]
        for pair, r in zip((search, social), rows)
    ):
        return "\n".join(
            lines
            + ["**週次の変更・月次と四半期の評価を保留**　週次入力と不一致。集計担当が9月24日に再計上分を照合し、週次入力と提案を更新します。"]
        )
    brand = d.get("brand_subset")
    if not valid(brand) or any(a > b for a, b in zip(brand, search)):
        return "\n".join(lines + ["判断保留。検索担当が9月24日に指名検索の内訳を確認します。"])
    import sys

    root = str(HERE.parent)
    if root not in sys.path:
        sys.path.insert(0, root)
    from weekly.review import report as weekly_report

    config["pilot"] = d.get("pilot") if d.get("approved") is True else None
    proposed = weekly_report(config)
    if "試す案" not in proposed or "初回セットからGoogle 検索・定期便へ最小の変更額 10,000円" not in proposed:
        return "\n".join(lines + ["未承認または週次の条件が変わったため、この配分例を保留。週次レポートを確認してください。"])
    lines += [
        "### 検索担当が確認すること",
        "",
        f"指名検索は定期便の内数で、費用・購入・CPAは {summary(brand).replace('|',' ／ ')}。合計には加えません。CPA差だけで削らず、9月24日に競合の出稿状況、自然検索への代替、指名の取りこぼしを確認します。",
        "",
        "#### 広告文案と除外候補", "",
        "「食材宅配 土曜日 指定」は配送日を選びたい意図と仮定。"
        + (
            "対象地域の案内と申込画面で土曜指定を確認済みという設定で、広告文案は「土曜日に受け取れる食材宅配」。"
            if d.get("page_confirms_saturday") is True
            else "配送条件の裏付けがないため広告文案は保留。"
        )
        + "「食材宅配 求人」は採用目的の可能性があるため、購入につながる語句を巻き込まないか検索担当が確認してから除外候補にします。配分テスト中はどちらも変更しません。",
        "",
        exclusion(d),
        "",
        "### 9月24〜30日の配分案（試験を別途承認した場合）",
        "",
        "【条件】通常の週次例は維持です。ここでは計上確定、一般検索の余地、Metaの学習安定、復旧手順を確認し、試験を承認した別の経過を示します。"
        + config["pilot"]["comparison"]
        + f"。許容損失は{config['pilot']['max_loss']}件。超えたら中断します。",
        "",
        "商品別の粗利・継続率を確認し、初回購入の価値が同じと扱える場合に限ります。[週次の3案](../weekly/result.md)のうち、運用担当が検索の追加需要と計測を確認し、責任者の承認後に初回セットから定期便へ1万円を移す案です。指名分は維持し、検索の追加分は一般語に限定します。媒体別平均を使った試算と一般語の追加獲得単価は異なり得ます。",
        "",
        "#### 試験の中断と復旧", "",
        "**戻し方**　9月25日に運用担当が消化と計測を確認。計測異常や予算超過の見込みがあれば試験を中断し、両側の反映と他者の変更がないことを確認し、責任者の復旧承認後に変更前の予算設定に戻します。週の配分は定期便15万円から14万円、初回セット13万円から14万円へ戻す想定です。既消化額は取り消せないため、残額を再計算して上限と配信状態を照合します。",
        "",
    ]
    if d.get("approved") is not True:
        return "\n".join(lines + ["未承認のため変更を保留。変更後の実績を使った評価には進みません。"])
    lines += ["## 10月5日　9月の振り返りと10月方針（提案）", ""]
    early, late = d.get("september_1_16"), d.get("september_24_30")
    if d.get("september_closed") is not True or not all(map(valid, (early, late))):
        return "\n".join(
            lines + ["9月が未確定のため月次・四半期の評価を保留。集計担当が10月6日に未反映分を確認し、該当期間を差し替えて再集計します。"]
        )
    month = add(early, week, late)
    amounts = spend_table(d, days, early, late, month)
    if not amounts:
        return "\n".join(lines + ["月次配分の欠損または金額差。集計担当が10月6日に日別費用を照合するまで評価を保留。"])
    month[0] = sum(sum(x) for x in d["early_costs"] + d["late_costs"]) + week[0]
    lines += [
        "|9月|費用|購入|CPA|",
        "|---|---:|---:|---:|",
        f"|1〜16日|{summary(early)}|",
        f"|17〜23日|{summary(week)}|",
        f"|24〜30日|{summary(late)}|",
        f"|月計|{summary(month)}|",
        "",
        amounts,
        "",
        "<details><summary>別の広告文テストで未確定の注文を扱う例（月計の対象外）</summary>", "",
        trial_status(d.get("trial")), "", "</details>", "",
        "### 配分試験の評価", "",
        "許容損失を超えたかは判定できません。この例には比較群の結果を収録していません。実際の試験では開始前に両群の注文を照合し、途中で計測が途絶えたら試験を中断します。再開には復旧の確認と予算責任者の承認が必要です。",
        "",
        f"承認後の週は{late[1]}件。維持した場合の56件は未観測の試算で、差を変更の効果とは断定できません。月間目標CPA 4,500円に対し、"
        + ("未達です。" if not month[1] or month[0] > 4500 * month[1] else "目標以内です。")
        + "10月は追加増額を保留。運用担当が10月12日に計上確定、販促、検索需要、他の変更を確認し、同じ曜日構成で比較期間を延ばします。延長するのは観察期間だけです。",
        "",
        '<a name="quarter-results"></a>', "",
        "## 10月6日　7〜9月の評価と次の四半期（提案）",
        "",
    ]
    prior = [d.get("july"), d.get("august")]
    if d.get("prior_months_closed") is not True or not all(map(valid, prior)):
        return "\n".join(
            lines + ["四半期の評価を保留。集計担当が10月7日に不足月を照合します。確定した月だけで四半期全体の効率を評価しません。"]
        )
    quarter = add(*prior, month)
    lines += [
        "|月|費用|購入|CPA|",
        "|---|---:|---:|---:|",
        f"|7月|{summary(prior[0])}|",
        f"|8月|{summary(prior[1])}|",
        f"|9月|{summary(month)}|",
        f"|四半期|{summary(quarter)}|",
        "",
        "月ごとのCPAを平均せず、全費用を全購入数で割ります。9月末の1週間だけの変更から四半期の差は説明できません。責任者は10月13日に季節性・販促と商品別粗利、在庫と配送枠の余力を確認。次期の恒久的な増額は見送り、計測と配分が安定した後に、同じ配分で配送曜日を訴求する広告文だけを比較する案です。追加予算は0円。購入率や採算が悪化した場合は運用担当が試験を止め、元の広告文と配信状態を確認します。",
    ]
    # 入力ファイルを書き換えた場合にも、作図時の内容と比較する。
    fingerprint = hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()
    if fingerprint == "97937556c40c28aff51f295d413c33b04cdc40ce036d23056aa9a40dc1ed837b":
        # 期間の異なるデータや未確定の例に固定の月報を添付しない。
        pos = lines.index("|9月|費用|購入|CPA|")
        lines[pos:pos] = [
            "**9月は95万円で200件を獲得。** 8月と購入数は同じで、費用は1万円下がりました。10月は追加の増額を見送ります。",
            "",
            "![月別購入単価は7月4,286円、8月4,800円、9月4,750円。9月目標は4,500円。](../reports/month.svg)",
            "",
            "[広告主向け月報](../reports/monthly.md)　｜　[試験前の週報](../reports/weekly.md)",
            "",
        ]
    return "\n".join(lines)


def exceptions():
    lines = ["# 日次の異常が残った場合（架空）", "", "|9月23日の状態|9月24日の確認と判断|", "|---|---|"]
    for status in ACTIONS:
        d = read()
        d["days"][-1]["status"] = status
        issue = daily(d["days"])[0].split("。", 1)[1]
        lines.append(f"|{status}|週次の変更と月次・四半期の評価を保留。{issue}|")
    return "\n".join(lines + ["", "[確定した場合の記録](result.md) ｜ [実行手順](README.md)"])


if __name__ == "__main__":
    import sys

    print(exceptions() if "--exceptions" in sys.argv else report(read()))
