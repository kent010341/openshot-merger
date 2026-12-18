"""以 OpenShot CLI 匯出。命令與回傳格式見專案 CLAUDE.md §3（皆已實測於 OpenShot 4.3）。"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .core import MergeError

QUALITIES = ("low", "med", "high")
DEFAULT_PRESET = "builtin:format_mp4_x264"  # MP4 h.264 軟編 CRF；low/med/high = crf 30/23/20
DEFAULT_QUALITY = "med"


def find_cmd(explicit=None):
    cmd = explicit or os.environ.get("OPENSHOT_CMD") or shutil.which("openshot-qt-cmd")
    if not cmd:
        raise MergeError("找不到 openshot-qt-cmd；請用 --openshot-cmd、設定檔 openshot_cmd 或環境變數 OPENSHOT_CMD 指定")
    return cmd


def _run(cmd, args, quiet=False):
    t0 = time.time()
    p = subprocess.run([cmd, "--cli", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if not quiet:
        print(f"[openshot] {' '.join(args[:4])} -> exit {p.returncode} ({time.time() - t0:.1f}s)")
    if p.returncode != 0:
        raise MergeError(f"OpenShot CLI 失敗（exit {p.returncode}）：{(p.stderr or p.stdout).strip()}")
    try:
        return json.loads(p.stdout)
    except ValueError:
        return {"raw": p.stdout}


def _data(res):
    return (res.get("result") or {}).get("data") or {}


# ---- 合法值清單（向 OpenShot 查詢，不寫死） ----
def list_presets(cmd):
    return _run(cmd, ["export", "preset", "list"], quiet=True)["result"]


def list_profiles(cmd):
    res = _run(cmd, ["profile", "list", "--limit", "500"], quiet=True)["result"]
    out = list(res["profiles"])
    while res.get("next_offset"):
        res = _run(cmd, ["profile", "list", "--limit", "500", "--offset", str(res["next_offset"])], quiet=True)["result"]
        out += res["profiles"]
    return out


def _fps(p):
    return p["fps"]["num"] / p["fps"]["den"]


def parse_size(s):
    """'720p' -> (None, 720)；'1280x720' -> (1280, 720)。"""
    m = re.fullmatch(r"(\d+)p", s.strip().lower())
    if m:
        return None, int(m.group(1))
    m = re.fullmatch(r"(\d+)x(\d+)", s.strip().lower())
    if m:
        return int(m.group(1)), int(m.group(2))
    raise MergeError(f"無法解析 --size：{s!r}（例：720p、1080p、1280x720）")


def resolve_profile(profiles, size=None, fps=None, project=None):
    """依尺寸／fps 在 OpenShot 的 profile 目錄中挑出 profile ID。未指定的維度沿用專案（project）。"""
    w, h = parse_size(size) if size else (None, None)
    if h is None and project:
        h = project["height"]
        w = project["width"] if not size else None
    if fps is None and project:
        fps = project["fps"]["num"] / project["fps"]["den"]
    fps = float(fps)
    cands = [p for p in profiles if p["height"] == h and abs(_fps(p) - fps) < 0.01
             and p.get("progressive", True) and p["width"] > p["height"]
             and (w is None or p["width"] == w)]
    # 偏好方形像素
    cands.sort(key=lambda p: (p["pixel_ratio"]["num"] != p["pixel_ratio"]["den"], p["width"]))
    if not cands:
        avail = sorted({(p["height"], round(_fps(p), 2)) for p in profiles if p["width"] > p["height"]})
        raise MergeError(f"找不到 {w or ''}x{h} @ {fps:g} fps 的 profile。用 --list profiles 查看合法值（高度/fps 組合共 {len(avail)} 種）")
    return cands[0]["id"]


def validate_preset(presets, preset):
    for p in presets:
        if p["id"] == preset:
            if not p.get("codecs_available", True):
                raise MergeError(f"preset 在此機器不可用（缺編碼器）：{preset}")
            return p
    raise MergeError(f"未知 preset：{preset}。用 --list presets 查看")


def print_options(what, cmd):
    if what == "presets":
        print(f"{'ID':32} {'格式':5} {'編碼':14} {'low / med / high':28} 可用")
        for p in list_presets(cmd):
            q = p["video_quality"]
            print(f"{p['id']:32} {p['format']:5} {p['video_codec']:14} "
                  f"{(q.get('low') or '-') + ' / ' + (q.get('med') or '-') + ' / ' + (q.get('high') or '-'):28} "
                  f"{'是' if p['codecs_available'] else '否'}")
        print(f"\n--quality 合法值：{', '.join(QUALITIES)}（需搭配 preset；預設 {DEFAULT_PRESET} / {DEFAULT_QUALITY}）")
    else:
        print("--size 可用高度 × --fps 可用值（橫向、progressive）：")
        by = {}
        for p in list_profiles(cmd):
            if p["width"] > p["height"] and p.get("progressive", True):
                by.setdefault(p["height"], set()).add(round(_fps(p), 2))
        for h in sorted(by):
            print(f"  {h}p: {', '.join(f'{f:g}' for f in sorted(by[h]))}")
        print("\n也可用 --profile 直接給完整 profile ID（見 openshot-qt-cmd --cli profile list）。")


# ---- 匯出 ----
def _bar(d):
    pct = d.get("progress", 0) * 100
    fw, tf = d.get("frames_written"), d.get("total_frames")
    n = int(pct / 5)
    s = f"\r[{'#' * n}{'.' * (20 - n)}] {pct:5.1f}%"
    if fw is not None and tf:
        s += f"  {fw}/{tf} frames"
    sys.stdout.write(s + "  ")
    sys.stdout.flush()


def _poll_status(cmd, sid, job, tries=8):
    """status.json 在 Windows 上偶爾被寫入方鎖住（Permission denied，已實測遇到）→ 短暫重試。"""
    for i in range(tries):
        try:
            return _data(_run(cmd, ["--session", sid, "export", "status", job], quiet=True))
        except MergeError as e:
            if i == tries - 1 or "Permission denied" not in str(e):
                raise
            time.sleep(0.3)


# --gpu：由前到後逐一嘗試，第一個真的能匯出的勝出；全失敗則退回 CPU。
# 廠商專屬編碼器優先（通常較快、較穩），通用的 Vulkan 殿後。
GPU_PRESETS = ("builtin:format_mp4_x264_nv", "builtin:format_mp4_h264_amf",
               "builtin:format_mp4_x264_qsv", "builtin:format_mp4_h264_vulkan")


def _attempt(cmd, sid, args, out, poll):
    """跑一次匯出。回傳 (成功?, 最後狀態或錯誤文字)；Ctrl-C 會先取消再往外丟。"""
    job, finished = None, False
    try:
        job = _data(_run(cmd, ["--session", sid, *args], quiet=True)).get("job_id")
        if not job:
            return False, "取不到 job_id"
        while True:
            d = _poll_status(cmd, sid, job)
            _bar(d)
            if d.get("state") in ("completed", "failed", "cancelled"):
                finished = True
                print()
                return d["state"] == "completed", d
            time.sleep(poll)
    except MergeError as e:
        return False, str(e)
    finally:
        if job and not finished:
            try:
                _run(cmd, ["--session", sid, "export", "cancel", job], quiet=True)
            except MergeError:
                pass


def export_project(osp, cmd=None, opts=None, project=None, poll=1.0):
    """opts: {preset, quality, size, fps, profile, gpu}；回傳輸出檔路徑。顯示進度條。"""
    opts = opts or {}
    cmd = find_cmd(cmd)
    osp = Path(osp).resolve()
    quality = opts.get("quality") or DEFAULT_QUALITY
    if quality not in QUALITIES:
        raise MergeError(f"--quality 必須是 {'/'.join(QUALITIES)}，收到 {quality!r}")
    presets = list_presets(cmd)
    explicit = opts.get("preset")
    if explicit:
        validate_preset(presets, explicit)
        plan = [explicit]
    elif opts.get("gpu"):
        usable = {p["id"] for p in presets if p.get("codecs_available")}
        plan = [g for g in GPU_PRESETS if g in usable] + [DEFAULT_PRESET]
    else:
        plan = [DEFAULT_PRESET]
    fmt = {p["id"]: p.get("format", "mp4") for p in presets}
    profile = opts.get("profile")
    if profile and (opts.get("size") or opts.get("fps")):
        raise MergeError("--profile 不能與 --size／--fps 同時使用")
    if not profile and (opts.get("size") or opts.get("fps")):
        profile = resolve_profile(list_profiles(cmd), opts.get("size"), opts.get("fps"), project)

    res = _run(cmd, ["session", "start", "--project", str(osp)])
    sid = (res.get("result") or {}).get("session_id")
    if not sid:
        raise MergeError(f"取不到 session_id：{res}")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    last = None
    try:
        for i, preset in enumerate(plan):
            out = osp.with_name(f"{osp.stem}_{stamp}{'' if i == 0 else f'_try{i + 1}'}.{fmt[preset]}")  # 不覆蓋
            print(f"匯出設定：preset={preset} quality={quality} profile={profile or '專案'}")
            args = ["export", "start", str(out), "--preset", preset, "--quality", quality]
            if profile:
                args += ["--profile", profile]
            t0 = time.time()
            ok, d = _attempt(cmd, sid, args, out, poll)
            if ok:
                print(f"匯出完成，耗時 {time.time() - t0:.1f}s，{d.get('width')}x{d.get('height')} "
                      f"{_fps(d):g}fps，{d.get('total_frames')} frames")
                return out
            last = d
            if i + 1 < len(plan):
                why = d if isinstance(d, str) else (d.get("error") or d.get("message") or d.get("state"))
                print(f"  {preset} 無法使用（{str(why)[:120]}），改試下一個")
        raise MergeError(f"匯出失敗：{last if isinstance(last, str) else json.dumps(last, ensure_ascii=False)}")
    finally:
        try:
            _run(cmd, ["--session", sid, "session", "stop"], quiet=True)
        except MergeError as e:
            print(f"警告：session stop 失敗：{e}")
