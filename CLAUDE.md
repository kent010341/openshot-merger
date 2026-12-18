# CLAUDE.md — openshot-merger

最後更新：2026-12-18。標記：**【已驗證】**＝在使用者機器實際做過；**【文件】**＝官方文件，未實測；**【推測】**＝推論，待驗證。
完整的前期探索紀錄在 `D:\__main__\GoPro\sample_clips\CLAUDE.md`（本檔是精簡版，細節與 demo 檔案請去那邊查，**不要重新探索**）。

## 1. 目的
把多個 OpenShot 專案目錄**依序 append** 成一個新專案：`c = a + b`。原專案不修改。
動機：OpenShot 無法把專案內片段複製到另一專案；要做「clip_foobar = clip_foo + clip_bar」的相依建置（類 CI/CD），
本工具直接操作 `.osp`（JSON），OpenShot 只當渲染器。**不 fork OpenShot。**

## 2. 已決定的設計
- 純 Python CLI，**僅標準庫**（argparse/json/pathlib/shutil/subprocess）。第一版無 GUI。
- 只做 append；輸出為新專案（c = a + b）。不做 `a += b` 就地修改、暫不做「直接輸出影片後刪 temp」（`--export` 為第二階段）。
- 輸入：JSON 設定檔（可重複執行、有順序，相對路徑以設定檔所在資料夾為基準）；CLI 亦可直接列舉目錄＋`-o OUTPUT`。
- inputs 項目**只能是專案目錄**：優先 `<dir>/<dir名>.osp`，否則目錄內唯一 `.osp`，多個則報錯。不展開父目錄。
  理由：.osp 位置是重算素材相對路徑的必要資訊；`*_assets/`（縮圖、waveforms）並非必須跟著走（4.3 會重建），故只「盡力複製」、失敗不致命。
- 輸出已存在則拒絕，除非 `--overwrite`。
- **匯出模式（任一匯出選項）只產生影片**：`<output>.<ext>`（output 同層、同名、無時間戳）；中繼專案建在 `<output 同層>/.<名>_tmp_xxxx/`（與 output 同深度，相對素材路徑才不變），OpenShot 先匯到該暫存目錄再搬出，最後整個刪除。覆蓋舊影片只刪已知影音副檔名的同名檔。
- 設定檔範例：`{"output": "../clip_foobar", "inputs": ["../clip_foo", "../clip_bar"], "export": false}`
- 素材衝突／重疊提示：過於複雜則不做。

## 3. OpenShot 知識（精簡）
### .osp 結構【已驗證】
- 純 JSON。頂層：`id, fps{num,den}, width, height, sample_rate, channels, channel_layout, profile, clips[], effects[], files[], layers[], markers[], history{undo,redo}, version{openshot-qt,libopenshot}` 等。
- `files[]`：每素材一筆（`id, path, duration, has_video/has_audio, image` 縮圖路徑…）。
- `clips[]`：自足，內嵌 `reader`（素材資訊）與 `effects`，以 `file_id` 引用 files。
  關鍵欄位：`file_id, layer, position(時間軸秒), start/end(素材內秒), duration, title, image, scale, volume, channel_filter, has_audio, has_video, ui{audio_data,waveform_token}`。
- 圖層 `layers[]` 的 `number` 為 1000000 的倍數；clip 的 `layer` 填該數值。
- 影音分離＝同素材兩個 clip（影像 clip 第 5 層、音訊 clip 第 4 層，`position/start/end` 相同）。合併時兩者一起平移即可。
- **素材路徑相對於 .osp 所在資料夾**（如 `../../20221008-09/GX010161.MP4`）【已驗證】→ 輸出專案位置不同層時必須重算。

