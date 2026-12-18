import argparse
import json
import sys
from pathlib import Path

from .core import MergeError, load_osp, merge, resolve_osp, write_project


def build_parser():
    ap = argparse.ArgumentParser(
        prog="openshot-merger",
        description="把多個 OpenShot 專案目錄依序 append 成新專案（c = a + b）。")
    ap.add_argument("dirs", nargs="*", help="依序合併的專案目錄（簡易模式，需搭配 -o）")
    ap.add_argument("-c", "--config", help="JSON 設定檔：{output, inputs[], export?, openshot_cmd?}")
    ap.add_argument("-o", "--output", help="輸出專案目錄（輸出 <名稱>/<名稱>.osp）")
    ap.add_argument("--overwrite", action="store_true", help="輸出已存在時覆蓋")
    ap.add_argument("--export", action="store_true", help="合併後用 OpenShot CLI 匯出（下列任一匯出選項也會隱含啟用）")
    ap.add_argument("--preset", help="匯出 preset ID（預設 builtin:format_mp4_x264；--list presets 查看）")
    ap.add_argument("--quality", choices=("low", "med", "high"), help="畫質（預設 med）")
    ap.add_argument("--size", help="輸出尺寸：720p、1080p、1280x720…（預設沿用專案）")
    ap.add_argument("--fps", type=float, help="輸出 fps：30、29.97、60…（預設沿用專案）")
    ap.add_argument("--profile", help="直接指定 OpenShot profile ID（與 --size/--fps 擇一）")
    ap.add_argument("--gpu", action="store_true", help="嘗試 GPU 編碼（自動偵測可用者，失敗退回 CPU）")
    ap.add_argument("--list", choices=("presets", "profiles"), help="列出匯出合法值後結束")
    ap.add_argument("--openshot-cmd", help="openshot-qt-cmd 路徑（或環境變數 OPENSHOT_CMD）")
    return ap


def load_config(path):
    path = Path(path).resolve()
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    base = path.parent
    if "output" not in cfg or not cfg.get("inputs"):
        raise MergeError("設定檔需要 output 與非空的 inputs")
    cfg["output"] = str((base / cfg["output"]).resolve())
    cfg["inputs"] = [str((base / p).resolve()) for p in cfg["inputs"]]
    return cfg


EXPORT_KEYS = ("preset", "quality", "size", "fps", "profile", "gpu")


def run(argv=None):
    a = build_parser().parse_args(argv)
    export = a.export
    cmd = a.openshot_cmd
    if a.list:
        from .export import find_cmd, print_options
        print_options(a.list, find_cmd(cmd))
        return 0
    eopts = {k: getattr(a, k) for k in EXPORT_KEYS if getattr(a, k) not in (None, False)}
    if a.config:
        if a.dirs:
            raise MergeError("--config 與位置參數目錄不能同時使用")
        cfg = load_config(a.config)
        output, inputs = cfg["output"], cfg["inputs"]
        ecfg = cfg.get("export")
        if isinstance(ecfg, dict):
            eopts = {**{k: ecfg[k] for k in EXPORT_KEYS if k in ecfg}, **eopts}
            export = True
        else:
            export = export or bool(ecfg)
        cmd = cmd or cfg.get("openshot_cmd")
        if a.output:
            output = str(Path(a.output).resolve())
    else:
        if not a.dirs or not a.output:
            raise MergeError("請指定 --config，或提供專案目錄與 -o OUTPUT")
        output, inputs = str(Path(a.output).resolve()), [str(Path(d).resolve()) for d in a.dirs]

    out_dir = Path(output)
    out_osp = out_dir / f"{out_dir.name}.osp"
    if out_osp.exists() and not a.overwrite:
        raise MergeError(f"輸出已存在（加 --overwrite 覆蓋）：{out_osp}")
    for i in inputs:
        if Path(i).resolve() == out_dir.resolve():
            raise MergeError(f"輸出目錄不能與輸入相同：{i}")

    projects = []
    for d in inputs:
        p = resolve_osp(d)
        projects.append((p, load_osp(p)))
        print(f"輸入：{p}")
    merged, copies = merge(projects, out_osp)
    write_project(merged, out_osp, copies, overwrite=a.overwrite)
    print(f"已輸出：{out_osp}（{len(merged['clips'])} clips，{merged['duration']:.3f} 秒）")
    if export or eopts:
        from .export import export_project
        print(f"已匯出：{export_project(out_osp, cmd, eopts, merged)}")
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(errors="replace")
        except Exception:
            pass
    try:
        return run(argv)
    except MergeError as e:
        print(f"錯誤：{e}", file=sys.stderr)
        return 1
