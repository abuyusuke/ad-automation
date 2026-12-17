"""手動集計した架空CSVの照合と調査先の選択。"""
import csv
from datetime import date
from pathlib import Path


def sample():
    with Path(__file__).with_name("metrics.csv").open(
        encoding="utf-8", newline=""
    ) as f:
        return list(csv.DictReader(f))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def num(row, key):
    v = row.get(key)
    require(isinstance(v, str) and v.isascii() and v.isdigit(), key + "が未取得または不正")
    return int(v)


def evaluate(rows):
    data = {r["source"]: r for r in rows}
    require(len(rows) == 3 and set(data) == {"ads", "ga4", "clarity"}, "集計元の重複・欠損")
    a, g, c = [data[k] for k in ("ads", "ga4", "clarity")]
    for field in ("start", "end", "scope", "timezone"):
        require(
            a.get(field) and all(r.get(field) == a[field] for r in rows),
            "期間・対象・時間帯が不一致",
        )
    require(a["scope"] == "search_mobile" and a["timezone"] == "JST", "対象範囲が未対応")
    require(date.fromisoformat(a["start"]) <= date.fromisoformat(a["end"]), "日付が逆転")
    require(all(r.get("closed") == "yes" for r in rows), "未確定の期間あり")
    require(
        all(
            r.get("definition") == "first_purchase" and r.get("unit") == "order"
            for r in (a, g)
        ),
        "成果地点または集計単位が不一致",
    )
    require(
        c.get("definition") == "detail_page" and c.get("unit") == "session",
        "対象ページ・単位が不一致",
    )
    require(
        all(
            r.get("date_basis") == "purchase_date"
            and r.get("credit_window") == "click_7d"
            for r in (a, g)
        ),
        "日付基準・計測期間を確認",
    )
    ads, ga = num(a, "purchases"), num(g, "purchases")
    intro = f"{a['start']} 〜 {a['end']}（日本時間）｜検索広告・スマートフォン。媒体の初回購入 {ads}件、GA4の初回購入キーイベントに対応する注文 {ga}件。"
    if not ads or not ga or abs(ads - ga) > 2:
        return (
            intro + "\n\n**LPの評価を保留**　計測担当が注文重複、イベント発火、貢献の割り当てと計上日の違いを照合。再集計後に再判定します。"
        )
    landing, details, checkout = [num(g, k) for k in ("landing", "details", "checkout")]
    visits, dead = [num(c, k) for k in ("detail_visits", "dead_click_visits")]
    require(landing >= details >= checkout >= 0 and details > 0, "GA4の段階別件数を確認")
    require(visits > 0 and 0 <= dead <= visits, "Clarityの集計範囲を確認")
    first = (landing - details) / landing
    second = (details - checkout) / details
    if second > first:
        action = "商品詳細ページの配送条件の見出しと申込ボタンの周辺を、運用担当が手元のクリックマップで確認。"
        if dead:
            action += "反応しない箇所に操作が集中しているか、端末上でボタンが動作するかを調べます。"
    elif first > second:
        action = "入口ページの商品一覧への導線を優先。詳細ページの集計では判断できないため入口側の資料を確認します。"
    else:
        action = "離脱率が同じなので優先順位は保留。各段階の件数と流入の違いを確認します。"
    return (
        intro
        + f"""

**差は{abs(ads-ga)}件。調査先を絞ります。** 購入日基準・クリック後7日以内にそろえた想定です。注文の一致は未確認です。差が2件以内なら調査へ進む仮設定です。

|GA4の順序付きセッション|開始|次へ進んだ数|離脱率|
|---|---:|---:|---:|
|入口 → 商品詳細|{landing}|{details}|{first:.1%}|
|商品詳細 → 申込開始|{details}|{checkout}|{second:.1%}|

Clarity側の手動集計では商品詳細を見た{visits}セッション中、反応のないクリックを含むのは{dead}セッション（{dead/visits:.1%}）。GA4とは母集団が異なり、同じ利用者かは分かりません。

**次の確認**　{action}

離脱の原因やクリック位置は集計値だけでは確定できません。ページ変更は行いません。"""
    )


def report(rows):
    try:
        return evaluate(rows)
    except (KeyError, TypeError, ValueError) as exc:
        return f"**判定保留**　{exc}。集計担当が抽出条件と確定状況を確認します。"


def examples():
    rows = sample()
    mismatch = sample()
    mismatch[1]["purchases"] = "22"
    return (
        "# 購入計測とページ調査｜架空の手動集計CSV\n\n## 計測差が小さい場合\n\n"
        + report(rows)
        + "\n\n## 同じ期間でGA4の注文が22件なら\n\n"
        + report(mismatch)
        + "\n\n[前提と実行手順](README.md) ｜ [入力](metrics.csv) ｜ [処理](measurement.py)"
    )


if __name__ == "__main__":
    print(examples())