### 合併規則（demo_3 當初做法，OpenShot 4.3 開啟並匯出正常）【已驗證】
- 以第一個專案為底；後續專案 clip 的 `position` 整體加偏移＝目前時間軸終點（max(position+duration)）向上對齊到整數幀（`ceil(t*fps)/fps`）。
- `files` 以 id 合併（demo 無衝突）；縮圖路徑改指向新 assets；新專案 `id` 隨機；`history` 清為 `{"undo":[],"redo":[]}`。
- 兩邊 `layers` 定義相同時直接沿用。

### 4.3 migration（開檔存檔後的差異）【已驗證】
- 新增欄位：頂層 `auto_optimize`、`profile_settings`；clip 的 `location_coordinate_system:"canvas"`、`scale_none_legacy:true`；file 的 `thumbnail_performance`。缺少這些欄位 4.3 會自動補。
- 縮圖路徑改為 `thumbnail/<素材id>/<畫格>.png`；`ui.audio_data` 內嵌陣列改指向 `waveforms/*.wfc`。
- 時間吸附到整數幀（`end/duration` 會微調約數十 ms）。
- **不變**：id 與順序、`position/start/layer`、`reader`、素材路徑、`has_audio/has_video/channel_filter/scale`、`layers`。
- **比對兩專案是否等價**：只比 `file_id/layer/position/start/end` 等穩定欄位，忽略 `version`、新增欄位、縮圖路徑、`ui.*`、`thumbnail_performance`，時間量化到整數幀。**不要比對輸出 mp4 雜湊**（預設用 GPU 編碼，不穩定）。

### OpenShot CLI（4.1 起實驗性；4.3 實測通過）
- Windows 用 `D:\__temp__\OpenShot Video Editor\openshot-qt-cmd.exe --cli <命令>`（`-cmd` 版才有終端輸出）。路徑不要寫死，用參數／設定檔。
- 流程：`session start --project PATH` → 取 `result.session_id` → `export start OUT.mp4 --wait --session ID` → `session stop --session ID`。**永遠明確帶 `--session`**。
- 成功＝stdout JSON `{"ok":true,...}`；失敗＝stderr JSON、結束碼 1。PowerShell 取乾淨文字：`2>&1 | ForEach-Object { "$_" }`。
- **既有輸出檔不會被覆蓋** → 輸出檔名加時間戳。
- **匯出選項合法值**（2026-12-18 實查 4.3）：`export start --help` 有 `--preset/--quality{low,med,high}/--profile/--encoder{auto,software,gpu}/--json/--start-frame/--end-frame/--wait`。
  preset 清單：`export preset list`（68 個，欄位 `id,format,video_codec,video_quality{low,med,high},codecs_available`；用 `codecs_available` 判斷可用）。
  **尺寸與 fps 沒有獨立旗標**，是由 `--profile ID` 決定；profile 目錄：`profile list --limit 500`（423 個），ID 形如 `builtin:01280x0720p0030_16-09`，欄位 `width,height,fps{num,den},pixel_ratio,progressive`。本工具把 `--size/--fps` 解析成 profile ID（排除直式、偏好方形像素）。
  `--quality` 搭 `--preset`；帶明確 preset 時其編碼器優先於 `--encoder`（`format_mp4_x264` 為軟編 libx264，CRF low/med/high=30/23/20）。
  `--profile` 只影響該次匯出，並以 720p/30/med 實測成功（1280x720、1667 frames）。
- **GPU**（2026-12-18 於使用者機器實測）：`--gpu` 依序試 `format_mp4_x264_nv`→`h264_amf`→`x264_qsv`→`h264_vulkan`，最後退回 CPU（`format_mp4_x264`）。
  NVENC 與 QSV 都能用（703 frames：NVENC 5.9s、QSV 12.1s）；AMF 因無 AMD GPU 而 job `failed`（失敗的 job 不留輸出檔）→ 自動換下一個。`codecs_available` 只代表編進去，要實跑才知道能不能用。
  GPU preset 的 low/med/high 是固定位元率（約 1/4/10 Mb/s），與軟編 CRF 不等價。
