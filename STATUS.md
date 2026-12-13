# STATUS — go2rtc Media Player

## v1.1.1（2026-12-13）— PLAN §5 Step 6–7：新 logo

用戶批准 PLAN §5 後實作。零程式碼改動：`strings.json`、`translations/`、
`unique_id`、config flow、media_player 全部未郁；`README.md` 未改
（`<img src="icon.png">` 同名替換）；`hacs.json` 未改。

### Step 6 — 換 7 張 PNG（逐位元組複製）

| repo 路徑 | 來源 | 尺寸 | SHA-256 |
|---|---|---|---|
| `custom_components/go2rtc_media_player/brand/icon.png` | `icon-256.png` | 256×256 | `4c080097…b6e7` |
| `custom_components/go2rtc_media_player/brand/icon@2x.png` | `icon-512.png` | 512×512 | `80cebc87…a755df` |
| `custom_components/go2rtc_media_player/brand/logo.png` | `icon-256.png` | 256×256 | `4c080097…b6e7` |
| `custom_components/go2rtc_media_player/brand/logo@2x.png` | `icon-512.png` | 512×512 | `80cebc87…a755df` |
| `custom_components/go2rtc_media_player/icon.png` | `icon-256.png` | 256×256 | `4c080097…b6e7` |
| 根目錄 `icon.png` | `icon-256.png` | 256×256 | `4c080097…b6e7` |
| 根目錄 `logo.png` | `icon-512.png` | 512×512 | `80cebc87…a755df` |

完整 SHA-256：

```
4c0800976f70e7217332d66881d5e901542225398e81b1df2fcf39ce31c7b6e7  icon-256 組（4 個 256×256）
80cebc87d279d8327abbf193d467d0c2820f9d639bf975512a33150ec1a755df  icon-512 組（3 個 512×512）
```

- 來源：`/Users/ericpoondsi/OpenBot/Shared/go2rtc-brand-v111/`
- `cp` 逐位元組複製，冇 resize；`shasum -a 256` 來源同目的地全部一致
- `sips` 逐個核對尺寸，7 張全合 PLAN §5 表格

### Step 7 — 版本＋終掃

- `manifest.json`：`1.1.0` → `1.1.1`
- `hacs.json` 維持 `2024.1.0`，未改
- pytest：三個本機環境各 25 passed（HA 2024.1/py3.11、2024.3/py3.12、2026.12/py3.15）
- `ruff check .`：All checks passed

### Commit

- `d98367d`：8 files changed（7 PNG ＋ manifest），零 `.py`／strings 改動
- 本地 commit，未 push；push／tag `v1.1.1`／release 等 Reviewer PASS 後由 Planner 問用戶
- hassfest 0 個 BRAND_IMAGES WARNING 需由 Reviewer 代跑（本機 Docker daemon 未啟動）

## v1.1.0（2026-12-12）— PLAN Step 1–5

基線：`v1.0.1`（commit `a06872c`）。目標：options flow 兼容 HA 2024.1、
播放狀態跟 go2rtc producer、CI／測試、brand 圖、hygiene。
Entity `unique_id` 仍然係 `entry.entry_id`（有測試鎖住）；舊 entry 零 migration。

### Commit 一覽

| Commit | Step | 內容 |
|---|---|---|
| `b8ca350` | 1 | config／options flow 兼容 2024.1、`entry.options`、重複 stream／連線檢查、title 同 config-entry `unique_id` 同步 |
| `ac63bc5` | 2 | 播放狀態機：producer 觀測、60 秒上限、stop 鎖定、availability、POST 失敗 raise |
| `f72b2cb` | 3 | `pyproject.toml`、`requirements_test.txt`、25 個測試、CI matrix、manifest `1.1.0` |
| `2c166f9` | 4 | 4 個 brand PNG（逐位元組）、README icon／CI badge／FAQ／Features |
| `2016ecb` | 5 | 刪 `hass.data` 死資料 |

