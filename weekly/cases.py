"""週次レビューの入力条件を一つずつ変え、同じ処理で判定する。"""
from review import report, sample


def cases():
    yield "通常の週", sample(), "追加配信の余地と注文の質を確認"
    for title, key, value, follow in [
        (
            "月初の支出が多い",
            "spent_before_weeks",
            210000,
            "配分変更だけでは超過が残る。上限まで5万円、目標まで10万円の総額削減を検討",
        ),
        ("月初の支出が少ない", "spent_before_weeks", 50000, "目標まで6万円。低効率のまま増やさず、別の獲得手段を検討"),
        ("注文の照合前", "deduplicated", False, "同一注文が両方に入っていないか確認"),
        ("計測方法が変わった", "comparable", False, "変更日を特定し、同じ条件の期間を選び直す"),
    ]:
        d = sample()
        d[key] = value
        yield title, d, follow
    for title, key, follow in [
        ("購入の計上待ち", "pending", "反映後に同じ期間を再集計"),
        ("直近で回復中", "recovering", "直近の配信先と費用配分を照合"),
        ("接触頻度が上昇", "frequency_up", "同じ集計期間で素材別にリーチと反応を確認"),
    ]:
        d = sample()
        d["campaigns"][1][key] = True
        yield title, d, follow
    for title, orders, follow in [
        ("購入数が未取得", None, "取得項目と注文集計を確認"),
        ("購入がゼロ", 0, "日次の計測確認へ戻る"),
        ("購入が14件", 14, "設定変更の有無を確認し、期間を延ばして再評価"),
        ("購入が28件に回復", 28, "目標と同程度。次週も消化額と購入率を確認"),
    ]:
        d = sample()
        d["campaigns"][1]["now"]["orders"] = orders
        yield title, d, follow


def summary():
    lines = [
        "# 同じ案件で、条件が変わると判断はどう変わるか",
        "",
        "[通常の週](result.md)から毎回一つの入力だけを変更した架空例です。月初の費用は9月1〜9日の合計、購入数の変更は初回セットの今週分です。着地は案件全体の見込みです。",
        "",
        "|変更条件|月末着地|プログラムの判断|担当者の確認例|",
        "|---|---:|---|---|",
    ]
    for title, d, follow in cases():
        result = report(d).splitlines()
        forecast = (
            next(line for line in result if "**月末見込み" in line).split()[1].split("（")[0]
        )
        decision = next(
            line
            for line in result
            if line.startswith(("**方針", "【未確認】**判断保留", "【未確認】**施策判断"))
        )
        if "**判断保留" in decision:
            decision += "　" + result[result.index(decision) + 1].removeprefix("- ")
        if "**維持**" in "\n".join(result):
            decision += " 試験条件がそろうまでは維持。"
        owner = d["review_plan"]["owner"]
        lines.append(f"|{title}|{forecast}|{decision}|{owner}。{follow}|")
    lines += [
        "",
        "【確認手順】9月24日に運用担当が配信と計測を確認。各案の実行は予算責任者の承認後です。計測異常、または10月1日以降の計上確定時に期間CPAが変更前の5,000円を上回る場合は元の配分・配信状態を復元し、既消化額と残額を照合します。変更を保留した場合は未解決の条件を先に確認します。",
    ]
    lines += ["", "[条件の変更箇所](cases.py) ｜ [判断の実装](review.py) ｜ [前提と判定基準](README.md)"]
    return "\n".join(lines)


if __name__ == "__main__":
    print(summary())
