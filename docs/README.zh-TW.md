<div align="center">

<img src="images/logo.webp" alt="AzurPilot Logo" width="360">

# AzurPilot

**全功能《碧藍航線》自動化助手 · 大型作戰侵蝕循環 · WebUI / TUI / MCP 多端協同**

基於 [AzurLaneAutoScript](https://github.com/LmeSzinc/AzurLaneAutoScript) 持續演化，整合多社群分支、現代前後端架構與 AI 輔助工具鏈；透過 ADB / uiautomator2 驅動 Android 模擬器或實機，以 OpenCV 影像比對與多後端 OCR 自動完成全服遊戲任務（支援 CN / EN / JP / TW 四服）。

<p align="center">
  <a href="../README.md">简体中文</a> |
  <b>繁體中文</b> |
  <a href="README.en.md">English</a> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.ko.md">한국어</a>
</p>

---

<!-- 核心環境與架構標籤組 -->
<p align="center">
  <a href="../LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-blue.svg?style=flat-square" alt="License: GPL-3.0"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.14.6%2B-3776AB.svg?style=flat-square&logo=python&logoColor=white" alt="Python 3.14.6+"></a>
  <a href="https://github.com/astral-sh/uv"><img src="https://img.shields.io/badge/Packaging-uv-DE5FE9.svg?style=flat-square" alt="Packaging: uv"></a>
  <a href="https://react.dev/"><img src="https://img.shields.io/badge/WebUI-React%2019%20%2B%20Vite-61DAFB.svg?style=flat-square&logo=react&logoColor=black" alt="WebUI: React 19 + Vite"></a>
  <a href="https://textual.textualize.io/"><img src="https://img.shields.io/badge/TUI-Textual-181717.svg?style=flat-square" alt="TUI: Textual"></a>
  <img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84.svg?style=flat-square" alt="Servers: CN | EN | JP | TW">
</p>

<!-- 視覺識別與擴展能力標籤組 -->
<p align="center">
  <img src="https://img.shields.io/badge/Vision-OpenCV%20%7C%20RapidOCR%20%7C%20NCNN-5C3EE8.svg?style=flat-square&logo=opencv&logoColor=white" alt="Vision">
  <img src="https://img.shields.io/badge/Runtime-ONNX%20%7C%20WindowsML-0078D6.svg?style=flat-square" alt="ONNX / WindowsML">
  <a href="modules/entry/mcp-server.md"><img src="https://img.shields.io/badge/MCP-25%20Tools%20(SSE)-00875a.svg?style=flat-square" alt="MCP: 25 Tools"></a>
  <img src="https://img.shields.io/badge/AI%20Diag-OpenAI%20SDK-412991.svg?style=flat-square" alt="AI Diagnostics">
  <img src="https://img.shields.io/badge/Tunnel-Cloudflare-F38020.svg?style=flat-square&logo=cloudflare&logoColor=white" alt="Cloudflare Tunnel">
  <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></a>
</p>

<!-- 儲存庫動態與社群指標標籤組 -->
<p align="center">
  <a href="https://github.com/wess09/AzurPilot/stargazers"><img src="https://img.shields.io/github/stars/wess09/AzurPilot?style=flat-square&color=f5a623&label=Stars" alt="Stars"></a>
  <a href="https://github.com/wess09/AzurPilot/network/members"><img src="https://img.shields.io/github/forks/wess09/AzurPilot?style=flat-square&color=58a6ff&label=Forks" alt="Forks"></a>
  <a href="https://github.com/wess09/AzurPilot/issues"><img src="https://img.shields.io/github/issues/wess09/AzurPilot?style=flat-square&color=d73a49&label=Issues" alt="Open Issues"></a>
  <a href="https://github.com/wess09/AzurPilot/issues-pr"><img src="https://img.shields.io/github/issues-pr/wess09/AzurPilot?style=flat-square&color=ffb703&label=Pull%20Requests" alt="Pull Requests"></a>
  <a href="https://github.com/wess09/AzurPilot/commits/dev"><img src="https://img.shields.io/github/last-commit/wess09/AzurPilot?style=flat-square&color=586069&label=Last%20Commit" alt="Last Commit"></a>
  <a href="https://github.com/wess09/AzurPilot/graphs/commit-activity"><img src="https://img.shields.io/github/commit-activity/m/wess09/AzurPilot?style=flat-square&color=8957e5&label=Commit%20Activity" alt="Commit Activity"></a>
</p>

<p align="center">
  <a href="#工程總覽與指標">工程總覽</a> •
  <a href="#介面預覽">介面預覽</a> •
  <a href="#關聯生態工程">關聯生態</a> •
  <a href="#核心特性">核心特性</a> •
  <a href="#系統架構全景">系統架構</a> •
  <a href="#環境規格與相容性">環境規格</a> •
  <a href="#快速開始">快速開始</a> •
  <a href="#使用前設定">使用前設定</a> •
  <a href="#mcp-服務">MCP 服務</a> •
  <a href="#研發活躍度">研發活躍</a> •
  <a href="#star-增長趨勢">增長趨勢</a> •
  <a href="#技術棧與開發指南">技術棧</a> •
  <a href="#社群生態與支援">社群支援</a>
</p>

</div>

---

## 工程總覽與指標

<table width="100%">
  <thead>
    <tr>
      <th colspan="4" align="left">
        <img src="https://img.shields.io/badge/Project%20Overview-AzurPilot-181717?style=flat-square&logo=github&logoColor=white" alt="Overview">
        <b>工程核心運行與研發指標</b>
      </th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="25%"><b>開源授權條款</b><br><a href="../LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square" alt="GPL-3.0"></a></td>
      <td width="25%"><b>Python 執行環境</b><br><img src="https://img.shields.io/badge/Python-3.14.6%2B%20%2B%20uv-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python Runtime"></td>
      <td width="25%"><b>控制台介面</b><br><img src="https://img.shields.io/badge/WebUI-React%2019%20%7C%20TUI-61DAFB?style=flat-square&logo=react&logoColor=black" alt="WebUI"></td>
      <td width="25%"><b>自動化驗證</b><br><a href="https://github.com/wess09/AzurPilot/actions"><img src="https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="CI Status"></a></td>
    </tr>
    <tr>
      <td width="25%"><b>程式碼庫體積</b><br><img src="https://img.shields.io/github/repo-size/wess09/AzurPilot?style=flat-square&color=586069" alt="Repo Size"></td>
      <td width="25%"><b>主要開發語言</b><br><img src="https://img.shields.io/github/languages/top/wess09/AzurPilot?style=flat-square&color=3776AB" alt="Top Language"></td>
      <td width="25%"><b>支援遊戲伺服器</b><br><img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84?style=flat-square" alt="Servers"></td>
      <td width="25%"><b>預設服務連接埠</b><br><img src="https://img.shields.io/badge/Port-25548%20%7C%20MCP%2022268-00875a?style=flat-square" alt="Ports"></td>
    </tr>
    <tr>
      <td colspan="4">
        <b>快速操作快捷入口：</b>
        <a href="https://azurpilot.com/"><img src="https://img.shields.io/badge/Web-AzurPilot%20官網-0052cc?style=flat-square&logo=google-chrome&logoColor=white" alt="Website"></a>
        <a href="https://azurpilot.com/download.html"><img src="https://img.shields.io/badge/Download-取得各平台用戶端-28a745?style=flat-square&logo=github&logoColor=white" alt="Download"></a>
        <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://img.shields.io/badge/Wiki-Ask%20DeepWiki-6366F1?style=flat-square" alt="Ask DeepWiki"></a>
        <a href="https://join.nanoda.work/#/"><img src="https://img.shields.io/badge/QQ-加入交流群-d73a49?style=flat-square&logo=tencent-qq&logoColor=white" alt="QQ Group"></a>
        <a href="https://github.com/wess09/AzurPilot/issues/new/choose"><img src="https://img.shields.io/badge/Issue-提交問題回報-f5a623?style=flat-square&logo=githubissues&logoColor=white" alt="New Issue"></a>
        <a href="https://github.com/wess09/AzurPilot/pulls"><img src="https://img.shields.io/badge/PR-參與程式碼共建-6f42c1?style=flat-square&logo=git&logoColor=white" alt="Pull Request"></a>
      </td>
    </tr>
  </tbody>
</table>

---

<table width="100%">
  <tr>
    <td width="70%" valign="middle">
      <img src="https://img.shields.io/badge/AI%20Doc-DeepWiki-6366F1?style=flat-square" alt="DeepWiki Tag"><br>
      <h3>Ask DeepWiki 程式碼庫智慧問答</h3>
      <p>想了解排程器迴圈、大型作戰智慧規劃、WebSocket 通訊協定、MCP 工具契約或模組文件位置？直接向已索引本儲存庫的 DeepWiki 提問，快速取得架構解析與原始碼導引；亦可查閱專案內的 <a href="modules/README.md">模組文件索引</a>。</p>
      <div>
        <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></a>
        <a href="modules/README.md"><img src="https://img.shields.io/badge/Docs-模組文件索引-0052cc?style=flat-square" alt="Module Docs"></a>
      </div>
    </td>
    <td width="30%" align="center" valign="middle">
      <a href="https://deepwiki.com/wess09/AzurPilot">
        <img src="https://img.shields.io/badge/Ask%20DeepWiki-AI%20Chat-6366F1?style=for-the-badge&logoColor=white" alt="Ask DeepWiki"><br><br>
        <img src="https://img.shields.io/badge/Knowledge%20Base-Indexed-brightgreen?style=flat-square" alt="Indexed">
      </a>
    </td>
  </tr>
</table>

<table width="100%">
  <tr>
    <td width="70%" valign="middle">
      <h3>如果 AzurPilot 為你帶來了便利</h3>
      <p>本專案核心改進與新架構大量由 AI 輔助編寫（VibeCoding），難免仍有邊界問題，誠摯歡迎透過 Issue 回報或直接提交 Pull Request 共同修正！如果專案對你有幫助，歡迎點亮右側 Star。</p>
      <div>
        <a href="https://github.com/wess09/AzurPilot/stargazers"><img src="https://img.shields.io/github/stars/wess09/AzurPilot?style=for-the-badge&color=f5a623&logo=github&logoColor=white" alt="Star on GitHub"></a>
        <a href="https://github.com/wess09/AzurPilot/network/members"><img src="https://img.shields.io/github/forks/wess09/AzurPilot?style=for-the-badge&color=6f42c1&logo=github&logoColor=white" alt="Fork on GitHub"></a>
        <a href="https://github.com/wess09/AzurPilot/pulls"><img src="https://img.shields.io/badge/PR-Welcome-28a745?style=for-the-badge&logo=git&logoColor=white" alt="PR Welcome"></a>
      </div>
    </td>
    <td width="30%" align="center" valign="middle">
      <a href="https://github.com/wess09/AzurPilot">
        <img src="https://img.shields.io/badge/Star%20Project-Click%20To%20Star-f5a623?style=for-the-badge&logo=github&logoColor=white" alt="Star Project Now"><br><br>
        <img src="https://img.shields.io/badge/Status-Actively%20Maintained-brightgreen?style=flat-square" alt="Actively Maintained">
      </a>
    </td>
  </tr>
</table>

---

## 介面預覽

<div align="center">
  <img src="images/GUI.png" alt="AzurPilot WebUI 主頁預覽" width="800">
  <p><b>WebUI 運行總覽</b> · 支援多實例排程、即時資源看板、AI 錯誤診斷日誌、統計圖表與多套明暗/毛玻璃主題</p>
  <p>
    <img src="https://img.shields.io/badge/Themes-Modern%20Light%20%7C%20Dark%20%7C%20Minimal-0052cc?style=flat-square" alt="Themes">
    <img src="https://img.shields.io/badge/Material-Glass%20%7C%20Plain-6366F1?style=flat-square" alt="Material">
    <img src="https://img.shields.io/badge/Default%20URL-127.0.0.1%3A25548-28a745?style=flat-square" alt="Default URL">
  </p>
</div>

---

## 關聯生態工程

本專案與跨平台啟動器、行動端執行環境及社群專案緊密協同，生態矩陣如下：

<table width="100%">
  <tr>
    <td width="33%" valign="top">
      <div align="center">
        <a href="https://github.com/wess09/AzurPilot">
          <img src="https://img.shields.io/badge/Repository-AzurPilot-181717?style=for-the-badge&logo=github&logoColor=white" alt="AzurPilot">
        </a>
      </div>
      <br>
      <b>核心自動化引擎 (目前專案)</b>
      <p>全功能《碧藍航線》自動化腳本核心，整合 WebUI、Textual TUI、MCP SSE 服務、視覺識別引擎與多維度資料統計。</p>
      <hr>
      <div>
        <img src="https://img.shields.io/badge/Python-3.14.6%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
        <img src="https://img.shields.io/badge/WebUI-React%2019-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React">
        <img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square" alt="GPL-3.0">
      </div>
    </td>
    <td width="33%" valign="top">
      <div align="center">
        <a href="https://github.com/wess09/AzurPilotLauncher">
          <img src="https://img.shields.io/badge/Repository-AzurPilotLauncher-181717?style=for-the-badge&logo=github&logoColor=white" alt="AzurPilotLauncher">
        </a>
      </div>
      <br>
      <b>跨平台桌面啟動器</b>
      <p>基於 Tauri 2 + Rust 建置的 Windows / macOS / Linux 原生桌面啟動器，內建 uv 與 Python 3.14.x 一鍵部署與更新管理（亦維護過 <a href="https://github.com/wess09/alas-launcher">alas-launcher</a>）。</p>
      <hr>
      <div>
        <img src="https://img.shields.io/badge/Framework-Tauri%202-24C8DB?style=flat-square" alt="Tauri 2">
        <img src="https://img.shields.io/badge/Language-Rust-DEA584?style=flat-square&logo=rust&logoColor=white" alt="Rust">
        <img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square" alt="GPL-3.0">
      </div>
    </td>
    <td width="33%" valign="top">
      <div align="center">
        <a href="https://github.com/wess09/AzurPilot-for-Android">
          <img src="https://img.shields.io/badge/Repository-AzurPilot--for--Android-181717?style=for-the-badge&logo=github&logoColor=white" alt="AzurPilot-for-Android">
        </a>
      </div>
      <br>
      <b>Android 行動端執行環境</b>
      <p>透過內建 Ubuntu 24.04 + PRoot 實現手機端免 Root 運作，支援背景虛擬螢幕無感掛機、全域懸浮窗、獨立 NPU OCR 加速與 SharedMemory 截圖。</p>
      <hr>
      <div>
        <img src="https://img.shields.io/badge/Host-Kotlin%20Compose-7F52FF?style=flat-square&logo=kotlin&logoColor=white" alt="Kotlin">
        <img src="https://img.shields.io/badge/Container-PRoot%20Ubuntu-E95420?style=flat-square&logo=ubuntu&logoColor=white" alt="PRoot">
        <img src="https://img.shields.io/badge/License-AGPL--3.0-blue?style=flat-square" alt="AGPL-3.0">
      </div>
    </td>
  </tr>
  <tr>
    <td width="33%" valign="top">
      <div align="center">
        <a href="https://github.com/LmeSzinc/AzurLaneAutoScript">
          <img src="https://img.shields.io/badge/Upstream-AzurLaneAutoScript-181717?style=for-the-badge&logo=github&logoColor=white" alt="ALAS">
        </a>
      </div>
      <br>
      <b>上游奠基專案 (ALAS)</b>
      <p>AzurLaneAutoScript 原版儲存庫，《碧藍航線》視覺識別框架與狀態迴圈範式的起源，本專案的自動化基座由此演進。</p>
      <hr>
      <div>
        <img src="https://img.shields.io/badge/Upstream-ALAS-0052cc?style=flat-square" alt="ALAS">
        <img src="https://img.shields.io/badge/Vision-OpenCV-5C3EE8?style=flat-square" alt="OpenCV">
        <img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square" alt="GPL-3.0">
      </div>
    </td>
    <td width="33%" valign="top">
      <div align="center">
        <a href="https://github.com/nnieie/AzurPilot">
          <img src="https://img.shields.io/badge/Community-Derived%20Forks-403294?style=for-the-badge&logo=github&logoColor=white" alt="Derived Forks">
        </a>
      </div>
      <br>
      <b>社群多平台與在地化分支</b>
      <p>• <a href="https://github.com/nnieie/AzurPilot">AzurPilot 樹莓派版</a>：面向樹莓派 / Termux 實機的 CN 部署適配。<br>• <a href="https://github.com/AliceLiddell01/AzurPilot-private-Ru">AzurPilot-private-Ru</a>：精簡外部網路相依並支援受控更新的俄語個人分支。</p>
      <hr>
      <div>
        <img src="https://img.shields.io/badge/Target-Raspberry%20Pi%20%2F%20Termux-de350b?style=flat-square" alt="Raspberry Pi">
        <img src="https://img.shields.io/badge/Variant-Russian%20Edition-blue?style=flat-square" alt="RU Variant">
      </div>
    </td>
    <td width="33%" valign="top">
      <div align="center">
        <a href="https://github.com/lajiovo/PerseusAutoScript">
          <img src="https://img.shields.io/badge/Ecosystem-Ops%20%26%20Mobile%20Clients-00875a?style=for-the-badge&logo=github&logoColor=white" alt="Ops and Clients">
        </a>
      </div>
      <br>
      <b>維運工具與行動端閘道</b>
      <p>• <a href="https://github.com/lajiovo/PerseusAutoScript">PerseusAutoScript</a>：面向 AzurPilot 的綜合維運工具庫（背景靜默、閉環自癒、多端推播）。<br>• <a href="https://github.com/syyxl3111/AzurRem">AzurRem</a>：Kotlin + Jetpack Compose 重寫的原生安卓用戶端與 PC 閘道。</p>
      <hr>
      <div>
        <img src="https://img.shields.io/badge/Ops-Self--Healing-00875a?style=flat-square" alt="Ops">
        <img src="https://img.shields.io/badge/Client-Kotlin%20Compose-7F52FF?style=flat-square" alt="AzurRem">
      </div>
    </td>
  </tr>
</table>

---

## 核心特性

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模組-全玩法排程-0052cc?style=flat-square" alt="Tag"><br>
      <h3>全自動戰役與港區日常</h3>
      <p>完整支援主線/困難/共鬥/SP/EX/作戰檔案地圖自律推進與心情控制，並涵蓋委託、科研、後宅、戰術學院、商店採購、一鍵退役、島嶼經營（Island）與私密宿舍。</p>
      <div>
        <img src="https://img.shields.io/badge/戰役-主線%20%7C%20活動%20%7C%20檔案-blue?style=flat-square" alt="Campaign">
        <img src="https://img.shields.io/badge/港區-委託%20%7C%20科研%20%7C%20退役-teal?style=flat-square" alt="Daily">
        <img src="https://img.shields.io/badge/拓展-島嶼%20%7C%20私密宿舍-orange?style=flat-square" alt="Island">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模組-大型作戰-00875a?style=flat-square" alt="Tag"><br>
      <h3>大型作戰（Operation Siren）智慧循環</h3>
      <p>自動執行侵蝕海域壓制、隱秘/深淵海域挑戰、餘燼信標（Meta Showdown）、港口商店輪詢補給與智慧行動力規劃，兼顧低損巡航與高收益刷取。</p>
      <div>
        <img src="https://img.shields.io/badge/玩法-侵蝕循環%20%7C%20深淵%20%7C%20信標-brightgreen?style=flat-square" alt="OS">
        <img src="https://img.shields.io/badge/策略-智慧行動力排程-blue?style=flat-square" alt="AP Strategy">
        <img src="https://img.shields.io/badge/保障-心情與自律防卡死-orange?style=flat-square" alt="Guard">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模組-視覺識別-5C3EE8?style=flat-square" alt="Tag"><br>
      <h3>電腦視覺與多後端 OCR</h3>
      <p>基於 1280×720 標準截圖體系，結合 OpenCV 範本比對、色域統計與透視地圖網格識別；整合 RapidOCR / NCNN 及 ONNX Runtime（支援 Windows ML / CPU），全服資產獨立擷取。</p>
      <div>
        <img src="https://img.shields.io/badge/影像-OpenCV%20%2B%20Numba-5C3EE8?style=flat-square" alt="OpenCV">
        <img src="https://img.shields.io/badge/文字-RapidOCR%20%7C%20NCNN-purple?style=flat-square" alt="OCR">
        <img src="https://img.shields.io/badge/加速-ONNX%20%2F%20WindowsML-0078D6?style=flat-square" alt="WindowsML">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模組-WebUI控制台-172b4d?style=flat-square" alt="Tag"><br>
      <h3>現代化 WebUI 控制台</h3>
      <p>前端採用 React 19 + TypeScript + Vite 8 + Tailwind CSS 4 建置，透過 WebSocket v1 分片傳輸即時輸出排程進度、結構化日誌、截圖預覽與多實例分頁切換。</p>
      <div>
        <img src="https://img.shields.io/badge/前端-React%2019%20%2B%20Vite%208-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React 19">
        <img src="https://img.shields.io/badge/協定-WebSocket%20v1%20分片-009688?style=flat-square" alt="WS v1">
        <img src="https://img.shields.io/badge/外觀-明暗%20%2F%20毛玻璃%20%2F%20桌布-blue?style=flat-square" alt="Themes">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模組-終端介面-403294?style=flat-square" alt="Tag"><br>
      <h3>Textual 終端介面（TUI）</h3>
      <p>透過 <code>uv run python gui.py --tui</code> 啟動純終端互動介面，基於 Textual + Rich 打造，專為 Linux 伺服器、SSH 工作階段與無圖形桌面環境提供輕量控制與設定能力。</p>
      <div>
        <img src="https://img.shields.io/badge/框架-Textual%20%2B%20Rich-purple?style=flat-square" alt="Textual">
        <img src="https://img.shields.io/badge/場景-SSH%20%2F%20無頭伺服器-lightgrey?style=flat-square" alt="Headless">
        <img src="https://img.shields.io/badge/入口-gui.py%20--tui-blue?style=flat-square" alt="TUI Flag">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模組-AI協同-00875a?style=flat-square" alt="Tag"><br>
      <h3>MCP SSE 服務接入 AI Agent</h3>
      <p>預設隨 WebUI 掛載 <code>/mcp/sse</code>（25548），亦可透過 <code>-m module.mcp.server_sse</code> 獨立部署（22268）；提供 25 個結構化 <code>azurpilot_</code> 工具，支援搜尋任務、事務修改設定、日誌讀取與裝置接管。</p>
      <div>
        <img src="https://img.shields.io/badge/協定-MCP%20SSE-00875a?style=flat-square" alt="MCP SSE">
        <img src="https://img.shields.io/badge/工具-25%20個結構化介面-blue?style=flat-square" alt="25 Tools">
        <img src="https://img.shields.io/badge/控制-lease_id%20安全接管-orange?style=flat-square" alt="Lease">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模組-統計分析-de350b?style=flat-square" alt="Tag"><br>
      <h3>資料看板、船塢底帳與資源流向</h3>
      <p>整合 SQLite v1 持久化總庫與 ECharts 視覺化圖表，提供資源趨勢、桑基流向圖、大世界/掉落/科研統計、共享船塢掃描底帳、艦隊科技及心智單元計算器。</p>
      <div>
        <img src="https://img.shields.io/badge/圖表-ECharts%20趨勢%20%2B%20桑基圖-red?style=flat-square" alt="ECharts">
        <img src="https://img.shields.io/badge/艦隊-科技%20%2B%20心智計算器-blue?style=flat-square" alt="Fleet">
        <img src="https://img.shields.io/badge/儲存-SQLite%20v1-green?style=flat-square" alt="SQLite">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模組-智慧診斷-ff5630?style=flat-square" alt="Tag"><br>
      <h3>AI 錯誤分析診斷與多端通知</h3>
      <p>整合 OpenAI SDK 對腳本異常現場進行智慧分析、擷取根因並產生處置建議報告；結合 OnePush 多通路推播與 Discord Rich Presence 即時回報執行狀態。</p>
      <div>
        <img src="https://img.shields.io/badge/LLM-OpenAI%20報錯歸因-412991?style=flat-square" alt="OpenAI">
        <img src="https://img.shields.io/badge/推播-OnePush%20多平台-brightgreen?style=flat-square" alt="OnePush">
        <img src="https://img.shields.io/badge/狀態-Discord%20RPC-5865F2?style=flat-square" alt="Discord RPC">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模組-遠端安全-0057ff?style=flat-square" alt="Tag"><br>
      <h3>遠端存取與憑證保險庫</h3>
      <p>支援 Cloudflare 隧道（<code>pyflared</code>）安全映射、WebUI 與 MCP 統一密碼校驗（<code>--key</code> / <code>password.txt</code>）及硬體 TPM / DPAPI 保護的實例帳號保險庫。</p>
      <div>
        <img src="https://img.shields.io/badge/穿透-Cloudflare%20Tunnel-F38020?style=flat-square" alt="Cloudflare">
        <img src="https://img.shields.io/badge/加密-TPM%20%2F%20DPAPI%20保險庫-blue?style=flat-square" alt="Vault">
        <img src="https://img.shields.io/badge/驗證-Bearer%20%7C%20X--API--Key-teal?style=flat-square" alt="Auth">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模組-多端生態-ff991f?style=flat-square" alt="Tag"><br>
      <h3>跨平台部署與熱開發工作流</h3>
      <p>搭配 <code>uv</code> 鎖定環境，支援啟動器開箱即用、Linux 一鍵腳本、Docker/原始碼部署以及 <code>gui.py -r</code> 自動監聽重載；同時為桌面啟動器與 Android 容器提供核心後端支撐。</p>
      <div>
        <img src="https://img.shields.io/badge/套件管理-uv.lock%20零漂移-DE5FE9?style=flat-square" alt="uv.lock">
        <img src="https://img.shields.io/badge/除錯-gui.py%20-r%20自動重建-orange?style=flat-square" alt="Hot Reload">
        <img src="https://img.shields.io/badge/相容-Win%20%7C%20Mac%20%7C%20Linux%20%7C%20Android-3DDC84?style=flat-square" alt="Cross Platform">
      </div>
    </td>
  </tr>
</table>

---

## 系統架構全景

專案採用前後端與排程處理程序隔離設計，控制入口、視覺引擎與持久化層之間透過明確契約協作：

```mermaid
graph TD
    subgraph Clients ["控制端與生態接入"]
        WEB["React 19 WebUI<br/>(127.0.0.1:25548 · 即時日誌 / 看板 / 設定)"]
        TUI["Textual TUI<br/>(gui.py --tui · 終端快捷鍵維運)"]
        MCP["MCP Client / AI Agent<br/>(/mcp/sse 或獨立 22268 · 25 個工具)"]
        HOST["外部宿主<br/>(AzurPilotLauncher / Android 容器)"]
    end

    subgraph Runtime ["API 與執行階段層 (Starlette / Uvicorn)"]
        API["WebSocket v1 API<br/>(分片通道 / 驗證 / 設定事務 / 契約校驗)"]
        PROC["實例工作處理程序管理器<br/>(單實例隔離 / 狀態機 / 崩潰回收)"]
        LLM["維運增強服務<br/>(LLM 錯誤診斷 / OnePush / Cloudflare 隧道)"]
    end

    subgraph Engine ["自動化引擎與儲存 (module/ & campaign/)"]
        SCHED["任務排程器與設定系統<br/>(YAML 定義 -> config_generated.py)"]
        TASKS["業務模組<br/>(戰役 / 大世界 / 委託 / 科研 / 退役 / 島嶼 / 艦隊)"]
        VISION["視覺與 OCR 管線<br/>(OpenCV 範本識別 + RapidOCR / NCNN / ONNX)"]
        DB["資料持久化<br/>(SQLite v1 總庫 / 掉落與統計報表)"]
    end

    subgraph Device ["裝置控制層"]
        ADB["adbutils / uiautomator2<br/>(1280x720 截圖與觸控注入)"]
        GAME["《碧藍航線》模擬器或實機<br/>(CN / EN / JP / TW 四服)"]
    end

    WEB <--> API
    TUI <--> PROC
    MCP <--> API
    HOST --> Runtime
    API <--> PROC
    PROC --> SCHED
    PROC --> LLM
    SCHED --> TASKS
    TASKS --> VISION
    TASKS --> DB
    VISION --> ADB
    TASKS --> ADB
    ADB <--> GAME
```

---

## 環境規格與相容性

<table width="100%">
  <thead>
    <tr>
      <th width="20%">維度</th>
      <th width="36%">最低 / 准入要求</th>
      <th width="44%">說明與補充建議</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><b>Python 環境</b></td>
      <td><img src="https://img.shields.io/badge/Python-3.14.6%20~%20%3C3.14.14-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"></td>
      <td>透過 <code>uv</code> 與根目錄 <code>.venv</code> 嚴格鎖定相依套件；發布版啟動器內建全套執行環境，無須手動安裝。</td>
    </tr>
    <tr>
      <td><b>Node.js（前端建置）</b></td>
      <td><img src="https://img.shields.io/badge/Node.js-%3E%3D%2022.12.0-339933?style=flat-square&logo=nodedotjs&logoColor=white" alt="Node.js"></td>
      <td>僅在修改前端原始碼或從原始碼建置 <code>frontend/</code> 時需要；CI 使用 Node.js 24 驗證建置。</td>
    </tr>
    <tr>
      <td><b>遊戲端與解析度</b></td>
      <td><img src="https://img.shields.io/badge/Resolution-1280x720%20(16%3A9)-0052cc?style=flat-square" alt="Resolution"></td>
      <td>需支援 ADB 除錯（16:9 <code>1280×720</code>，DPI 240）；相容主流 Windows/macOS Android 模擬器及實機。</td>
    </tr>
    <tr>
      <td><b>系統執行平台</b></td>
      <td><img src="https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-181717?style=flat-square" alt="OS"></td>
      <td>Linux 原始碼執行影像相依套件需安裝系統庫 <code>libgl1</code>、<code>libglib2.0-0</code>、<code>libgomp1</code>；行動端可使用 <a href="https://github.com/wess09/AzurPilot-for-Android">Android 版</a>。</td>
    </tr>
    <tr>
      <td><b>支援伺服器</b></td>
      <td><img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84?style=flat-square" alt="Servers"></td>
      <td>陸服（官服 / B 服）、日服、美服、台服影像範本與 OCR 規則獨立維護，可在各實例設定內切換。</td>
    </tr>
  </tbody>
</table>

---

## 快速開始

<table width="100%">
  <tr>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/步驟-01-blue?style=flat-square" alt="Step 1"><br>
        <h4>選擇執行方式</h4>
      </div>
      一般使用者推薦直接下載 <a href="https://azurpilot.com/download.html">官網啟動器</a> 或使用 Linux 一鍵腳本；開發者可直接拉取儲存庫原始碼執行。
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/步驟-02-indigo?style=flat-square" alt="Step 2"><br>
        <h4>就緒相依環境</h4>
      </div>
      啟動器自動部署 uv、Python 3.14、ADB 與前端資產；原始碼使用者執行 <code>uv sync --frozen --no-dev</code> 即可同步相依套件。
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/步驟-03-purple?style=flat-square" alt="Step 3"><br>
        <h4>啟動控制台</h4>
      </div>
      執行 <code>uv run python gui.py</code> 後瀏覽 <code>http://127.0.0.1:25548</code>，或加上 <code>--tui</code> 在終端機內操作。
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/步驟-04-green?style=flat-square" alt="Step 4"><br>
        <h4>完成遊戲設定</h4>
      </div>
      依 <a href="#使用前設定">使用前設定</a> 調整遊戲內選項並開啟模擬器 ADB 除錯，即可啟動自動巡航。
    </td>
  </tr>
</table>

### 方式一：桌面啟動器（推薦）

> 💡 **開箱即用**：前往 [AzurPilot 官網下載頁](https://azurpilot.com/download.html) 或 [AzurPilotLauncher Releases](https://github.com/wess09/AzurPilotLauncher/releases/latest) 取得 Windows / macOS / Linux 啟動器，內建環境管理、自動更新與系統匣常駐。

### 方式二：Linux 一鍵部署

```shell
curl -fsSL https://azurpilot.com/install/deploy-image.sh | sudo -E bash
```

### 方式三：原始碼執行與開發除錯

```bash
# 1. 同步正式相依套件到根目錄 .venv（需提前安裝 uv，Python >= 3.14.6）
uv sync --frozen --no-dev

# 2. 啟動 WebUI（預設造訪 http://127.0.0.1:25548）
uv run python gui.py

# 選用：啟動 Textual 終端介面（適合 SSH / 無圖形介面伺服器）
uv run python gui.py --tui

# 開發熱重載：監聽 .py 變更後自動重建 WebUI（會重啟執行中的實例，請勿於掛機時使用）
uv run python gui.py -r
```

更多啟動參數與工作模式詳見 [WebUI 啟動器文件](modules/entry/gui.md) 與 [TUI 終端文件](modules/entry/tui.md)。

> [!IMPORTANT]
> 本專案包含大量自動化邏輯與影像識別功能，使用前務必完成下方 [使用前設定](#使用前設定)，否則可能導致識別失敗、流程卡住或任務無法正常執行。

> [!WARNING]
> 本專案包含實驗性功能，使用前建議備份 `config/` 下設定檔案，發現異常時歡迎檢附日誌與截圖提交回報。

---

## 使用前設定

使用前必須依照以下標準修改遊戲內設定：

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/設定區-系統與通用選項-0052cc?style=flat-square" alt="General">
      <h4>主畫面 → 右下角設定 → 左側邊欄選項</h4>
      <table>
        <thead>
          <tr><th>設定名稱</th><th>建議值</th></tr>
        </thead>
        <tbody>
          <tr><td>幀數設定</td><td><b>60 幀</b></td></tr>
          <tr><td>大型作戰設定，減少 TB 引導</td><td><b>開</b></td></tr>
          <tr><td>大型作戰設定，自律時自動提交道具</td><td><b>開</b></td></tr>
          <tr><td>大型作戰設定，安全海域預設開啟自律</td><td><b>關</b></td></tr>
          <tr><td>劇情自動播放</td><td><b>開啟</b></td></tr>
          <tr><td>劇情自動播放速度調整</td><td><b>特快</b></td></tr>
          <tr><td>待機模式設定，啟用待機模式</td><td><b>關</b></td></tr>
          <tr><td>其他設定，重複角色獲得提示</td><td><b>關</b></td></tr>
          <tr><td>其他設定，快速更換二次確認介面</td><td><b>關</b></td></tr>
          <tr><td>其他設定，顯示結算角色</td><td><b>關</b></td></tr>
        </tbody>
      </table>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/設定區-大型作戰與一鍵退役-00875a?style=flat-square" alt="OS & Retire">
      <h4>大型作戰 → 右上角雷達 → 指令模組 → 潛艦支援</h4>
      <table>
        <thead>
          <tr><th>設定名稱</th><th>建議值</th></tr>
        </thead>
        <tbody>
          <tr><td>X 消耗時潛艦出擊</td><td><b>取消勾選</b></td></tr>
        </tbody>
      </table>
      <br>
      <h4>主畫面 → 建造 → 退役 → 左側齒輪 → 一鍵退役設定</h4>
      <table>
        <thead>
          <tr><th>設定名稱</th><th>建議值</th></tr>
        </thead>
        <tbody>
          <tr><td>選擇優先級 1 / 2 / 3</td><td><b>R / SR / N</b></td></tr>
          <tr><td>擁有滿星同名艦船時，保留數量</td><td><b>不保留</b></td></tr>
          <tr><td>沒有滿星同名艦船時，保留數量</td><td><b>滿星所需或不保留</b></td></tr>
        </tbody>
      </table>
    </td>
  </tr>
</table>

> [!CAUTION]
> **影像識別注意事項**：請盡量移除或避開**角色設備裝備特效**、**遮擋按鈕的動態造型**以及**任何可能遮蓋遊戲原生 UI 元素的懸浮掛件**，避免範本比對失敗。

---

## MCP 服務

AzurPilot 內建 MCP（Model Context Protocol）伺服端，可直接被支援 MCP 的 AI 用戶端（如 Claude Code、Cursor、Antigravity 等）接入與操控。

> [!NOTE]
> - MCP 服務預設隨 WebUI 啟動並掛載於 `/mcp` 路徑下（WebUI 預設連接埠 **`25548`**），亦可透過 `uv run python -m module.mcp.server_sse` 獨立執行（獨立連接埠 **`22268`**）。
> - **連接埠衝突提示**：`22268` 並非 MCP 專用連接埠，OCR 服務（`OcrServerPort`）預設也使用該連接埠；同機執行獨立 MCP 時請留意連接埠佔用衝突。
> - **驗證沿用**：MCP 沿用 WebUI 密碼（`--key` / `config/deploy.yaml` 的 `Password`）；監聽公網且未設密碼時會自動產生並寫入根目錄 `password.txt`。未攜帶憑證將回傳 `401`，修改密碼後需重新啟動 WebUI 生效。

### 用戶端連線設定

本服務為遠端 HTTP 服務（SSE 傳輸）而非本機 stdio 指令，請在 `mcpServers` 中填寫 `url` 並顯式宣告 `"type": "sse"`（部分用戶端預設優先嘗試 Streamable HTTP）：

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/連線方式-本機回環-0052cc?style=flat-square" alt="Local MCP"><br><br>
      <pre lang="json">{
  "mcpServers": {
    "azurpilot": {
      "type": "sse",
      "url": "http://127.0.0.1:25548/mcp/sse",
      "headers": {
        "Authorization": "Bearer &lt;WebUI 密碼&gt;"
      }
    }
  }
}</pre>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/連線方式-雲端伺服器%20%2F%20內網-6f42c1?style=flat-square" alt="Remote MCP"><br><br>
      <pre lang="json">{
  "mcpServers": {
    "azurpilot": {
      "type": "sse",
      "url": "http://[IP_ADDRESS]:25548/mcp/sse",
      "headers": {
        "Authorization": "Bearer &lt;WebUI 密碼&gt;"
      }
    }
  }
}</pre>
    </td>
  </tr>
</table>

- 將 `[IP_ADDRESS]` 替換為實際伺服器或內網位址；如修改了 WebUI 連接埠請同步更新 URL 中的連接埠。
- 支援使用 `X-API-Key: <WebUI 密碼>` 請求標頭代替 `Authorization`。無法自訂請求標頭的用戶端可將密碼放入查詢參數 `http://[IP_ADDRESS]:25548/mcp/sse?key=<WebUI 密碼>`（注意 URL 本身即憑證，切勿外流或截圖分享）。

### MCP 工具清單（共 25 個 `azurpilot_` 工具）

| 類別 | 工具名稱 | 功能 |
| --- | --- | --- |
| 實例管理 | `azurpilot_list_instances` | 列出實例與處理程序狀態、目前任務 |
| | `azurpilot_get_context` | 一次取得狀態、目前任務、排程/資源摘要、近期錯誤與裝置能力 |
| | `azurpilot_start_instance` / `azurpilot_stop_instance` | 啟動 / 停止實例工作處理程序 |
| 任務探索 | `azurpilot_search_tasks` | 依任務識別、顯示名稱、參數文案搜尋；支援常見口語別名 |
| | `azurpilot_get_task_schema` | 讀取參數定義、預設值、選項與可寫性 |
| 設定與排程 | `azurpilot_get_config` | 依任務或路徑讀取設定，回傳 revision |
| | `azurpilot_patch_config` | 原子批次修改，校驗 revision，支援 `dry_run` |
| | `azurpilot_set_task_schedule` | 設定任務啟用與下次執行時間（僅表示已排程） |
| 日誌與觀測 | `azurpilot_get_logs` | 依游標、層級、關鍵字讀取有限日誌 |
| 統計資料 | `azurpilot_get_statistics` | 讀取統計與概覽頁指標、時間線與表格（資源、大世界、委託、艦船經驗、掉落、科研、倉庫與資源流向） |
| | `azurpilot_get_statistics_schema` | 統計欄位目錄：分類、指標鍵、單位、說明與篩選參數 |
| | `azurpilot_observe_device` | 擷取截圖與幀尺寸、方向、擷取時間等中繼資料 |
| 裝置控制 | `azurpilot_acquire_device_control` / `azurpilot_release_device_control` | 排程器停止後接管裝置，取得/釋放 `lease_id`（預設 30 分鐘，呼叫續期） |
| | `azurpilot_click` / `azurpilot_swipe` / `azurpilot_long_press` | 座標點擊、滑動、長按；需 `lease_id`，分別回報命令下發與畫面變化 |
| | `azurpilot_input_text` / `azurpilot_press_key` | 輸入文字（不自動送出）與傳送按鍵；需 `lease_id` |
| | `azurpilot_adb_shell` | 執行白名單內的唯讀 ADB 診斷命令（如 `wm size`、`dumpsys battery`） |
| 操作確認 | `azurpilot_get_operation` | 依 `operation_id` 查詢寫入操作終態 |
| 維護工具 | `azurpilot_restart_emulator` | 重新啟動實例綁定的模擬器 |
| | `azurpilot_restart_adb` | 重新啟動全域 ADB 服務 |
| | `azurpilot_update_application` | 請求應用程式更新（已接受 ≠ 已完成） |

所有工具皆具備 `inputSchema` / `outputSchema`、結構化結果與穩定錯誤碼；寫入操作支援 `request_id` 去重，逾時後先透過 `azurpilot_get_operation` 查詢。完整協定說明見 [MCP 服務文件](modules/entry/mcp-server.md)。

---

## 研發活躍度

<table width="100%">
  <thead>
    <tr>
      <th colspan="3" align="left">
        <img src="https://img.shields.io/badge/Metrics-Repo%20Activity-5C3EE8?style=flat-square&logo=github&logoColor=white" alt="Metrics">
        <b>儲存庫研發活躍度與回應態勢</b>
      </th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="33%">
        <b>程式碼提交頻度</b><br>
        <img src="https://img.shields.io/github/commit-activity/m/wess09/AzurPilot?style=flat-square&color=00d4aa" alt="Commit Activity"><br>
        <small>月度提交活躍狀態</small>
      </td>
      <td width="33%">
        <b>合併請求處理</b><br>
        <img src="https://img.shields.io/github/issues-pr-closed/wess09/AzurPilot?style=flat-square&color=6f42c1" alt="Closed PRs"><br>
        <small>已歸檔合併請求總計</small>
      </td>
      <td width="33%">
        <b>問題回報解決</b><br>
        <img src="https://img.shields.io/github/issues-closed/wess09/AzurPilot?style=flat-square&color=28a745" alt="Closed Issues"><br>
        <small>已成功解決 Issue 統計</small>
      </td>
    </tr>
    <tr>
      <td width="33%">
        <b>活躍開發分支</b><br>
        <img src="https://img.shields.io/badge/Branch-dev%20%7C%20master-181717?style=flat-square&logo=git&logoColor=white" alt="Branches"><br>
        <small>日常開發集成分支與發布主幹</small>
      </td>
      <td width="33%">
        <b>自動化驗證</b><br>
        <img src="https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="CI"><br>
        <small>Python 單測 · Ruff · 契約 · Playwright E2E</small>
      </td>
      <td width="33%">
        <b>最新提交記錄</b><br>
        <a href="https://github.com/wess09/AzurPilot/commits/dev"><img src="https://img.shields.io/github/last-commit/wess09/AzurPilot?style=flat-square&color=586069" alt="Last Commit"></a><br>
        <small>追蹤最新程式碼演進</small>
      </td>
    </tr>
  </tbody>
</table>

---

## Star 增長趨勢

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date&theme=dark" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date" />
    <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date" width="100%" />
  </picture>
  <br>
  <sub>資料來源基於 <a href="https://star-history.com/#wess09/AzurPilot&Date">Star-History</a> 即時更新 · 點擊可檢視互動式完整走勢</sub>
</div>

---

## 技術棧與開發指南

### 目錄結構速覽

```
.
├── alas.py                 # 核心排程器命令列入口
├── gui.py                  # WebUI 服務、--tui 終端介面與 -r 熱重載入口
├── module/                 # 自動化引擎、OCR、裝置控制、API、MCP、執行階段與設定系統
│   └── mcp/server_sse.py   # 獨立 MCP SSE 伺服器入口（預設連接埠 22268）
├── campaign/               # 主線、活動與限時玩法地圖腳本
├── frontend/               # React 19 + TypeScript + Vite WebUI 原始碼與測試
├── assets/                 # CN / EN / JP / TW 四服 1280x720 識別影像資源
├── deploy/                 # 環境自舉、安裝器與維運工具鏈
├── config/                 # 設定範本、部署設定與實例設定檔
├── docs/modules/           # 分模組架構設計文件與撰寫指南
├── tests/                  # Python 單元測試與契約/回歸測試集
└── licenses/               # 152 項第三方相依授權條款歸檔
```

### 開發與校驗指令

```bash
# 安裝全量開發相依套件
uv sync --frozen

# 程式碼檢查（CI 使用 ruff 檢查致命語法錯誤與未定義名稱）
uv run ruff check . --select E9,F63,F7,F82 --ignore F821,F722

# Python 單元測試
uv run python -m unittest discover -s tests

# 修改設定 YAML 或遊戲資產後重新產生對應檔案
uv run -m module.config.config_updater
uv run -m dev_tools.button_extract

# 修改後端 API 後同步前端 TypeScript 契約，並校驗前端建置與測試
uv run python -m dev_tools.export_api_schema
npm run typecheck --prefix frontend
npm test --prefix frontend
```

### 核心技術棧與工具鏈卡片

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/技術棧-後端與視覺引擎-3776AB?style=flat-square&logo=python&logoColor=white" alt="Backend">
      <h4>核心執行階段與服務層</h4>
      <table>
        <thead>
          <tr><th>元件</th><th>主要用途</th></tr>
        </thead>
        <tbody>
          <tr><td><b>Starlette / Uvicorn</b></td><td>非同步 HTTP / WebSocket v1 / MCP 掛載服務</td></tr>
          <tr><td><b>OpenCV / RapidOCR / NCNN</b></td><td>影像範本比對、網格透視與跨平台 OCR</td></tr>
          <tr><td><b>ONNX Runtime / WindowsML</b></td><td>Windows DirectML 與 Linux / ARM64 推論後端</td></tr>
          <tr><td><b>adbutils / uiautomator2</b></td><td>模擬器與實機螢幕擷取及觸控互動</td></tr>
          <tr><td><b>Textual / Rich / OpenAI / OnePush</b></td><td>TUI 終端、AI 報錯歸因與多平台通知推播</td></tr>
        </tbody>
      </table>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/技術棧-前端與AI工具鏈-61DAFB?style=flat-square&logo=react&logoColor=black" alt="Frontend">
      <h4>WebUI 技術棧與輔助開發工具</h4>
      <table>
        <thead>
          <tr><th>元件 / 工具</th><th>主要用途</th></tr>
        </thead>
        <tbody>
          <tr><td><b>React 19 / TypeScript / Vite 8</b></td><td>現代化單頁 Web 控制台與分包建置</td></tr>
          <tr><td><b>Tailwind CSS 4 / Radix UI</b></td><td>主題樣式原子化與無障礙互動元件</td></tr>
          <tr><td><b>ECharts / CodeMirror / XyFlow</b></td><td>統計趨勢圖、YAML 編輯與視覺化編排</td></tr>
          <tr><td><b>Playwright / Vitest</b></td><td>Mock E2E、真實服務 E2E 與元件單元測試</td></tr>
          <tr><td><b>AI 模型與編碼工具</b></td><td>Gemini · GPT · Claude · GLM · MiMo · DeepSeek · Kimi · Qwen · DouBao / Claude Code · Codex · Cursor · Antigravity · TRAE · ZCode · OpenCode · MiMoCode</td></tr>
        </tbody>
      </table>
    </td>
  </tr>
</table>

---

## 社群生態與支援

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <div align="center">
        <a href="https://github.com/wess09/AzurPilot/graphs/contributors">
          <img src="https://img.shields.io/badge/Community-Open%20Source%20Collaboration-blueviolet?style=for-the-badge&logo=github&logoColor=white" alt="Contributors">
        </a>
        <br><br>
        <h4>開源共建與問題回報</h4>
        <p>歡迎提交 Issue 回報識別或排程問題，或發起 Pull Request 改進功能、修正漏洞與完善文件。</p>
        <a href="https://github.com/wess09/AzurPilot/graphs/contributors"><img src="https://img.shields.io/badge/貢獻者圖譜-Contributors-181717?style=flat-square&logo=github&logoColor=white" alt="Contributors"></a>
        <a href="https://github.com/wess09/AzurPilot/issues/new/choose"><img src="https://img.shields.io/badge/提交回報-New%20Issue-0052cc?style=flat-square&logo=githubissues&logoColor=white" alt="New Issue"></a>
        <a href="modules/README.md"><img src="https://img.shields.io/badge/架構文件-Modules%20Index-00875a?style=flat-square" alt="Docs"></a>
      </div>
    </td>
    <td width="50%" valign="top">
      <div align="center">
        <a href="https://join.nanoda.work/#/">
          <img src="https://img.shields.io/badge/Community-Official%20Channels-d73a49?style=for-the-badge&logo=tencent-qq&logoColor=white" alt="QQ Community">
        </a>
        <br><br>
        <h4>官方站點與社群交流</h4>
        <p>造訪官方網站取得安裝教學、版本發布與使用技巧，或加入 QQ 交流群與指揮官們共同交流自動化設定。</p>
        <a href="https://azurpilot.com/"><img src="https://img.shields.io/badge/官方網站-azurpilot.com-0052cc?style=flat-square&logo=google-chrome&logoColor=white" alt="Website"></a>
        <a href="https://azurpilot.com/download.html"><img src="https://img.shields.io/badge/下載中心-全平台啟動器-28a745?style=flat-square" alt="Download"></a>
        <a href="https://join.nanoda.work/#/"><img src="https://img.shields.io/badge/QQ群-社群交流-d73a49?style=flat-square&logo=tencent-qq&logoColor=white" alt="QQ Group"></a>
      </div>
    </td>
  </tr>
</table>

### 貢獻者致謝

由於本專案基於 AzurLaneAutoScript 及其社群分支持續演化，貢獻者名單包含本儲存庫、啟動器與上游專案的各位作者：

*本專案的貢獻名單*

<a href="https://github.com/wess09/AzurPilot/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/AzurPilot&max=1000" alt="AzurPilot Contributors">
</a>

*啟動器專案（[AzurPilotLauncher](https://github.com/wess09/AzurPilotLauncher) / [alas-launcher](https://github.com/wess09/alas-launcher)）與 Android 端（[AzurPilot-for-Android](https://github.com/wess09/AzurPilot-for-Android)）*

<a href="https://github.com/wess09/AzurPilotLauncher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/AzurPilotLauncher&max=1000" alt="AzurPilotLauncher Contributors">
</a>

<a href="https://github.com/wess09/alas-launcher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/alas-launcher&max=1000" alt="Launcher Contributors">
</a>

*ALAS 原專案的貢獻名單*

<a href="https://github.com/LmeSzinc/AzurLaneAutoScript/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=LmeSzinc/AzurLaneAutoScript&max=1000" alt="AzurLaneAutoScript Contributors">
</a>

---

## 授權條款說明

<table width="100%">
  <tr>
    <td width="100%">
      <img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square" alt="GPL-3.0">
      <b>開源授權聲明</b>
      <p>本專案遵循原專案 <a href="https://github.com/LmeSzinc/AzurLaneAutoScript">AzurLaneAutoScript</a> 的 <a href="../LICENSE">GNU General Public License v3.0 (GPL-3.0)</a> 開源協議，桌面啟動器專案同樣遵循 GPL-3.0，Android 宿主流遵循 AGPL-3.0。</p>
      <p>本專案依賴的 152 項相關上游與第三方開源元件授權條款文字均彙整保存於 <a href="../licenses">licenses/</a> 目錄；使用、修改或散佈本專案時，請同時遵守相關上游專案的授權要求。</p>
    </td>
  </tr>
</table>

---

## 贊助支持

<p align="center">
  <a href="https://afdian.com/a/miaonaa">
    <img src="images/afdian.jfif" alt="愛發電" width="200">
  </a>
  <br>
  <b>支持本專案（用於支付伺服器費用或訓練新模型等？）</b>
</p>

<div align="center">
  <sub>AzurPilot 遵守開源協議並由社群持續維護。如遇問題歡迎透過 <a href="https://github.com/wess09/AzurPilot/issues">Issue</a> 或 <a href="https://github.com/wess09/AzurPilot/pulls">Pull Request</a> 參與回報。</sub>
</div>
