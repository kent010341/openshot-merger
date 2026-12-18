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
- 輸出（不匯出時）：`<output>/<名稱>.osp` 與 `<名稱>_assets/`；已存在需 `--overwrite`。
- 匯出：加 `--export`，或給任一匯出選項即隱含啟用。CLI 路徑來自 `--openshot-cmd`、設定檔 `openshot_cmd` 或環境變數 `OPENSHOT_CMD`（或 PATH 上有 `openshot-qt-cmd`）。**匯出模式只產生影片** `<output>.<副檔名>`（與 output 同層、同名，無時間戳；已存在需 `--overwrite`），中繼專案放暫存目錄並於結束後刪除。過程顯示進度條（百分比與 frames）。

| 選項 | 說明 | 預設 |
|---|---|---|
| `--quality low\|med\|high` | 畫質（對應 preset 的 low/med/high） | `med` |
| `--preset ID` | 匯出 preset，例如 `builtin:youtube` | `builtin:format_mp4_x264`（CRF 30/23/20） |
| `--size 720p\|1080p\|1280x720…` | 輸出尺寸 | 沿用專案 |
| `--fps 30\|29.97\|60…` | 輸出 fps | 沿用專案 |
| `--gpu` | 開關。自動依序試 NVENC→AMF→QSV→Vulkan 的 H.264，第一個能匯出的勝出，全失敗退回 CPU（失敗的嘗試只印一行訊息）。與 `--preset` 同用時以 `--preset` 為準 | 關（CPU） |
| `--profile ID` | 直接指定 OpenShot profile（與 size/fps 擇一） | — |
| `--list presets\|profiles` | 向 OpenShot 查詢合法值後結束 | — |

範例：`openshot-merger -c merge.json --size 720p --fps 30 --quality med`

設定檔的 `export` 也可寫成物件：`"export": {"size": "720p", "fps": 30, "quality": "med"}`（命令列選項優先）。

測試：`python -m unittest discover tests`。設計與 OpenShot 知識見 `CLAUDE.md`。
