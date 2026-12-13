<img src="custom_components/go2rtc_media_player/brand/icon@2x.png" width="128" alt="go2rtc Media Player icon">

# go2rtc Media Player

Home Assistant 自定義整合，將任何支援雙向語音嘅 go2rtc 鏡頭串流變成 **media player**，可以透過鏡頭喇叭播 TTS、Chime TTS、音樂或者任何音訊檔案。全部喺 UI 設定，唔使寫 YAML。

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![CI](https://github.com/Wereling1992/ha-go2rtc-media-player/actions/workflows/ci.yml/badge.svg)](https://github.com/Wereling1992/ha-go2rtc-media-player/actions/workflows/ci.yml)
[![GitHub Release](https://img.shields.io/github/v/release/Wereling1992/ha-go2rtc-media-player)](https://github.com/Wereling1992/ha-go2rtc-media-player/releases)
[![License](https://img.shields.io/github/license/Wereling1992/ha-go2rtc-media-player.svg)](LICENSE)

- **數據源**：你自己嘅 go2rtc 實例（本機網絡，唔經雲端服務）
- **最低 Home Assistant 版本**：2024.1

English documentation: [README.md](README.md).

## 功能

- **UI 設定**：喺 UI 加入 player，之後改名、改串流或者改 codec 都喺 UI 度搞掂。
- **選項有驗證**：儲存前會檢查 go2rtc 連唔連到，同埋同一個串流有冇其他 player 用緊。
- **真實播放狀態**：狀態跟 go2rtc 嘅 producer 清單，唔係淨係睇 API 有冇回 200（詳情見 FAQ）。
- **go2rtc 死咗會 unavailable**：連續三次檢查失敗後 entity 變灰，恢復後自動返嚟。
- **邊度都用得**：`media_player.play_media`、TTS、Chime TTS、Music Assistant 同媒體瀏覽器。
- **用官方 go2rtc API**：用 [Stream to camera](https://go2rtc.org/internal/streams/#stream-to-camera) 端點。

## 安裝

### HACS（推薦）

1. 開 **HACS** → **Integrations**
2. 撳右上面三點（⋮）→ **Custom repositories**
3. 加入以下 repo，類別揀 **Integration**：
   ```
   https://github.com/Wereling1992/ha-go2rtc-media-player
   ```
4. 搜尋 **go2rtc Media Player** 下載
5. 重啟 Home Assistant
6. 去 **設定 → 裝置與服務 → 新增整合** 搜尋 **go2rtc Media Player**

### 手動安裝

1. 下載最新 [Release](https://github.com/Wereling1992/ha-go2rtc-media-player/releases)
2. 將 `custom_components/go2rtc_media_player` 資料夾複製到 Home Assistant 嘅 `config/custom_components/` 目錄
3. 重啟 Home Assistant
4. 喺 UI 加入整合

## 設定

1. 去 **設定 → 裝置與服務**
2. 撳 **+ 新增整合**
3. 搜尋 **go2rtc Media Player**
4. 填好表格：

| 欄位                 | 例子                     | 說明                                     |
|---------------------|--------------------------|------------------------------------------|
| Name                | Front Door Speaker       | 顯示名稱                                  |
| go2rtc stream name  | front_door               | 必須同 go2rtc 入面個名一樣                  |
| Audio codec         | pcma                     | 揀 `pcma`（預設）、`pcmu`、`pcma/8000`、`pcmu/8000` 或 `opus` |
| go2rtc base URL     | http://127.0.0.1:1984    | 淨係當 go2rtc 唔喺同一部機先至要改          |

完成後會有個新 entity，例如 `media_player.front_door_speaker`。之後想改，入去整合撳 **齒輪（options）** 圖示；儲存前會再驗證 go2rtc 同串流先至生效。

## 必要條件

1. [go2rtc](https://github.com/AlexxIT/go2rtc) 運行緊而且連得到
2. 鏡頭串流已經喺 go2rtc 定義好，**而且支援雙向語音**
3. 你知道鏡頭 backchannel 用邊個 audio codec

### 支援嘅鏡頭（例子）

| 品牌／協議                    | 常用 codec             |
|-------------------------------|------------------------|
| Tapo（`tapo://`）              | `pcma`                 |
| Reolink                       | `pcmu/8000` 或 `pcma`  |
| Dahua / Amcrest               | `pcma`                 |
| Hikvision（ISAPI）             | `pcma`                 |
| 一般支援 backchannel 嘅 RTSP   | 睇 go2rtc probe 結果    |

> **Tapo 用户留意**
> 串流**必須**包含 `tapo://` source，淨係 RTSP **唔會**開放 Tapo 鏡頭嘅 backchannel。

## 自動化範例

每朝 8 點透過鏡頭喇叭播一句嘢（entity ID 換做你自己個 player）：

```yaml
automation:
  - alias: "早晨廣播"
    trigger:
      - platform: time
        at: "08:00:00"
    action:
      - service: tts.speak
        target:
          entity_id: media_player.front_door_speaker
        data:
          media_player_entity_id: media_player.front_door_speaker
          message: "早晨"
```

## 故障排除

- **鏡頭冇聲**：開 go2rtc Web UI → 你個串流 → **Info / Probe**，確認有類似 `audio, sendonly, PCMA/8000` 嘅一行；然後喺 go2rtc Web UI 試 **Play Audio**。
- **go2rtc Web UI 播到但 Home Assistant 唔得**：喺 Home Assistant log 搵 `go2rtc_media_player`。

啟用整合 debug logging：

```yaml
logger:
  default: info
  logs:
    custom_components.go2rtc_media_player: debug
```

## 常見問題

### 點解 Home Assistant 冇音量控制？

因為 go2rtc 嘅 stream-to-camera API 根本冇音量參數，
而用 ffmpeg 做軟件音量濾波好容易搞壞鏡頭嘅聲（尤其 Tapo）。

改喺鏡頭自己個 app 度校喇叭音量：

- **Tapo**：Tapo app → 鏡頭設定 → 聲音／喇叭音量
- 其他品牌：廠商 app 或者鏡頭 web UI

Chime TTS 本身都有音量／增益選項，想大聲啲或者細聲啲可以用佢。

### 點解 player 一直顯示「Playing」？

go2rtc 唔會喺檔案播完之後發事件，所以整合改為監察
串流嘅 producer 清單：

- go2rtc 接受咗音源之後，狀態變 **Playing**
- 播放期間，整合每 5 秒查一次 `/api/streams`
- 見到自己個 producer 之後，佢一喺串流度消失就即變 **Idle**
  （前提係之前曾經見到佢出現）
- 如果由頭到尾都見唔到 producer，大約 60 秒後
  會當 fallback 變返 **Idle**
- 你呼叫 `media_player.media_stop` 會即時變 **Idle**，
  之後唔會再變返 **Playing**
- 如果連續三次查詢都連唔到 go2rtc，entity 會變
  **Unavailable**，直到佢有反應為止

所以長檔案，或者 producer 只係短暫出現嘅 go2rtc 版本，
狀態可能會比實際聲長少少。短 TTS 好多時下次查詢前已經播完；
呢個狀態只係接近嘅指標，
唔係逐格準確。

### 播放失敗會點？

如果 go2rtc 拒絕播放請求（HTTP 400 或以上）或者完全連唔到，
`media_player.play_media` 會拋出錯誤，令個 service call 明確失敗。
entity 會先變返 **Idle**，
錯誤亦會寫入 log。

### Tapo 鏡頭冇聲

1. go2rtc 串流**必須**有 `tapo://` source（唔可以淨係 `rtsp://`）
2. 確認 probe 顯示 `audio, sendonly, PCMA/8000`
3. Audio codec 用 `pcma`
4. 有需要就去 Tapo app 嘅 Lab 開 **Third-Party Compatibility**

## 鳴謝

靈感嚟自 [AlexxIT/WebRTC](https://github.com/AlexxIT/WebRTC) 嘅 media_player 平台。
用 go2rtc 嘅公開 Stream-to-camera API。

## 授權

MIT，見 [LICENSE](LICENSE)。
