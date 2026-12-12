"""通知（v2，2026-12-12 起）：分組狀態改變、每月第一次執行的月摘要、資料通知，三種才寄。

單條指標越過參考線不再單獨寄信，只更新頁面；判斷規則在 aic_judge.py。首跑（無前一天）不發。

照 /fear-greed/ 的做法：寫 alert 檔，workflow 讀檔後寄信＋Discord。
"""
from __future__ import annotations

import html
from pathlib import Path

import aic_judge as J
import aic_metrics as M

PAGE_URL = "https://research.investmquest.com/ai-credit/"


def build_alerts(j: dict, test: bool = False) -> list[dict]:
    """v2：比對昨天與今天的分組狀態（由 aic_judge 重播歷史得出），有改變的組各一則。

    j["prev_groups"] 為 None（歷史只有今天一列）代表首跑，不發；任一天該組資料不全也不發。
    test=True 時不比對，回傳全部三組的現況，供測試信使用。
    """
    groups, prev = j.get("groups") or {}, j.get("prev_groups")
    if test:
        return [{"group": g, "old": groups.get(g), "new": groups.get(g)} for g in J.VOTES]
    if prev is None:
        return []
    out = []
    for g in J.VOTES:
        old, new = prev.get(g), groups.get(g)
        if old is None or new is None or old == new:
            continue
        out.append({"group": g, "old": old, "new": new})
    return out


def is_monthly_digest(j: dict) -> bool:
    """今天是本月第一次執行（前一列在上個月）→ 寄月摘要。首跑不寄。"""
    prev, dates = j.get("prev_date"), j.get("dates") or []
    return bool(prev and dates and prev[:7] != dates[-1][:7])


def notice_title(notices: list[dict]) -> str:
    """資料通知標題：抓取異常以「資料抓取異常」開頭，口徑或年限變動以「資料變動」開頭。"""
    kinds = {n["kind"] for n in notices}
    prefix = "資料抓取異常" if kinds == {"fetch"} else ("資料變動" if kinds == {"change"} else "資料抓取異常／資料變動")
    return f"{prefix}：" + "；".join(n["title"] for n in notices)


def _overview(j: dict) -> str:
    g = j.get("groups") or {}
    return "；".join(f"{M.GROUPS[k]} {J.tier_text(g.get(k))}" for k in J.VOTES)


def _group_block(j: dict, g: str) -> list[str]:
    return [f"【{M.GROUPS[g]}】目前{J.tier_text((j.get('groups') or {}).get(g))}"] + ["・" + x for x in J.vote_lines(j, g)] + [""]


def alert_text(alerts: list[dict], j: dict, test: bool = False, notices: list[dict] | None = None,
               digest: bool = False) -> tuple[str, str]:
    notices = notices or []
    groups = j.get("groups") or {}
    n_tight = sum(1 for k in J.VOTES if groups.get(k) == 2)
    lines: list[str] = []
    if test:
        title = f"【測試】AI 信用監測：{_overview(j)}"
    elif alerts:
        parts = [f"{M.GROUPS[a['group']]}{J.tier_text(a['old'])}→{J.tier_text(a['new'])}" for a in alerts]
        cross = any(a["new"] == 2 for a in alerts) and n_tight >= 2
        title = ("AI 信用監測：兩組以上同時緊｜" if cross else "AI 信用監測：") + "；".join(parts)
    elif digest:
        title = f"AI 信用監測月摘要：{_overview(j)}"
    elif notices:
        title = notice_title(notices)
    else:
        title = f"AI 信用監測：{_overview(j)}"

    if alerts and not test:
        for a in alerts:
            lines.append(f"{M.GROUPS[a['group']]}：{J.tier_text(a['old'])} → {J.tier_text(a['new'])}。")
        lines.append("")
        changed = [a["group"] for a in alerts]
    else:
        changed = []
    if alerts or test or digest:
        for g in (changed or list(J.VOTES)):
            lines += _group_block(j, g)
        if changed:
            lines.append("其他組：" + "；".join(f"{M.GROUPS[g]} {J.tier_text(groups.get(g))}" for g in J.VOTES if g not in changed) + "。")
            lines.append("")
    if notices:
        if alerts or digest or test:
            title += f"；另有 {len(notices)} 則資料通知"
            lines.append("資料通知：")
        for n in notices:
            lines.append(n["body"])
        lines.append("")
    lines.append("判斷方式：單條分正常、留意、緊三段，越過參考線要經過時間確認才算緊；組內有一條緊且一半以上在留意以上，該組才算緊。只在某組狀態改變、每月第一次執行、或有資料通知時寄信。")
    lines.append(f"完整頁面：{PAGE_URL}")
    return title, "\n".join(lines)


def alert_mail_html(title: str, body: str) -> str:
    esc = html.escape
    paras = "".join(f'<p style="margin:0 0 10px 0;">{esc(l)}</p>' if l else "" for l in body.split("\n"))
    return f"""<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(title)}</title></head>
<body style="margin:0;padding:0;background-color:#f6f5f2;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:#f6f5f2;"><tr><td align="center" style="padding:24px 12px;">
<table role="presentation" cellpadding="0" cellspacing="0" style="width:100%;max-width:600px;background-color:#ffffff;border:1px solid #e6e2d8;border-radius:8px;font-family:-apple-system,'PingFang TC','Noto Sans TC','Segoe UI',sans-serif;">
<tr><td style="background-color:#0f1f3d;color:#ffffff;padding:18px 24px;font-size:16px;font-weight:700;">{esc(title)}</td></tr>
<tr><td style="padding:18px 24px;font-size:14px;line-height:1.7;color:#1c1c1c;">{paras}</td></tr>
<tr><td style="padding:0 24px 22px 24px;text-align:center;"><a href="{PAGE_URL}" style="display:inline-block;background-color:#0f1f3d;color:#ffffff;text-decoration:none;font-size:14px;font-weight:700;padding:12px 28px;border-radius:6px;">查看 AI 信用監測頁</a></td></tr>
<tr><td style="padding:0 24px 20px 24px;font-size:12px;color:#6b6b6b;text-align:center;">InvestMQuest · AI 信用風險監測（只在分組狀態改變、月初摘要或資料通知時寄出）</td></tr>
</table></td></tr></table></body></html>
"""


def write_alert_files(root: Path, alerts: list[dict], j: dict, test: bool = False, notices: list[dict] | None = None,
                      digest: bool = False) -> str:
    title, body = alert_text(alerts, j, test, notices, digest)
    if test:
        body = "這是測試訊息，不是真實狀態改變。\n\n" + body
    (root / "aic_title.txt").write_text(title + "\n", encoding="utf-8")
    (root / "aic_alert.txt").write_text(body + "\n", encoding="utf-8")
    (root / "aic_mail.html").write_text(alert_mail_html(title, body), encoding="utf-8")
    return title
