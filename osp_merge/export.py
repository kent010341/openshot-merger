"""以 OpenShot CLI 匯出（第二階段）。命令流程見專案 CLAUDE.md §3。"""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from .core import MergeError


def find_cmd(explicit=None):
    cmd = explicit or os.environ.get("OPENSHOT_CMD") or shutil.which("openshot-qt-cmd")
    if not cmd:
        raise MergeError("找不到 openshot-qt-cmd；請用 --openshot-cmd、設定檔 openshot_cmd 或環境變數 OPENSHOT_CMD 指定")
    return cmd


def _run(cmd, args):
    t0 = time.time()
    p = subprocess.run([cmd, "--cli", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    dt = time.time() - t0
    print(f"[openshot] {' '.join(args[:4])} -> exit {p.returncode} ({dt:.1f}s)")
    if p.returncode != 0:
        raise MergeError(f"OpenShot CLI 失敗（exit {p.returncode}）：{(p.stderr or p.stdout).strip()}")
    try:
        return json.loads(p.stdout)
    except ValueError:
        return {"raw": p.stdout}


def export_project(osp, cmd=None):
    cmd = find_cmd(cmd)
    osp = Path(osp).resolve()
    out = osp.with_name(f"{osp.stem}_{time.strftime('%Y%m%d_%H%M%S')}.mp4")  # 不覆蓋，加時間戳
    res = _run(cmd, ["session", "start", "--project", str(osp)])
    sid = (res.get("result") or {}).get("session_id")
    if not sid:
        raise MergeError(f"取不到 session_id：{res}")
    try:
        _run(cmd, ["--session", sid, "export", "start", str(out), "--wait"])
    finally:
        try:
            _run(cmd, ["--session", sid, "session", "stop"])
        except MergeError as e:
            print(f"警告：session stop 失敗：{e}")
    return out
