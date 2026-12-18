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
    ap.add_argument("--export", action="store_true", help="合併後用 OpenShot CLI 匯出 mp4")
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


def run(argv=None):
    a = build_parser().parse_args(argv)
    export = a.export
    cmd = a.openshot_cmd
    if a.config:
        if a.dirs:
            raise MergeError("--config 與位置參數目錄不能同時使用")
        cfg = load_config(a.config)
        output, inputs = cfg["output"], cfg["inputs"]
        export = export or bool(cfg.get("export"))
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
    if export:
        from .export import export_project
        print(f"已匯出：{export_project(out_osp, cmd)}")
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