`origin/main` 已由 `a06872c` 快進到 `2016ecb`（見下面「Push」）。冇 tag、冇 release。

### Step 1 — Config／Options Flow

- `options_flow` 唔再讀 `self.config_entry`（HA 2024.4 先有）。照
  `ha-mtr-line-status` 做法：factory 注入 `_entry`，`_options_entry` property
  優先回傳注入值，舊版先 fallback。
- 選項存入 `entry.options`；讀取一律 `{**entry.data, **entry.options}`，
  舊 data-only entry 零 migration。
- 儲存前驗證：`validate_go2rtc` 連線檢查；`_unique_id_in_use` 檢查同 domain
  其他 entry 有冇同一個 `{url}_{stream}`；失敗回 form error，唔寫入。
- 成功儲存會 `async_update_entry(..., title=name, unique_id=f"{url}_{stream}")`，
  卡片標題同 config-entry `unique_id` 同步。Entity `unique_id` 冇郁。
- `strings.json` 同 `translations/en.json` 加 `options.step.init` 同
  `options.error.cannot_connect`／`already_configured`，兩份內容一致（有測試）。

Commit：`b8ca350`（4 files，+71/−11）。

### Step 2 — 播放狀態

- 每 5 秒 poll `GET /api/streams`（playing）／30 秒（idle），用
  `async_call_later`；unload／`async_will_remove_from_hass` 會 cancel。
- 只認自己嘅 producer：producer `url` 等於 POST 嘅 `src`，或包含媒體 URL。
  - 見過自己 producer → 之後消失 → 即時 idle（唔等 60 秒）。
  - 一直見唔到自己 producer → 維持 playing 到 60 秒上限先 idle。
  - producer 冇 `url`、body 唔係 dict、`producers` 格式怪 → 降級行 60 秒上限，唔炸。
- `stop` 後清空 `_src`／`_seen_producer`；之後 poll 見到舊 producer 都唔會返 playing。
- 連續 3 次 poll 失敗 → `available = False`；一次成功 → 回復 `True`。
- POST ≥ 400 或 exception：先寫 idle，再 raise `HomeAssistantError`
  （service call 會失敗）。成功 POST 先轉 playing。
- 間隔同門檻全部放 `const.py`，唔入 options。

Commit：`ac63bc5`（2 files，+168/−30）。

### Step 3 — CI＋測試

- `tests/test_config_flow.py`（8 個）＋ `tests/test_media_player.py`（17 個），
  純 pytest＋手寫 fake（FakeHass／FakeSession／FakeScheduler），冇用
  `pytest-homeassistant-custom-component`。
- 覆蓋 PLAN 要求：config create／duplicate abort／cannot_connect；options
  保存／重複／連線 error／title＋config-entry unique_id 同步／data-only 舊 entry／
  options 優先；play 成功／400 raise／exception raise／media_source resolve／
  producer 消失／未見 producer 60 秒／stop 後唔復活／availability 3 次門檻／
  壞 body 降級／冇 `url` 嘅 producer／unload cancel；`translations == strings`；
  entity `unique_id == entry.entry_id`。
- `pyproject.toml`：ruff `target-version = "py311"`、pytest `asyncio_mode=auto`。
- CI matrix（`.github/workflows/ci.yml`）：

| Job | Python | Home Assistant |
|---|---|---|
| pytest | 3.13 | `>=2024.4.0,<2026.3.0` |
| pytest | 3.14 | `>=2026.3.0` |
| pytest-oldest-ha | 3.11 | `==2024.1.0` |
| ruff | 3.12 | — |
| hassfest | action | — |
| hacs | action（integration） | — |

本地實測：

```
Python 3.11 + HA 2024.1.0：25 passed
Python 3.12 + HA 2024.3.0：25 passed
Python 3.15 + HA 2026.12（hkpublictransport venv）：25 passed
ruff check .：All checks passed!
```