- **進度**：`export start`（不加 `--wait`）回 `result.data.job_id`；`export status JOB --session ID` 回 `result.data{state(queued/running/completed/failed/cancelled), progress(0~1), frames_written, total_frames}`，完成時另有 `width,height,fps`。本工具輪詢（1 秒）顯示進度條。
  Windows 上輪詢偶爾 `Permission denied ...jobs/<id>/status.json`（寫入方鎖檔）→ 已加重試。
- 取 session id：`session start` 回 `result.session_id`（不在 `data` 下）；其他命令的資料在 `result.data`。
- **`--quality` 必須搭配 `--preset`**，單獨使用會 `invalid_argument`【已驗證】。
- 預設匯出（無選項）：H.264＋AAC、5 Mb/s、專案解析度；55 秒 720p 約 41 秒【已驗證】。
- 文字片段在 CLI 匯出的已知 bug（4.1.1）據稱 4.3 已修，**未實測**。

## 4. 未驗證項目（實作時別當作事實）
- 頂層 `effects`、轉場、`parentObjectId` 的合併行為：demo 都沒有。第一版策略＝原樣保留並印警告。
- id 衝突（files 或 clips）：demo 無衝突；設計為衝突時重編 id 並改寫 `file_id`／`reader` 引用，需以夾具測試。
- 缺少 `location_coordinate_system`／`scale_none_legacy` 的 clip 是否該主動補：未定（4.3 會自補）。
- 素材遺失時匯出行為、大量片段的效能：無資料。
- `scale_none_legacy` 對渲染的影響：目視正常，未逐格比對。

## 5. 相容性檢查
合併前比對 `fps`、`width/height`、`sample_rate`、`channels`；不同則報錯停止，不硬合併。

## 6. 專案結構（已實作）
```
merger.py          薄入口（呼叫 osp_merge.cli.main）
osp_merge/core.py  resolve_osp / merge / rebase_path / map_image / write_project（純函式，可測）
osp_merge/cli.py   argparse、設定檔載入
osp_merge/export.py  OpenShot CLI 匯出（session start → export start --wait → session stop）【未實測，需使用者機器雙擊驗證】
bin/               openshot-merger(.cmd/.ps1/sh)：加進 PATH 即可直接用
tests/test_merge.py  unittest 合成夾具；`python -m unittest discover tests`
```
實作備註：同素材（絕對路徑相同）的 files 去重；id 衝突重編並改寫 file_id／parentObjectId；跨磁碟素材路徑退回絕對路徑；
頂層 `duration` 設為合併後時間軸終點；layers 以 number 取聯集；assets 整個 copytree（盡力）。
已驗證（2026-12-18）：demo_1 + demo_2 合併後 7 個 clip 的 file_id/layer/position/start/end（量化到幀）與 demo_3 完全一致。

## 7. 驗證用真實樣本（唯讀）
`D:\__main__\GoPro\sample_clips\demo_1`、`demo_2`；預期 demo_1 + demo_2 的合併結果與已驗證的 `demo_3.osp` 穩定欄位等價（偏移 23.433333 秒＝703/30）。
素材 `D:\__main__\GoPro\20221008-09\GX0*.MP4` 不在雲端可讀範圍。

## 8. 工作守則
- 回答用繁體中文；先講結論；分清【已驗證】／【文件】／【推測】。
- **不修改 sample_clips 的 demo_1／demo_2 原檔**；測試產物寫到新資料夾。
- 在使用者機器上跑 OpenShot 命令：寫 `.ps1` + `.bat` → 請使用者雙擊 → 讀 log（Claude 端無法直接在那台機器跑 exe）。請使用者做事前先說明做什麼、為什麼、預期結果。
- 腳本輸出檔加時間戳；記錄每個命令的結束碼與耗時。
- 實作過程中新發現（欄位行為、CLI 行為、決策變更）**回寫本檔**，並更新「最後更新」日期。
