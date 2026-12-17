"""架空の承認記録・照会結果を比較するだけのデモ。"""
from copy import deepcopy


def approval():
    return {
        "run": "trial-A",
        "targets": {
            "search-A": {"before": 140000, "delta": 10000, "revision": "s1"},
            "social-B": {"before": 140000, "delta": -10000, "revision": "m1"},
        },
    }


def snapshot(plan):
    return {
        key: {"amount": row["before"], "revision": row["revision"]}
        for key, row in plan["targets"].items()
    }


def decide(plan, current, used, receipt=None, restore=None):
    """used は着手済み識別子。復旧候補は元処理の成功記録と現在値が一致する場合のみ。"""
    stop = "停止。再送・復旧を保留し、両媒体を照会して再承認"
    if plan != approval() or not isinstance(used, set):
        return stop
    before = snapshot(plan)
    run = plan["run"]
    if receipt is None:
        if run in used or current != before or restore is not None:
            return stop
        return "事前照合一致。条件付き更新の可否を人が確認（未実行）"
    if run not in used or not isinstance(receipt, dict) or set(receipt) != set(before):
        return stop
    expected = deepcopy(before)
    changed = []
    for key, row in plan["targets"].items():
        item = receipt[key]
        if (
            not isinstance(item, dict)
            or item.get("run") != run
            or item.get("id") != key
        ):
            return stop
        if item.get("status") == "unchanged":
            if item.get("observed") != before[key]:
                return stop
            continue
        after = item.get("observed")
        if (
            item.get("status") != "success"
            or not isinstance(after, dict)
            or after.get("amount") != row["before"] + row["delta"]
            or not isinstance(after.get("revision"), str)
            or not after["revision"]
            or after["revision"] == row["revision"]
        ):
            return stop
        expected[key] = after
        changed.append(key)
    if current != expected:
        return stop
    if len(changed) == len(before):
        return "両方の反映を確認。再送不要"
    if not changed:
        return "両方とも未変更。再送せず再承認"
    key = changed[0]
    if restore != {
        "run": run,
        "id": key,
        "expected": expected[key],
        "to": before[key]["amount"],
        "approved": True,
    }:
        return "部分成功。再送停止、復旧にも別途承認が必要"
    return f"復旧候補は {key} のみ。{expected[key]['amount']:,}円から{before[key]['amount']:,}円へ。残額と更新条件を再確認（未実行）"


def partial():
    plan = approval()
    now = snapshot(plan)
    now["search-A"] = {"amount": 150000, "revision": "s2"}
    receipt = {
        k: {
            "run": "trial-A",
            "id": k,
            "status": "success" if k == "search-A" else "unchanged",
            "observed": deepcopy(v),
        }
        for k, v in now.items()
    }
    restore = {
        "run": "trial-A",
        "id": "search-A",
        "expected": deepcopy(now["search-A"]),
        "to": 140000,
        "approved": True,
    }
    return plan, now, {"trial-A"}, receipt, restore


def report():
    plan, now, used, receipt, restore = partial()
    before = snapshot(plan)
    conflict = deepcopy(before)
    conflict["search-A"].update(amount=155000, revision="s3")
    unknown = deepcopy(receipt)
    unknown["social-B"]["status"] = "unknown"
    cases = [
        ("実行前に両方一致", decide(plan, before, set())),
        ("承認後に別担当が検索を変更", decide(plan, conflict, set())),
        ("同じ実行番号を再利用", decide(plan, before, used)),
        ("片方の応答が不明", decide(plan, now, used, unknown)),
        ("検索だけ反映、復旧未承認", decide(plan, now, used, receipt)),
        ("復旧承認後に検索が再変更", decide(plan, conflict, used, receipt, restore)),
        ("復旧承認と直前の再照会が一致", decide(plan, now, used, receipt, restore)),
    ]
    lines = [
        "# 承認後に別の担当者が設定を変えたら",
        "",
        "架空の週次配分の照合例です。媒体への書き込みや照会は行いません。業務での実装実績とは区別しています。",
        "",
        "承認記録 trial-A は、検索 search-A を14万円から15万円へ、初回セット social-B を14万円から13万円へ変更する想定です。番号・対象・金額・差分と更新版を照合します。",
        "",
        "|状況|判定|",
        "|---|---|",
    ]
    lines.extend(f"|{label}|{value}|" for label, value in cases)
    lines += [
        "",
        "運用担当は両媒体の状態と実行記録を確認します。応答がないことを失敗の証拠にしません。同額に戻っていても更新版が異なれば停止します。復旧前に責任者が戻す対象と金額を再承認し、既消化額と残額を確認します。",
        "",
        "照合後にも競合は起こり得ます。更新時にも前提が一致することを媒体側で保証できなければ自動変更しない設計です。例の更新版と実行番号は架空の値で、実際の媒体の機能や永続的な重複防止を保証しません。",
        "",
        "[照合処理](check.py) ｜ [反例テスト](test_check.py) ｜ [連携設計](../docs/integration.md)",
        "",
        "リポジトリのルートで python3 approval/check.py と python3 approval/test_check.py を実行できます。",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
