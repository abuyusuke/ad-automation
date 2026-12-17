"""公開資料と架空の設定を照合する。外部サービスは呼び出さない。"""
import json
from pathlib import Path


def sample():
    return json.loads(
        Path(__file__).with_name("settings.json").read_text(encoding="utf-8")
    )


def status(available, enabled, deferred):
    if available is False:
        return "対象外" if enabled is False else "未確認"
    if available is not True or type(enabled) is not bool:
        return "未確認"
    if enabled:
        return "導入済み"
    if type(deferred) is not bool:
        return "未確認"
    return "意図的な見送り" if deferred else "未設定"


def search_state(row):
    tests = [
        row.get(k)
        for k in (
            "policy_history_ok",
            "active_campaign",
            "text_ads_running",
            "eligible_category",
            "available",
        )
    ]
    for key, limit in (("age_days", 60), ("search_cost_30_days", 1)):
        n = row.get(key)
        tests.append(n >= limit if type(n) is int and n >= 0 else None)
    eligible = (
        False
        if any(x is False for x in tests)
        else True
        if all(x is True for x in tests)
        else None
    )
    return status(eligible, row.get("enabled"), row.get("deferred"))


def advice(row):
    state = search_state(row)
    if state == "未設定":
        if row.get("approved_photos") is not True:
            return state, "素材の利用許可と商品ページとの一致を確認するまで保留。"
        return state, "定期便の一般語の広告グループで、承認済みの商品写真を試す候補。"
    return (
        state,
        {
            "対象外": "要件が変わった月に再確認。追加は提案しない。",
            "未確認": "要件と現在の設定を照合するまで保留。",
            "導入済み": "重複追加を避け、表示実績と購入率を点検。",
            "意図的な見送り": "方針を維持。次の四半期に素材や審査条件が変わった場合のみ再提案。",
        }[state],
    )


def example_states():
    lines = ["|設定を変えた例|判定|次の対応|", "|---|---|---|"]
    for name, changes in [
        ("設定済み", {"enabled": True}),
        ("設定なし", {}),
        ("開設59日", {"age_days": 59}),
        ("提供状況が不明", {"available": None}),
        ("制作方針により延期", {"deferred": True}),
    ]:
        state, action = advice(dict(sample()["search"], **changes))
        lines.append(f"|{name}|{state}|{action}|")
    return "\n".join(lines)


def report(d):
    version = d.get("api_major")
    if type(version) is not int or version < 1:
        api = "利用版が未確認。連携担当が呼び出し先を確認するまで影響判定を保留。"
    elif version == 23:
        api = (
            "v23を使用する想定。終了後に集計が止まるおそれがあるため、連携担当は12月21日に利用箇所を洗い出し、1月15日までに移行先との並行照合を提案。"
        )
    else:
        api = "v23終了の直接対象外。利用版の終了予定は別途確認。"
    meta = status(
        d.get("meta_image_available"),
        d.get("meta_image_enabled"),
        d.get("meta_deferred"),
    )
    meta_action = {
        "未確認": "運用担当が12月21日に対象アカウントでの提供と設定を確認するまで保留。",
        "対象外": "提供対象の変更時に再確認。",
        "導入済み": "既存の生成設定と素材の承認工程を確認。",
        "未設定": "商品表現と素材利用の承認を得てから画像案の比較を検討。",
        "意図的な見送り": "次期の制作方針変更時のみ再検討。",
    }[meta]
    state, action = advice(d.get("search") or {})
    return f"""# 広告媒体の変更と未利用機能｜食材宅配の架空例

2026年12月18日確認。公開情報を手動で選び、架空の設定に照らしました。日付のうち担当者の作業日はこの例での提案です。

## 変更を知った時点で共有すること

|共有事項|この案件での判断|
|---|---|
|[Google Ads API v23の終了予定](https://developers.google.com/google-ads/api/docs/sunset-dates)は2027年2月。予定は変更され得ます。|{api}|
|[Metaの12月16日の発表](https://about.fb.com/news/2026/12/introducing-muse-image-2-muse-video-2-new-ai-features/)では、Advantage+ クリエイティブの画像生成に新モデルを使う方針が示されました。|**{meta}**。{meta_action}|

連携の切り替え前に、同じ対象・期間で行数、費用、購入数を照合します。差が残れば切り替えを保留し、旧版の提供終了後に取得できない場合は手動CSVで集計を継続する案です。

画像生成の発表だけでは、個別の利用可否や切り替え期限は判断できません。将来試す場合は制作時間の短縮と商品の誤表現を別々に評価します。承認前の配信は行わず、誤表現があれば生成案を取り下げ、承認済みの元画像を使います。

## 月次・四半期で見直す既存機能

[Google 検索広告の画像アセット](https://support.google.com/google-ads/answer/9566341?hl=ja-jp)　**{state}**。{action}

**試験を行う場合の条件**　テキストで伝わりにくい内容量を写真で伝えられるかを調べます。検索担当が1月5日に掲載要件と画像の権利、実際のセット内容を確認。責任者の了承後、追加予算なしで、広告文と入札条件は据え置きます。

1月26日に計上済みの同じ曜日構成の2週間ずつで、表示の有無、クリック率、初回購入率、CPAを比較します。表示機会や検索需要の差があるため前後差だけで効果は決めません。誤認のおそれがある場合は即時、CPAが目標を超えて購入率も下がれば再評価し、今回追加した関連付けだけを外す案です。未表示なら効果は判定しません。

### 同じ商品で条件が変わるとき

以下は同梱の架空設定を基にした個別の反例です。

{example_states()}

[要件と比較の限界](README.md) ｜ [架空の設定](settings.json) ｜ [判定コード](features.py)"""


if __name__ == "__main__":
    print(report(sample()))