CI（run `48979654225`，commit `2016ecb`）：6 個 job 全部 success —
`pytest (python 3.13)`、`pytest (python 3.14)`、`pytest (HA 2024.1, python 3.11)`、
`ruff`、`hassfest`、`hacs`。hassfest success 代表 0 個 BRAND_IMAGES warning。

Commit：`f72b2cb`（7 files，+847/−2）。

### Step 4 — Brand 圖＋README

| 目的 | 尺寸 | SHA-256 |
|---|---|---|
| `custom_components/go2rtc_media_player/brand/icon.png` | 256×256 | `e168bbea…db00c` |
| `custom_components/go2rtc_media_player/brand/logo.png` | 256×256 | `e168bbea…db00c` |
| `custom_components/go2rtc_media_player/icon.png` | 256×256 | `e168bbea…db00c` |
| 根目錄 `icon.png` | 256×256 | `e168bbea…db00c` |

完整 SHA-256（來源同四個目的完全相同）：

```
e168bbea89f5683de76811318c6f56323455e3f0e9468afc45946645222db00c
```

- 四個檔案用 `cp` 逐位元組複製，冇 resize。`sips` 核對四個都係 256×256。
- 冇郁 `brand/icon@2x.png`、`brand/logo@2x.png`、根目錄 `logo.png`。
- README：頂部 `<img src="icon.png" width="128">`（根目錄圖）；HACS badge 後加
  CI badge；原有 release／license badge 保留。
- README Features 加 producer 狀態、availability、options 驗證。
- FAQ「Why does the player stay on Playing?」改寫成 Step 2 真實行為（見 producer
  消失先 idle、未見 60 秒上限、stop 後唔返 playing、3 次失敗 unavailable），
  另加「What happens when playback fails?」講 service call 會 raise。
- 冇加任何 HA 介面截圖。

Commit：`2c166f9`（5 files，+32/−8）。

### Step 5 — 版本＋Hygiene

- 刪 `__init__.py` 嘅 `hass.data.setdefault`、`hass.data[DOMAIN][entry.entry_id]`
  同 unload `pop`；同時移除已無用嘅 `DOMAIN` import。
- `grep -rn "hass.data" custom_components` → 零結果。
- `manifest.json` `version = "1.1.0"`；`hacs.json` 維持 `"2024.1.0"` 未改。
- 終掃：ruff clean、三個本機 HA 版本 25 passed（見 Step 3）。

Commit：`2016ecb`（1 file，+2/−10）。

### Push 狀態

- 已 push：`a06872c..2016ecb`（5 個 commit）到 `origin/main`。
  原因：PLAN §2 Step 3 准許 push 一次驗 CI；冇 tag、冇 release、冇改 git config。
- CI run：<https://github.com/Wereling1992/ha-go2rtc-media-player/actions/runs/48979654225>
- 其餘（tag／GitHub release）留待 Planner 問用戶批准。

### 偏差／注意

1. **版本 bump 時機**：`manifest.json` 在 Step 3 commit（`f72b2cb`）已升到
   `1.1.0`，唔係 Step 5 才升。原因：AGENTS 要求每次改檔都 bump，而整個
   release 目標版本就係 `1.1.0`；Step 5 只核對，冇再改。最終結果同 PLAN 一致。
2. **新增 `.gitignore`**（PLAN 冇列）：排除 `__pycache__`、`.pytest_cache`、
   `.venv`，避免測試產物入 commit。
3. **本機最新版測試用 Python 3.15 ＋ HA 2026.12**（現成 venv）；CI 用 PLAN
   指定嘅 3.14 ＋ HA 2026.3，兩者都綠。
4. **未對真 go2rtc 實測**（PLAN §4 開放問題）：本機 `127.0.0.1:1984` 冇
   go2rtc。producer `url` 對唔上時會行 60 秒上限，唔會錯報 idle。
5. **Push 捆綁**：Step 3 嘅 CI 驗證 push 已包含 Step 4／5 commit，所以
   `origin/main` 一次過有齊五個 commit；冇額外 push。
