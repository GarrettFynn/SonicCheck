#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""歌单导入：解析歌单 → 匹配曲库 → 复制到歌单命名的新文件夹（功能 E）

- 输入：md / csv / txt 歌单文本（每行一首，支持 `歌名 - 歌手`、
  Markdown 列表、编号列表、带表头 CSV），或网易云歌单链接（功能 F 本期范围）
- 匹配：标签 title 精确 > 文件名 token 全等 > 连续 token 全等（词边界，
  不做整串子串匹配）；条目带歌手时须歌手对得上；并列最高分进 unmatched
- 执行：**复制**（不移动）音频与同 stem .lrc 到目标文件夹下以歌单名
  命名的新目录；未匹配条目生成报告
"""

import csv
import io
import json
import re
import shutil
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from core.fsutil import companion_lrc
from core.renamer import strip_quality_suffix
from core.tag_renamer import sanitize_filename
from models.result_item import STATUS_DONE

NETEASE_API_V6 = "https://music.163.com/api/v6/playlist/detail?id={}&n=100000"
SONG_DETAIL_API = "https://music.163.com/api/song/detail?ids={}"
FETCH_TIMEOUT = 15
SONG_BATCH = 200  # /api/song/detail 单次上限约 200 个 id（实测 500 只返 201）


def sanitize_music_u(raw: str) -> str:
    """从用户输入中提取 MUSIC_U 值（接受纯 token 或 'MUSIC_U=xxx; …'）"""
    raw = (raw or '').strip().strip('"\'')
    m = re.search(r'MUSIC_U=([0-9A-Fa-f]+)', raw)
    if m:
        return m.group(1)
    return raw if re.fullmatch(r'[0-9A-Fa-f]+', raw) else ""


@dataclass
class PlaylistEntry:
    title: str
    artist: str = ""


@dataclass
class MatchResult:
    matched: list = field(default_factory=list)    # [(entry, item)]
    unmatched: list = field(default_factory=list)  # [entry]


# ---------------- 解析 ----------------
_LINE_PREFIX = re.compile(
    r'^\s*(?:[-*+>]\s+|#{1,6}\s*|\d+[.、)]\s*|`+)')
# 「01 - 晴天 - 周杰伦」式编号（两位编号+空格短横）是歌单最常见格式之一，
# _LINE_PREFIX 只覆盖 01./01、/01) 三种，此处补齐（限 1~3 位防误剥年份）
_NUM_DASH_PREFIX = re.compile(r'^\s*\d{1,3}\s+[-–—]\s+')
_SPLIT = re.compile(r'\s+[-–—]\s+')


def _norm(text: str) -> str:
    return "".join(str(text or "").split()).lower()


def _parse_line(line: str) -> PlaylistEntry:
    line = _LINE_PREFIX.sub('', line)
    line = _NUM_DASH_PREFIX.sub('', line, count=1)
    line = line.strip().strip('`').strip()
    if not line:
        return PlaylistEntry("")
    if '\t' in line:  # 网页表格复制：歌名⇥歌手⇥…（取前两列）
        cols = [c.strip() for c in line.split('\t') if c.strip()]
        if cols:
            return PlaylistEntry(cols[0], cols[1] if len(cols) > 1 else "")
    parts = _SPLIT.split(line, maxsplit=1)
    if len(parts) == 2:
        title, artist = parts[0].strip(), parts[1].strip()
    else:
        title, artist = line, ""
    # 兜底：歌名以「编号 空格」开头（01 晴天 - 周杰伦）时剥掉编号
    title = re.sub(r'^\d{1,3}\s+', '', title, count=1)
    return PlaylistEntry(title, artist)


def parse_playlist_text(text: str) -> list:
    """从文本解析歌单条目（自动识别 CSV 表头）"""
    lines = [ln for ln in text.replace('\r\n', '\n').split('\n')]
    entries: list = []

    # CSV 探测：首行含逗号且含表头关键词
    header_keys = {'歌名', '歌曲', '曲名', 'title', 'name', 'song'}
    first = next((ln for ln in lines if ln.strip()), '')
    if ',' in first and any(k in first.lower() for k in header_keys):
        reader = csv.reader(io.StringIO(text))
        rows = list(reader)
        if rows:
            header = [h.strip().lower() for h in rows[0]]
            try:
                t_idx = next(i for i, h in enumerate(header)
                             if h in header_keys)
            except StopIteration:
                t_idx = 0
            a_idx = next((i for i, h in enumerate(header)
                          if h in ('歌手', 'artist', 'artists')), None)
            for row in rows[1:]:
                if len(row) > t_idx and row[t_idx].strip():
                    entries.append(PlaylistEntry(
                        row[t_idx].strip(),
                        row[a_idx].strip() if a_idx is not None
                        and len(row) > a_idx else ""))
            return entries

    for ln in lines:
        if ln.strip().startswith('#'):  # Markdown 标题行不是歌曲条目
            continue
        e = _parse_line(ln)
        if e.title:
            entries.append(e)
    return entries


def parse_playlist_file(path: str) -> tuple:
    """读取 md/csv/txt 歌单文件，返回 (entries, 建议歌单名=文件名 stem)。

    编码：先按 utf-8（含 BOM）严格解码，失败回退 gb18030——国内导出的
    txt 歌单 GBK 编码很常见，旧实现 utf-8+replace 会整单变乱码替换符。
    """
    p = Path(path)
    try:
        text = p.read_text(encoding='utf-8-sig')
    except UnicodeDecodeError:
        text = p.read_text(encoding='gb18030', errors='replace')
    return parse_playlist_text(text), p.stem


# ---------------- 网易云链接（功能 F 本期范围） ----------------
def extract_netease_id(text: str) -> str:
    """从链接或纯数字中提取歌单 ID"""
    m = re.search(r'playlist\?.*?id=(\d+)', text) or \
        re.search(r'playlist/(\d+)', text) or \
        re.search(r'\b(\d{5,})\b', text.strip())
    return m.group(1) if m else ""


def _netease_get(url: str, cookie: str = "") -> bytes:
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
               'Referer': 'https://music.163.com/'}
    if cookie:
        headers['Cookie'] = f'MUSIC_U={cookie}'
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
        return resp.read()


def _track_entry(t: dict) -> PlaylistEntry:
    artists = t.get('artists') or t.get('ar') or []
    return PlaylistEntry(
        t.get('name', ''),
        '/'.join(a.get('name', '') for a in artists))


def _fetch_song_details(ids: list, cookie: str = "",
                        progress_cb=None, cancel_check=None) -> dict:
    """按 id 分批取歌曲详情，返回 {id: track}（SONG_BATCH 个/次）。

    progress_cb(已获取数, 总数) 每批回调一次；cancel_check() 返回 True
    时抛 _FetchCancelled（千首歌单串行请求需数秒~数十秒，后台化后供 UI
    汇报进度并支持取消）。"""
    out: dict = {}
    for i in range(0, len(ids), SONG_BATCH):
        if cancel_check is not None and cancel_check():
            raise _FetchCancelled()
        batch = ids[i:i + SONG_BATCH]
        qs = urllib.parse.quote(json.dumps(batch))
        raw = _netease_get(SONG_DETAIL_API.format(qs), cookie=cookie)
        data = json.loads(raw.decode('utf-8', errors='replace'))
        for s in data.get('songs') or []:
            if s.get('id') is not None:
                out[s['id']] = s
        if progress_cb is not None:
            progress_cb(len(out), len(ids))
    return out


class _FetchCancelled(Exception):
    """用户取消歌单补全（内部信号，不对外）"""


def fetch_netease_playlist(url_or_id: str, music_u: str = "",
                           progress_cb=None,
                           cancel_check=None) -> tuple:
    """拉取网易云公开歌单，返回 (entries, 歌单名, 歌单真实总数或 None)。

    全量策略（零登录）：v6 详情接口匿名即返回**完整 trackIds**，tracks 虽
    被限流截断（约前 10 首），但可用 trackIds 分批调歌曲详情接口补全，
    并保持歌单原顺序。仅当 trackIds 也缺失时才退化为截断警告/手动粘贴。
    MUSIC_U 仍可选（私密歌单等场景）。失败抛 RuntimeError。

    progress_cb / cancel_check 直通 _fetch_song_details（B4 后台化用）。
    """
    pid = extract_netease_id(url_or_id)
    if not pid:
        raise RuntimeError("无法从输入中识别网易云歌单 ID")
    cookie = sanitize_music_u(music_u)
    try:
        raw = _netease_get(NETEASE_API_V6.format(pid), cookie=cookie)
        data = json.loads(raw.decode('utf-8', errors='replace'))
    except Exception as exc:
        raise RuntimeError(f"网易云歌单拉取失败: {exc}") from exc
    result = data.get('playlist') or data.get('result') or {}
    tracks = result.get('tracks') or []
    track_ids = [t.get('id') for t in (result.get('trackIds') or [])
                 if t.get('id') is not None]
    name = result.get('name', f'网易云歌单_{pid}')
    if not tracks and not track_ids:
        raise RuntimeError("歌单为空或需要登录，请改用歌单文本手动粘贴")

    if track_ids and len(track_ids) > len(tracks):
        # 截断 → 用全量 trackIds 分批补全
        try:
            by_id = _fetch_song_details(track_ids, cookie,
                                        progress_cb=progress_cb,
                                        cancel_check=cancel_check)
        except _FetchCancelled:
            raise RuntimeError("已取消解析（未获取的歌单内容已放弃）")
        except Exception as exc:
            raise RuntimeError(f"歌单补全失败（已获取前 {len(tracks)} 首）: "
                               f"{exc}，可重试或改用文本粘贴") from exc
        for t in tracks:  # 截断 tracks 兜底（补全接口偶发漏歌时）
            tid = t.get('id')
            if tid is not None and tid not in by_id:
                by_id[tid] = t
        entries = [_track_entry(by_id[tid]) for tid in track_ids
                   if tid in by_id and by_id[tid].get('name')]
        return entries, name, len(track_ids)

    entries = [_track_entry(t) for t in tracks if t.get('name')]
    total = result.get('trackCount') or len(entries)
    return entries, name, total


# ---------------- 匹配 ----------------
# 词边界切分：歌名/文件名按分隔符切成 token 再比，不做整串子串匹配
# （旧实现「歌」能命中「歌曲集.flac」——歌单里一条「歌」会把别的歌
# 复制进歌单目录，污染曲库）。
_TOKEN_SEP = re.compile(r'[\s\-_—–·.,，。、/\\|()（）\[\]【】]+')
_ARTIST_SEP = re.compile(r'[/、&＆,，;；]+')


def _tokens(text: str) -> list:
    """按分隔符切 token（小写），空片段丢弃"""
    return [t for t in _TOKEN_SEP.split(str(text or '').lower()) if t]


def _squash(text: str) -> str:
    """token 拼回去的规范形：抹平空白与分隔符差异（'Someone Like You'
    ↔ 'someone-like-you'）"""
    return ''.join(_tokens(text))


def _token_run_level(tokens: list, needle: str) -> int:
    """needle 在 tokens 里的命中等级：2=单个 token 全等，1=连续 token 串
    全等（词边界包含），0=不命中。

    只认整 token / 整串 token 相等——「光年」不会命中 token「光年之外」。
    """
    if not needle or not tokens:
        return 0
    if needle in tokens:
        return 2
    n = len(tokens)
    for i in range(n):
        acc = ''
        for j in range(i, n):
            acc += tokens[j]
            if acc == needle:
                return 1
            if len(acc) >= len(needle) or not needle.startswith(acc):
                break
    return 0


def _artist_parts(artist: str) -> list:
    """多歌手写法拆段（周杰伦/费玉清、A & B）"""
    return [p for p in _ARTIST_SEP.split(str(artist or '')) if p.strip()]


def _artists_compatible(na: str, ta: str) -> bool:
    """两段歌手名是否相容：包含关系，或多人写法有共同段"""
    if na in ta or ta in na:
        return True
    na_set = {_squash(p) for p in _artist_parts(na)}
    ta_set = {_squash(p) for p in _artist_parts(ta)}
    return bool(na_set & ta_set)


def _artist_tag_ok(cand: dict, na: str) -> bool:
    """标签精确级的歌手校验（沿用旧口径：候选没打标签歌手时放行——
    保住正常曲库的匹配量；打了标签就必须与条目歌手相容）"""
    if not na or not cand['tag_artist']:
        return True
    return _artists_compatible(na, cand['tag_artist'])


def _artist_verified(cand: dict, na: str, na_parts: list) -> bool:
    """文件名 token 级（优先级 2）的歌手校验：条目写了歌手，候选就必须
    能从标签歌手或文件名 token 里对上（如 `光年之外-邓紫棋.flac`）；
    两处都查不到歌手 → 不认（宁漏勿错，同名不同歌手不串）。"""
    if not na:
        return True
    ta = cand['tag_artist']
    if ta:
        return _artists_compatible(na, ta)
    return any(_token_run_level(cand['stem_tokens'], _squash(part))
               for part in na_parts)


def _match_level(cand: dict, nt: str, nt_squash: str,
                 na: str, na_parts: list) -> int:
    """候选命中等级：3 标签歌名精确 > 2 文件名 token 全等 > 1 连续 token
    串全等（词边界包含）> 0 不命中"""
    if cand['tag_title'] and cand['tag_title'] == nt \
            and _artist_tag_ok(cand, na):
        return 3
    if not _artist_verified(cand, na, na_parts):
        return 0
    return _token_run_level(cand['stem_tokens'], nt_squash)


def match_entries(items: list, entries: list) -> MatchResult:
    """歌单条目匹配扫描结果（done 行）

    口径（批 4 D3 收紧，宁漏勿错）：
    - 具体度：标签歌名精确(3) > 文件名 token 全等(2) > 连续 token 全等(1)；
    - 标签精确级沿用旧口径：候选打了标签歌手才校验，没打标签歌手放行；
    - 文件名 token 级：条目写了歌手时，候选必须能从标签歌手或文件名
      token 对得上（`光年之外-邓紫棋.flac` 配 `光年之外`/`邓紫棋`）；
    - 多个候选并列最高分 → 歧义，进 unmatched，不猜。
    """
    done = [i for i in items if i.status == STATUS_DONE]
    # 预建索引：规范化标签歌名 / 标签歌手 / 剥质量标记后的文件名 token
    index = []
    for i in done:
        meta = i.detail.get('meta', {})
        index.append({
            'item': i,
            'tag_title': _norm(meta.get('title', '')),
            'tag_artist': _norm(meta.get('artist', '')),
            'stem_tokens': _tokens(strip_quality_suffix(i.stem)),
        })

    result = MatchResult()
    used = set()
    for e in entries:
        nt = _norm(e.title)
        if not nt:
            result.unmatched.append(e)
            continue
        nt_squash = _squash(e.title)
        na = _norm(e.artist)
        na_parts = _artist_parts(e.artist)
        best_level = 0
        best: list = []
        for cand in index:
            if id(cand['item']) in used:
                continue
            level = _match_level(cand, nt, nt_squash, na, na_parts)
            if level > best_level:
                best_level, best = level, [cand['item']]
            elif level and level == best_level:
                best.append(cand['item'])
        if len(best) == 1:
            chosen = best[0]
            used.add(id(chosen))
            result.matched.append((e, chosen))
        else:
            # 0 命中，或并列最高分（歧义）→ 都进 unmatched，宁可少配不要错配
            result.unmatched.append(e)
    return result


# ---------------- 复制 ----------------
def copy_matched(matched: list, target_root: str, playlist_name: str) -> tuple:
    """复制匹配文件到 <target_root>/<歌单名>/，返回 (copied, failed, dest_dir)

    copied/failed 为 [(src, dst)] / [(src, error)]；同 stem .lrc 一并复制。
    目标已存在且与源同大小 → 幂等跳过（重跑同歌单不产生副本）；
    大小不同 → 跨子目录同名歌曲，自动加 (n) 序号消歧（旧实现直接
    跳过，同名不同音质的第二首会静默丢歌）。复制中途失败清掉半截
    目标文件，重跑不被"幂等跳过"误判为已完成。
    """
    folder = sanitize_filename(playlist_name) or "新歌单"
    dest_dir = Path(target_root) / folder
    dest_dir.mkdir(parents=True, exist_ok=True)
    copied, failed = [], []

    def _same_size(a: Path, b: Path) -> bool:
        try:
            return a.stat().st_size == b.stat().st_size
        except OSError:
            return False

    for _entry, item in matched:
        src = Path(item.filepath)
        candidates = [src]
        lrc = companion_lrc(src)
        if lrc is not None:
            candidates.append(lrc)
        for f in candidates:
            dst = dest_dir / f.name
            try:
                done = False
                if dst.exists():
                    if _same_size(dst, f):
                        done = True   # 幂等：上次已复制过这份
                    else:
                        # 同名异大小：另一首同名歌，找 (n) 空位或既有副本
                        n = 1
                        while True:
                            cand = dest_dir / f"{f.stem} ({n}){f.suffix}"
                            if not cand.exists():
                                dst = cand
                                break
                            if _same_size(cand, f):
                                dst = cand   # 这份此前已复制
                                done = True
                                break
                            n += 1
                if not done:
                    shutil.copy2(f, dst)
                copied.append((str(f), str(dst)))
            except OSError as exc:
                try:  # 清半截文件：重跑时才不会被幂等跳过误判
                    if dst.exists():
                        dst.unlink()
                except OSError:
                    pass
                failed.append((str(f), str(exc)))
    return copied, failed, str(dest_dir)
