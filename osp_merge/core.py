"""核心合併邏輯（僅標準庫）。細節與理由見專案 CLAUDE.md。"""
import copy
import json
import math
import os
import random
import shutil
import string
from pathlib import Path

COMPAT_KEYS = ("fps", "width", "height", "sample_rate", "channels")


class MergeError(Exception):
    pass


def resolve_osp(project_dir):
    """專案目錄 -> .osp 路徑：優先 <dir>/<dir名>.osp，否則唯一 .osp。"""
    d = Path(project_dir)
    if not d.is_dir():
        raise MergeError(f"不是專案目錄：{d}")
    named = d / f"{d.resolve().name}.osp"
    if named.is_file():
        return named
    found = sorted(d.glob("*.osp"))
    if len(found) == 1:
        return found[0]
    if not found:
        raise MergeError(f"目錄內找不到 .osp：{d}")
    raise MergeError(f"目錄內有多個 .osp 且無同名檔，無法判定：{d} ({[p.name for p in found]})")


def load_osp(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def check_compat(base, other, label):
    for k in COMPAT_KEYS:
        if base.get(k) != other.get(k):
            raise MergeError(f"{label} 的 {k} 與底專案不同：{other.get(k)!r} != {base.get(k)!r}")


def fps_of(proj):
    f = proj["fps"]
    return f["num"] / f["den"]


def timeline_end(clips):
    return max((c["position"] + c["duration"] for c in clips), default=0.0)


def align_up_to_frame(t, fps):
    # 浮點誤差容忍：接近整數幀就不進位
    frames = t * fps
    n = round(frames)
    if abs(frames - n) < 1e-6:
        return n / fps
    return math.ceil(frames) / fps


def new_id(used, rng=random):
    alphabet = string.ascii_uppercase + string.digits
    while True:
        i = "".join(rng.choice(alphabet) for _ in range(10))
        if i not in used:
            used.add(i)
            return i


def rebase_path(p, src_dir, out_dir):
    """素材路徑重算：相對路徑以來源 osp 目錄解析，再換算成相對輸出目錄；絕對路徑不動。"""
    if not p or os.path.isabs(p):
        return p
    absolute = os.path.normpath(os.path.join(src_dir, p))
    try:
        return os.path.relpath(absolute, out_dir).replace("\\", "/")
    except ValueError:  # 跨磁碟
        return absolute


def _abs_media(p, src_dir):
    return os.path.normcase(os.path.normpath(p if os.path.isabs(p) else os.path.join(src_dir, p)))


def map_image(p, src_dir, src_assets, out_dir, out_assets_name):
    """縮圖路徑：落在來源 assets 內 -> 改指向新 assets；否則當一般路徑重算。"""
    if not p:
        return p
    absolute = Path(p) if os.path.isabs(p) else Path(os.path.normpath(os.path.join(src_dir, p)))
    try:
        rel = absolute.relative_to(src_assets)
        return f"{out_assets_name}/{rel.as_posix()}"
    except ValueError:
        return rebase_path(p, src_dir, out_dir)


def merge(projects, out_osp, rng=random, warn=print):
    """projects: [(osp_path, data)]；out_osp: 輸出 .osp 路徑。回傳 (新專案 dict, assets 複製清單)。

    assets 複製清單：[(來源 assets 目錄, 目的 assets 目錄)]（由呼叫端決定是否真的複製）。
    """
    if not projects:
        raise MergeError("沒有輸入專案")
    out_osp = Path(out_osp)
    out_dir = out_osp.parent
    assets_name = f"{out_osp.stem}_assets"

    base_path, base = projects[0]
    out = copy.deepcopy(base)
    out["clips"], out["files"] = [], []
    used_clip_ids, used_file_ids = set(), set()
    file_by_key = {}  # 素材絕對路徑 -> 輸出 file id
    copies = []
    fps = fps_of(base)
    offset = 0.0

    for idx, (osp_path, data) in enumerate(projects):
        label = str(osp_path)
        src_dir = Path(osp_path).parent
        src_assets = src_dir / f"{Path(osp_path).stem}_assets"
        if idx > 0:
            check_compat(base, data, label)
            offset = align_up_to_frame(timeline_end(out["clips"]), fps)
            if data.get("markers"):
                warn(f"警告：{label} 的 markers 未合併（未驗證）")
        if data.get("effects"):
            warn(f"警告：{label} 含頂層 effects，原樣保留（未驗證）" if idx == 0
                 else f"警告：{label} 含頂層 effects，未合併（未驗證）")
        if src_assets.is_dir():
            copies.append((src_assets, out_dir / assets_name))

        # files
        file_map = {}
        for f in data.get("files", []):
            f = copy.deepcopy(f)
            key = _abs_media(f["path"], src_dir)
            old = f["id"]
            if key in file_by_key:
                file_map[old] = file_by_key[key]
                continue
            nid = old if old not in used_file_ids else new_id(used_file_ids, rng)
            used_file_ids.add(nid)
            f["id"] = nid
            f["path"] = rebase_path(f["path"], src_dir, out_dir)
            if "image" in f:
                f["image"] = map_image(f["image"], src_dir, src_assets, out_dir, assets_name)
            file_by_key[key] = nid
            file_map[old] = nid
            out["files"].append(f)

        # clips
        clip_map = {}
        new_clips = []
        for c in data.get("clips", []):
            c = copy.deepcopy(c)
            old = c["id"]
            nid = old if old not in used_clip_ids else new_id(used_clip_ids, rng)
            used_clip_ids.add(nid)
            clip_map[old] = nid
            c["id"] = nid
            if c.get("file_id") in file_map:
                c["file_id"] = file_map[c["file_id"]]
            c["position"] = c["position"] + offset
            if "image" in c:
                c["image"] = map_image(c["image"], src_dir, src_assets, out_dir, assets_name)
            r = c.get("reader")
            if isinstance(r, dict):
                if r.get("path"):
                    r["path"] = rebase_path(r["path"], src_dir, out_dir)
                if r.get("image"):
                    r["image"] = map_image(r["image"], src_dir, src_assets, out_dir, assets_name)
            if c.get("effects"):
                warn(f"警告：clip {old} 含 effects，原樣保留（未驗證）")
            new_clips.append(c)
        for c in new_clips:
            p = c.get("parentObjectId")
            if p:
                if p in clip_map:
                    c["parentObjectId"] = clip_map[p]
                else:
                    warn(f"警告：clip {c['id']} 的 parentObjectId={p} 找不到對應 clip（未驗證）")
        out["clips"].extend(new_clips)

        # layers：聯集（以 number 為鍵）
        if idx > 0:
            have = {l.get("number") for l in out.get("layers", [])}
            for l in data.get("layers", []):
                if l.get("number") not in have:
                    out.setdefault("layers", []).append(copy.deepcopy(l))

    out["id"] = new_id(set(), rng)
    out["history"] = {"undo": [], "redo": []}
    out["duration"] = timeline_end(out["clips"])
    return out, copies


def write_project(out, out_osp, copies, overwrite=False):
    out_osp = Path(out_osp)
    out_dir = out_osp.parent
    if out_osp.exists() and not overwrite:
        raise MergeError(f"輸出已存在（加 --overwrite 覆蓋）：{out_osp}")
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_osp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    for src, dst in copies:  # 盡力複製，失敗不致命
        try:
            shutil.copytree(src, dst, dirs_exist_ok=True)
        except OSError as e:
            print(f"警告：複製 assets 失敗（{src}）：{e}")
