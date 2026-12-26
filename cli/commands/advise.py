#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""advise 命令（Phase 2）：纯规则建议（Qt-free，无网络、不接 LLM、只读）。

每条建议都来自确定性规则 + 可核验证据：

- 每条 advisory 必带 ``rule_id / evidence / source:"rule"``；
- 证据全部取自状态库行（六态 / 评分 / fake_reasons / upscale_hint / error）
  或只读查重发现的证据（``cli.dupdetect``）；**没有证据就不出建议**；
- 数据不足（静音 / 过短，``insufficient=true``）的行进 ``unverified[]``，
  不生成低分建议；
- ``llm_advisory`` 恒为 ``null``（网络 / LLM 默认关闭，不读凭据、不输出凭据）；
- 建议不改变六态判定与评分，不改任何文件；未扫描目录（EX-14）空结果 + warning。
"""

from core.marks import DEFAULT_LOW_SCORE

SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}
MIN_SEVERITY_LIMIT = {"high": 0, "medium": 1, "low": 2}

#: 规则表（顺序决定同严重度下的建议排序；policy.rule_ids 也取这里）
RULES = {
    "RULE_FAKE_LOSSLESS_REVIEW": {
        "severity": "high",
        "title": "疑似假无损，建议人工复核",
        "suggested_action": "查看频谱与判定依据；确认后再考虑重命名 / 隔离（本命令不改文件）",
        "confidence": 0.95,
    },
    "RULE_SUSPECTED_UPSCALE_REVIEW": {
        "severity": "medium",
        "title": "疑似有损源升频，建议结合频谱核实",
        "suggested_action": "打开频谱核对高频截止；确认后再决定是否替换源文件",
        "confidence": 0.80,
    },
    "RULE_LOSSY_TRANSCODE_REVIEW": {
        "severity": "medium",
        "title": "有损转码文件，建议核实来源",
        "suggested_action": "若期望无损，请重新获取无损源；有损文件可保留但与无损版区分",
        "confidence": 0.90,
    },
    "RULE_LOW_SCORE_REVIEW": {
        "severity": "medium",  # 评分 < 45 用 medium，否则降为 low
        "title": "综合评分偏低，建议核实来源",
        "suggested_action": "核实来源与码率；必要时替换更高音质版本",
        "confidence": 0.70,
    },
    "RULE_DUPLICATE_GROUP_REVIEW": {
        "severity": "medium",
        "title": "存在重复组，建议人工确认保留项",
        "suggested_action": "核对成员与证据后人工确认保留项；去重写操作属后续计划（本命令不改文件）",
        "confidence": 0.85,  # 按证据强度覆盖
    },
    "RULE_ANALYSIS_FAILED": {
        "severity": "medium",
        "title": "分析失败，结果缺失",
        "suggested_action": "检查文件是否损坏或缺少解码器，修复后重新 scan",
        "confidence": 0.90,
    },
    "RULE_DRM_PROTECTED": {
        "severity": "low",
        "title": "受 DRM 保护，未进入分析",
        "suggested_action": "仅合规提示：用官方 App 播放；不建议也不提供任何绕过 DRM 的做法",
        "confidence": 1.00,
    },
}
RULE_ORDER = {rule_id: idx for idx, rule_id in enumerate(RULES)}
_VERDICT_RULES = {
    "fake_lossless": "RULE_FAKE_LOSSLESS_REVIEW",
    "suspected_upscale": "RULE_SUSPECTED_UPSCALE_REVIEW",
    "lossy_transcode": "RULE_LOSSY_TRANSCODE_REVIEW",
    "error": "RULE_ANALYSIS_FAILED",
    "drm": "RULE_DRM_PROTECTED",
}


def _uniq(items) -> list:
    out = []
    for item in items:
        text = str(item or "").strip()
        if text and text not in out:
            out.append(text)
    return out


def _fmt_desc(row: dict) -> str:
    fmt = str(row.get("format") or "").strip()
    sr = row.get("sample_rate")
    bits = row.get("bit_depth")
    parts = [fmt] if fmt else []
    if sr:
        parts.append(f"{sr}Hz")
    if bits:
        parts.append(f"{bits}bit")
    return "/".join(parts)


def _score_text(row: dict) -> str:
    score = row.get("score")
    return "" if score is None else f"评分 {float(score):g}"


def _cutoff_text(row: dict) -> str:
    cutoff = row.get("cutoff_60db")
    return "" if cutoff is None else f"-60dB 截止 {float(cutoff):g}Hz"


def _row_proposals(row: dict, low_threshold: float) -> list:
    """单行 → [(rule_id, severity, evidence[], score)]（无证据不出）。"""
    verdict = row.get("verdict") or ""
    rel = str(row.get("rel_path") or "")
    score = row.get("score")
    out = []
    rule_id = _VERDICT_RULES.get(verdict)
    if rule_id == "RULE_FAKE_LOSSLESS_REVIEW":
        evidence = _uniq(
            [f"-60dB 截止 {float(row.get('cutoff_60db') or 0.0):g}Hz"]
            + list(row.get("fake_reasons") or [])
            + [_score_text(row), _fmt_desc(row)])
        if evidence:
            out.append((rule_id, RULES[rule_id]["severity"], evidence, score))
    elif rule_id == "RULE_SUSPECTED_UPSCALE_REVIEW":
        evidence = _uniq(
            [row.get("upscale_hint") or "", _cutoff_text(row),
             _score_text(row), row.get("summary") or "", _fmt_desc(row)])
        if evidence:
            out.append((rule_id, RULES[rule_id]["severity"], evidence, score))
    elif rule_id == "RULE_LOSSY_TRANSCODE_REVIEW":
        evidence = _uniq(
            [_cutoff_text(row), _score_text(row), _fmt_desc(row),
             row.get("summary") or ""])
        if evidence:
            out.append((rule_id, RULES[rule_id]["severity"], evidence, score))
    elif rule_id == "RULE_ANALYSIS_FAILED":
        err = str(row.get("error") or "").strip()
        if err:
            out.append((rule_id, RULES[rule_id]["severity"],
                        [f"error: {err}"], score))
    elif rule_id == "RULE_DRM_PROTECTED":
        reason = str(row.get("error") or "").strip() or "受 DRM 保护，未进入分析"
        evidence = _uniq([reason, _fmt_desc(row)])
        if evidence:
            out.append((rule_id, RULES[rule_id]["severity"], evidence, score))
    if (not row.get("insufficient") and score is not None
            and float(score) < float(low_threshold)
            and verdict not in ("fake_lossless", "suspected_upscale",
                                "lossy_transcode", "error", "drm")):
        severity = "medium" if float(score) < float(low_threshold) - 15 else "low"
        evidence = _uniq([
            f"综合评分 {float(score):g} 低于阈值 {float(low_threshold):g}",
            _fmt_desc(row), _cutoff_text(row)])
        if evidence:
            out.append(("RULE_LOW_SCORE_REVIEW", severity, evidence, score))
    return out


def _duplicate_confidence(group: dict) -> float:
    kinds = {str(e.get("kind") or "") for e in (group.get("evidence") or [])}
    if kinds & {"fingerprint", "content_hash"}:
        return 0.95
    if "content_signature" in kinds:
        return 0.85
    return 0.60


def _duplicate_proposals(group: dict) -> list:
    evidence = []
    label = str(group.get("label") or "")
    members = group.get("members") or []
    keep_rel = str(group.get("keep_rel_path") or "")
    evidence.append(f"重复组「{label}」共 {int(group.get('member_count') or 0)} 个成员")
    keep = next((m for m in members if m.get("role") == "keep"), None)
    if keep_rel:
        keep_desc = keep_rel
        if keep and keep.get("score") is not None:
            keep_desc += f"（评分 {float(keep['score']):g}）"
        evidence.append(f"建议保留项：{keep_desc}")
    for ev in group.get("evidence") or []:
        kind = str(ev.get("kind") or "")
        detail = str(ev.get("detail") or "")
        if detail:
            evidence.append(f"证据[{kind}]：{detail}")
    evidence = _uniq(evidence)
    if not evidence:
        return []
    score = keep.get("score") if keep else None
    return [("RULE_DUPLICATE_GROUP_REVIEW",
             RULES["RULE_DUPLICATE_GROUP_REVIEW"]["severity"],
             evidence, score)]


def run_advise(ctx, ns) -> dict:
    from cli.dupdetect import discover_duplicates
    from cli.library import connect_readonly, drm_rows_on_disk, fetch_marks, \
        fetch_track_rows, validate_root
    from cli.protocol import now_iso
    from cli.rows import row_from_db_row

    root = validate_root(ns.dir)
    min_severity = getattr(ns, "min_severity", "low") or "low"
    limit = int(getattr(ns, "limit", 100))
    max_rank = MIN_SEVERITY_LIMIT[min_severity]
    base = {
        "schema": "cli.advise/1.0",
        "root": str(root),
        "generated_at": now_iso(),
        "filters": {"min_severity": min_severity, "limit": limit},
        "policy": {"low_score_threshold": DEFAULT_LOW_SCORE,
                   "rule_ids": list(RULES.keys()),
                   "llm_enabled": False},
        "llm_advisory": None,
        "notes": [
            "纯规则建议：不改变六态判定与评分，不改任何文件",
            "每条建议带 rule_id / evidence / source=rule；没有证据不出建议",
            "llm_advisory 恒为 null（网络 / LLM 默认关闭，不读取也不输出凭据）",
        ],
    }
    empty_summary = {"total": 0, "returned": 0,
                     "by_severity": {"high": 0, "medium": 0, "low": 0},
                     "by_rule": {}}
    conn = connect_readonly(root, ctx)
    if conn is None:
        return dict(base, has_db=False, summary=empty_summary,
                    advisory=[], unverified=[])
    try:
        db_rows = fetch_track_rows(conn)
        marks_map = fetch_marks(conn)
        dup_found = discover_duplicates(root, conn, marks_map=marks_map)
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass

    if not db_rows:
        ctx.warn("状态库存在但没有曲目记录（可能尚未扫描完成）；先运行 scan")
    rows = [row_from_db_row(str(root), db_row,
                            marks=marks_map.get(db_row.get("rel_path") or "", []))
            for db_row in db_rows]
    rows.extend(drm_rows_on_disk(root, {r.get("rel_path") for r in rows},
                                 marks_map=marks_map))
    rows.sort(key=lambda r: str(r.get("rel_path") or "").lower())

    candidates = []   # (severity, rule_id, subject, evidence, score, confidence, action/overrides)
    unverified = []
    for row in rows:
        rel = str(row.get("rel_path") or "")
        if row.get("insufficient"):
            unverified.append({
                "rel_path": rel,
                "reason": "数据不足（静音 / 过短），评分不可靠，不生成规则建议",
            })
        for rule_id, severity, evidence, score in _row_proposals(
                row, DEFAULT_LOW_SCORE):
            candidates.append({
                "rule_id": rule_id, "severity": severity, "subject": rel,
                "title": RULES[rule_id]["title"], "evidence": evidence,
                "suggested_action": RULES[rule_id]["suggested_action"],
                "confidence": RULES[rule_id]["confidence"],
                "score": score, "sort_path": rel.lower(),
            })
    for group in dup_found["groups"]:
        if group.get("decided"):
            continue
        for rule_id, severity, evidence, score in _duplicate_proposals(group):
            keep_rel = str(group.get("keep_rel_path") or "")
            candidates.append({
                "rule_id": rule_id, "severity": severity,
                "subject": keep_rel or str(group.get("label") or ""),
                "title": RULES[rule_id]["title"], "evidence": evidence,
                "suggested_action": RULES[rule_id]["suggested_action"],
                "confidence": _duplicate_confidence(group),
                "score": score,
                "sort_path": (keep_rel or "").lower(),
            })

    candidates = [c for c in candidates if SEVERITY_RANK[c["severity"]] <= max_rank]
    candidates.sort(key=lambda c: (
        SEVERITY_RANK[c["severity"]],
        RULE_ORDER.get(c["rule_id"], 99),
        c["score"] is None,
        float(c["score"]) if c["score"] is not None else 0.0,
        c["sort_path"], c["rule_id"]))
    for idx, item in enumerate(candidates, start=1):
        item["id"] = f"adv_{idx:03d}"

    by_severity = {"high": 0, "medium": 0, "low": 0}
    by_rule = {}
    for item in candidates:
        by_severity[item["severity"]] = by_severity.get(item["severity"], 0) + 1
        by_rule[item["rule_id"]] = by_rule.get(item["rule_id"], 0) + 1
    page = []
    for item in candidates[:limit]:
        page.append({key: item[key] for key in (
            "id", "rule_id", "severity", "subject", "title", "evidence",
            "suggested_action", "confidence")} | {"source": "rule"})
    summary = {"total": len(candidates), "returned": len(page),
               "by_severity": by_severity, "by_rule": by_rule}
    ctx.log.info("advise: root=%s rows=%d advisory=%d returned=%d unverified=%d",
                 str(root), len(rows), len(candidates), len(page),
                 len(unverified))
    return dict(base, has_db=True, summary=summary, advisory=page,
                unverified=unverified)