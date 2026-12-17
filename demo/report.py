"""架空の取得結果を読み、判断の根拠を Markdown で出力する。"""
import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import NamedTuple


class Campaign(NamedTuple):
    day: str
    name: str
    cost: Decimal
    clicks: int
    purchases: "Decimal | None"


def number(value):
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("数値を確認してください") from exc
    if not result.is_finite() or result < 0:
        raise ValueError("非負の有限値が必要です")
    return result


def normalize(row):
    if row["media"] == "google":
        day, name = row["segments"]["date"], row["campaign"]["name"]
        metrics = row["metrics"]
        cost = number(metrics["cost_micros"]) / 1_000_000
        clicks = number(metrics["clicks"])
        purchases = metrics.get("conversions")
    elif row["media"] == "meta":
        day, name = row["date_start"], row["campaign_name"]
        cost, clicks = number(row["spend"]), number(row["clicks"])
        values = [a.get("value") for a in (row.get("actions") or [])
                  if a["action_type"] == "purchase"]
        if len(values) > 1:
            raise ValueError("購入イベントの重複を確認してください")
        purchases = values[0] if values else None
    else:
        raise ValueError("対象外の媒体です")
    if clicks != int(clicks):
        raise ValueError("クリックは整数で指定してください")
    cv = None if purchases in (None, "") else number(purchases)
    return Campaign(day, name, cost, int(clicks), cv)


def yen(value):
    rounded = value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return f"{rounded:,}円"


def cpa(cost, purchases):
    return yen(cost / purchases) if purchases else "算出不可"


def review(item, confirmed=None):
    if item.purchases is None:
        return "取得項目・購入イベントの指定を確認"
    if item.purchases == 0 and item.cost > 0:
        return "計測と購入経路、計上の遅れを確認"
    if item.purchases == 0:
        return "配信予定と実績を確認"
    status="確定済み" if confirmed is True else "未確定" if confirmed is False else "確定状況不明"
    size="少数（仮基準5件未満）" if item.purchases<5 else "単日集計"
    return f"当日{item.purchases}件・{status}・{size}。原因は断定せず、目標や過去の実績との比較へ"


def report(rows):
    items = [normalize(row) for row in rows]
    if len({x.day for x in items}) != 1:
        raise ValueError("同じ対象日のデータが必要です")
    if len({x.name for x in items}) != len(items):
        raise ValueError("このデモではキャンペーン名を一意にしてください")
    lines = [
        "# 購入実績の確認",
        "",
        f"対象日　{items[0].day}　｜　架空データ・円建て",
        "",
        "| キャンペーン | 費用 | クリック | 購入 | CPA | 次の確認 |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for x,row in zip(items,rows):
        cv = "未取得" if x.purchases is None else str(x.purchases)
        lines.append(f"| {x.name} | {yen(x.cost)} | {x.clicks} | {cv} | "
                     f"{cpa(x.cost, x.purchases)} | {review(x,row.get('confirmed'))} |")
    known = [x for x in items if x.purchases is not None]
    lines += ["", f"総費用　{yen(sum(x.cost for x in items))}"]
    if len(known) < len(items):
        lines += ["", "**全体CPAは保留**　購入数を取得できていない対象があります。"]
    if known:
        cost = sum(x.cost for x in known)
        cv = sum(x.purchases for x in known)
        label = "全体" if len(known) == len(items) else "購入数を取得できた対象のみ"
        lines += ["", f"{label}（{len(known)}件）　費用 {yen(cost)} ／ 購入 {cv}件 ／ CPA {cpa(cost, cv)}"]
    return "\n".join(lines)


if __name__ == "__main__":
    data = Path(__file__).with_name("sample.json").read_text(encoding="utf-8")
    print(report(json.loads(data)))
