# openshot-merger

把多個 OpenShot 專案目錄依序 append 成新專案（c = a + b），原專案不動。僅需 Python 3.8+（標準庫）。

## 安裝
把 `bin/` 加進 `PATH`，即可在任何地方使用 `openshot-merger`（`.cmd`／`.ps1` 給 Windows，無副檔名的 sh 給 Git Bash／Linux／macOS）。

## 用法
```
openshot-merger -c merge.json [--overwrite] [--export]
openshot-merger 專案A目錄 專案B目錄 -o 輸出目錄 [--overwrite] [--export] [--openshot-cmd PATH]
```
設定檔（相對路徑以設定檔所在資料夾為基準）：
```json
{ "output": "../clip_foobar", "inputs": ["../clip_foo", "../clip_bar"], "export": false, "openshot_cmd": "D:/.../openshot-qt-cmd.exe" }
```
- inputs 為專案目錄（含同名 `.osp`），順序即串接順序。
- 輸出：`<output>/<名稱>.osp` 與 `<名稱>_assets/`；已存在需 `--overwrite`。
- `--export`：以 OpenShot CLI 匯出 mp4（檔名加時間戳）；CLI 路徑來自 `--openshot-cmd`、`openshot_cmd` 或環境變數 `OPENSHOT_CMD`。

測試：`python -m unittest discover tests`。設計與 OpenShot 知識見 `CLAUDE.md`。
