#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CSV 导出（③-4）：旧脚本全列 + 完整路径列，UTF-8-BOM

列与 audio_compare_多进程并行版.py 的 analyze_single_file 输出完全一致，
末尾追加"完整路径"列（递归扫描下同名文件消歧必需）。
只导出分析成功（done）的行，与旧脚本跳过失败的行为一致。
"""

import csv
from datetime import datetime
from pathlib import Path

from core.drm import DRM_CHANNEL_HINT
from core.verdicts import VERDICT_LABEL_BY_KEY, verdict_group_of, verdict_key
from models.result_item import STATUS_DONE, STATUS_DRM, STATUS_ERROR

CSV_COLUMNS = [
    '文件名', '格式', '编码', '采样率', '位深度', '比特率_kb',
    '截止_40dB', '截止_60dB', '截止_80dB', '动态范围_dB', '立体声相关',
    '假无损', '假无损原因', '疑似升频', '综合评分', '完整路径',
    'DRM/建议获取渠道',
]

#: BL-008 Step 3（M-6）：six 模式固定追加 3 列，顺序固定。
CSV_VERDICT_COLUMNS = ['verdict_key', 'verdict_label', 'verdict_group']
CSV_SIX_COLUMNS = CSV_COLUMNS + CSV_VERDICT_COLUMNS

CSV_VERDICT_MODE_LEGACY = 'legacy'
CSV_VERDICT_MODE_SIX = 'six'
CSV_VERDICT_MODES = (CSV_VERDICT_MODE_LEGACY, CSV_VERDICT_MODE_SIX)

#: GUI 导出对话框二选一的显示文案（默认项固定放在第一位）。
CSV_VERDICT_MODE_LABELS = (
    (CSV_VERDICT_MODE_LEGACY, '旧版兼容（旧列＋旧行集合）'),
    (CSV_VERDICT_MODE_SIX,
     '六态完整（追加 verdict_key / verdict_label / verdict_group）'),
)


def default_csv_name() -> str:
    return f"AudioQuality_{datetime.now():%Y%m%d_%H%M%S}.csv"


def _esc_formula(v) -> str:
    """CSV 公式注入防护：以 = + - @ 开头的单元格前缀单引号，
    防止 Excel/WPS 把文件名当公式执行"""
    s = str(v)
    return "'" + s if s and s[0] in '=+-@' else s


def item_to_row(item) -> dict:
    d = getattr(item, 'detail', None) or {}
    meta = d.get('meta') or {}
    status = getattr(item, 'status', '')
    if status == STATUS_DRM:
        reason = (getattr(item, 'error_message', '')
                  or d.get('drm_reason') or '受 DRM 保护')
        hint = d.get('drm_hint') or DRM_CHANNEL_HINT
        row = {col: '' for col in CSV_COLUMNS}
        row['文件名'] = _esc_formula(item.stem)
        row['格式'] = meta.get('format', '')
        row['编码'] = 'DRM'
        row['完整路径'] = item.filepath
        row['DRM/建议获取渠道'] = _esc_formula(f"DRM 保护：{reason}；{hint}")
        return row
    if status == STATUS_ERROR:
        # M-6：six 模式才纳入 error 行；旧 17 列沿用 DRM 空白模板，
        # 仅保留文件名（stem，公式转义）与完整路径，其余旧列为空字符串。
        row = {col: '' for col in CSV_COLUMNS}
        stem = getattr(item, 'stem', '') or Path(
            str(getattr(item, 'filepath', '') or
                getattr(item, 'filename', '') or '')).stem
        row['文件名'] = _esc_formula(stem)
        row['完整路径'] = getattr(item, 'filepath', '') or ''
        return row
    cutoffs = d['cutoffs']
    return {
        '文件名': _esc_formula(item.stem),
        '格式': meta['format'],
        '编码': meta['codec'],
        '采样率': meta['sample_rate'],
        '位深度': meta['bit_depth'],
        '比特率_kb': meta['bitrate'] // 1000 if meta['bitrate'] else '',
        '截止_40dB': round(cutoffs['-40dB']),
        '截止_60dB': round(cutoffs['-60dB']),
        '截止_80dB': round(cutoffs['-80dB']),
        '动态范围_dB': round(d['dr'], 1),
        '立体声相关': round(d['correlation'], 3),
        '假无损': '是' if d['fake_lossless'] else '否',
        '假无损原因': _esc_formula('; '.join(d['fake_reasons']))
                    if d['fake_lossless'] else '',
        '疑似升频': _esc_formula(d.get('upscale_hint', '')),
        '综合评分': round(d['score'], 1),
        '完整路径': item.filepath,
        'DRM/建议获取渠道': '',
    }


def _validate_mode(verdict_csv: str) -> str:
    mode = verdict_csv or CSV_VERDICT_MODE_LEGACY
    if mode not in CSV_VERDICT_MODES:
        raise ValueError(
            f"verdict_csv 只能是 {'/'.join(CSV_VERDICT_MODES)} 之一，"
            f"收到 {verdict_csv!r}")
    return mode


def _include_item(item, mode: str) -> bool:
    status = getattr(item, 'status', '')
    if mode == CSV_VERDICT_MODE_LEGACY:
        # 旧行为原样保留：只导 done + DRM；error / 过渡态不进 CSV。
        return status in (STATUS_DONE, STATUS_DRM)
    # six：GUI 当前内存中的 error 行也纳入；过渡态不导出。
    return status in (STATUS_DONE, STATUS_DRM, STATUS_ERROR)


def _verdict_cells(item) -> dict:
    """six 模式追加三列（M-6 空值规则）。"""
    key = verdict_key(item)
    label = VERDICT_LABEL_BY_KEY.get(key, '未知')
    group = ''
    if getattr(item, 'status', '') == STATUS_DONE:
        group = verdict_group_of(key)
    return {
        'verdict_key': key,
        'verdict_label': label,
        'verdict_group': group,
    }


def build_csv_rows(items: list, verdict_csv: str = CSV_VERDICT_MODE_LEGACY):
    """返回 ``(columns, rows)``；legacy 与旧行为逐字节等价，six 追加三列。"""
    mode = _validate_mode(verdict_csv)
    columns = (CSV_COLUMNS if mode == CSV_VERDICT_MODE_LEGACY
               else CSV_SIX_COLUMNS)
    rows = []
    for item in items or ():
        if not _include_item(item, mode):
            continue
        row = item_to_row(item)
        if mode == CSV_VERDICT_MODE_SIX:
            row.update(_verdict_cells(item))
        rows.append(row)
    return columns, rows


def export_csv(items: list, csv_path: str,
               verdict_csv: str = CSV_VERDICT_MODE_LEGACY) -> int:
    """导出 CSV（UTF-8-BOM），返回写入行数。

    ``verdict_csv='legacy'``（默认）保持旧 17 列与旧行集合；
    ``verdict_csv='six'`` 追加 verdict_key / verdict_label / verdict_group，
    并把当前内存中的 error 行纳入（过渡态仍不导出）。
    """
    columns, rows = build_csv_rows(items, verdict_csv)
    with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)
