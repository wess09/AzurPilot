<div align="center">

<img src="images/logo.webp" alt="AzurPilot Logo" width="360">

# AzurPilot

**高機能『アズールレーン』自動化支援ツール · セイレーン作戦侵食ループ · WebUI / TUI / MCP マルチ連携**

[AzurLaneAutoScript](https://github.com/LmeSzinc/AzurLaneAutoScript) をベースに継続開発され、各種コミュニティフォーク・モダンなフロント/バックエンド構成・AI 支援ワークフローを統合。ADB / uiautomator2 経由で Android エミュレータや実機を制御し、OpenCV 画像マッチングとマルチバックエンド OCR により全4サーバー（CN / EN / JP / TW）のゲームタスクを自動実行します。

<p align="center">
  <a href="../README.md">简体中文</a> |
  <a href="README.zh-TW.md">繁體中文</a> |
  <a href="README.en.md">English</a> |
  <b>日本語</b> |
  <a href="README.ko.md">한국어</a>
</p>

---

<!-- コア環境・プラットフォームタグ -->
<p align="center">
  <a href="../LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-blue.svg?style=flat-square" alt="License: GPL-3.0"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.14.6%2B-3776AB.svg?style=flat-square&logo=python&logoColor=white" alt="Python 3.14.6+"></a>
  <a href="https://github.com/astral-sh/uv"><img src="https://img.shields.io/badge/Packaging-uv-DE5FE9.svg?style=flat-square" alt="Packaging: uv"></a>
  <a href="https://react.dev/"><img src="https://img.shields.io/badge/WebUI-React%2019%20%2B%20Vite-61DAFB.svg?style=flat-square&logo=react&logoColor=black" alt="WebUI: React 19 + Vite"></a>
  <a href="https://textual.textualize.io/"><img src="https://img.shields.io/badge/TUI-Textual-181717.svg?style=flat-square" alt="TUI: Textual"></a>
  <img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84.svg?style=flat-square" alt="Servers: CN | EN | JP | TW">
</p>

<!-- 画像認識・拡張機能タグ -->
<p align="center">
  <img src="https://img.shields.io/badge/Vision-OpenCV%20%7C%20RapidOCR%20%7C%20NCNN-5C3EE8.svg?style=flat-square&logo=opencv&logoColor=white" alt="Vision">
  <img src="https://img.shields.io/badge/Runtime-ONNX%20%7C%20WindowsML-0078D6.svg?style=flat-square" alt="ONNX / WindowsML">
  <a href="modules/entry/mcp-server.md"><img src="https://img.shields.io/badge/MCP-25%20Tools%20(SSE)-00875a.svg?style=flat-square" alt="MCP: 25 Tools"></a>
  <img src="https://img.shields.io/badge/AI%20Diag-OpenAI%20SDK-412991.svg?style=flat-square" alt="AI Diagnostics">
  <img src="https://img.shields.io/badge/Tunnel-Cloudflare-F38020.svg?style=flat-square&logo=cloudflare&logoColor=white" alt="Cloudflare Tunnel">
  <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></a>
</p>

<!-- リポジトリ指標タグ -->
<p align="center">
  <a href="https://github.com/wess09/AzurPilot/stargazers"><img src="https://img.shields.io/github/stars/wess09/AzurPilot?style=flat-square&color=f5a623&label=Stars" alt="Stars"></a>
  <a href="https://github.com/wess09/AzurPilot/network/members"><img src="https://img.shields.io/github/forks/wess09/AzurPilot?style=flat-square&color=58a6ff&label=Forks" alt="Forks"></a>
  <a href="https://github.com/wess09/AzurPilot/issues"><img src="https://img.shields.io/github/issues/wess09/AzurPilot?style=flat-square&color=d73a49&label=Issues" alt="Open Issues"></a>
  <a href="https://github.com/wess09/AzurPilot/issues-pr"><img src="https://img.shields.io/github/issues-pr/wess09/AzurPilot?style=flat-square&color=ffb703&label=Pull%20Requests" alt="Pull Requests"></a>
  <a href="https://github.com/wess09/AzurPilot/commits/dev"><img src="https://img.shields.io/github/last-commit/wess09/AzurPilot?style=flat-square&color=586069&label=Last%20Commit" alt="Last Commit"></a>
  <a href="https://github.com/wess09/AzurPilot/graphs/commit-activity"><img src="https://img.shields.io/github/commit-activity/m/wess09/AzurPilot?style=flat-square&color=8957e5&label=Commit%20Activity" alt="Commit Activity"></a>
</p>

<p align="center">
  <a href="#プロジェクト概要と指標">概要・指標</a> •
  <a href="#gui-プレビュー">プレビュー</a> •
  <a href="#関連エコシステム">関連エコシステム</a> •
  <a href="#主な機能">主な機能</a> •
  <a href="#システム構成">システム構成</a> •
  <a href="#動作環境と互換性">動作環境</a> •
  <a href="#クイックスタート">クイックスタート</a> •
  <a href="#使用前の設定">事前設定</a> •
  <a href="#mcp-サービス">MCP サービス</a> •
  <a href="#開発アクティビティ">開発状況</a> •
  <a href="#star-推移">Star 推移</a> •
  <a href="#技術スタックと開発ガイド">技術スタック</a> •
  <a href="#コミュニティとサポート">コミュニティ</a>
</p>

</div>

---

## プロジェクト概要と指標

<table width="100%">
  <thead>
    <tr>
      <th colspan="4" align="left">
        <img src="https://img.shields.io/badge/Project%20Overview-AzurPilot-181717?style=flat-square&logo=github&logoColor=white" alt="Overview">
        <b>プロジェクト実行環境・開発指標</b>
      </th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="25%"><b>ライセンス</b><br><a href="../LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square" alt="GPL-3.0"></a></td>
      <td width="25%"><b>Python ランタイム</b><br><img src="https://img.shields.io/badge/Python-3.14.6%2B%20%2B%20uv-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python Runtime"></td>
      <td width="25%"><b>コンソール UI</b><br><img src="https://img.shields.io/badge/WebUI-React%2019%20%7C%20TUI-61DAFB?style=flat-square&logo=react&logoColor=black" alt="WebUI"></td>
      <td width="25%"><b>自動検証</b><br><a href="https://github.com/wess09/AzurPilot/actions"><img src="https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="CI Status"></a></td>
    </tr>
    <tr>
      <td width="25%"><b>リポジトリ容量</b><br><img src="https://img.shields.io/github/repo-size/wess09/AzurPilot?style=flat-square&color=586069" alt="Repo Size"></td>
      <td width="25%"><b>主要言語</b><br><img src="https://img.shields.io/github/languages/top/wess09/AzurPilot?style=flat-square&color=3776AB" alt="Top Language"></td>
      <td width="25%"><b>対応サーバー</b><br><img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84?style=flat-square" alt="Servers"></td>
      <td width="25%"><b>既定ポート</b><br><img src="https://img.shields.io/badge/Port-25548%20%7C%20MCP%2022268-00875a?style=flat-square" alt="Ports"></td>
    </tr>
    <tr>
      <td colspan="4">
        <b>クイックアクセス：</b>
        <a href="https://azurpilot.com/"><img src="https://img.shields.io/badge/Web-公式サイト-0052cc?style=flat-square&logo=google-chrome&logoColor=white" alt="Website"></a>
        <a href="https://azurpilot.com/download.html"><img src="https://img.shields.io/badge/Download-ランチャー入手-28a745?style=flat-square&logo=github&logoColor=white" alt="Download"></a>
        <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://img.shields.io/badge/Wiki-Ask%20DeepWiki-6366F1?style=flat-square" alt="Ask DeepWiki"></a>
        <a href="https://join.nanoda.work/#/"><img src="https://img.shields.io/badge/QQ-交流グループ-d73a49?style=flat-square&logo=tencent-qq&logoColor=white" alt="QQ Group"></a>
        <a href="https://github.com/wess09/AzurPilot/issues/new/choose"><img src="https://img.shields.io/badge/Issue-不具合報告-f5a623?style=flat-square&logo=githubissues&logoColor=white" alt="New Issue"></a>
        <a href="https://github.com/wess09/AzurPilot/pulls"><img src="https://img.shields.io/badge/PR-コントリビュート-6f42c1?style=flat-square&logo=git&logoColor=white" alt="Pull Request"></a>
      </td>
    </tr>
  </tbody>
</table>

---

<table width="100%">
  <tr>
    <td width="70%" valign="middle">
      <img src="https://img.shields.io/badge/AI%20Doc-DeepWiki-6366F1?style=flat-square" alt="DeepWiki Tag"><br>
      <h3>Ask DeepWiki AI コードベース質問</h3>
      <p>スケジューラループ、セイレーン作戦の自動計画、WebSocket v1 プロトコル、MCP ツール仕様、モジュール構造について疑問がある場合は、リポジトリをインデックス済みの DeepWiki に直接質問するか、<a href="modules/README.md">モジュール設計書一覧</a>をご参照ください。</p>
      <div>
        <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></a>
        <a href="modules/README.md"><img src="https://img.shields.io/badge/Docs-モジュール索引-0052cc?style=flat-square" alt="Module Docs"></a>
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
      <h3>AzurPilot がお役に立ちましたら</h3>
      <p>ご注意：本プロジェクトのコードは多くが AI 支援（VibeCoding）により生成・補助されているため、不確実な箇所が残る可能性があります。Issue でのご報告や Pull Request による改善を歓迎します！右側のボタンから Star での応援もお待ちしています。</p>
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

## GUI プレビュー

<div align="center">
  <img src="images/GUI.png" alt="AzurPilot WebUI プレビュー" width="800">
  <p><b>WebUI 実行概要画面</b> · マルチインスタンス管理、リアルタイム資源カード、AI エラー診断ログ、統計チャート、ライト/ダーク/グラス各テーマ対応</p>
  <p>
    <img src="https://img.shields.io/badge/Themes-Modern%20Light%20%7C%20Dark%20%7C%20Minimal-0052cc?style=flat-square" alt="Themes">
    <img src="https://img.shields.io/badge/Material-Glass%20%7C%20Plain-6366F1?style=flat-square" alt="Material">
    <img src="https://img.shields.io/badge/Default%20URL-127.0.0.1%3A25548-28a745?style=flat-square" alt="Default URL">
  </p>
</div>

---

## 関連エコシステム

クロスプラットフォームランチャー、Android 実行環境、上流プロジェクト、コミュニティ派生リポジトリと連携しています：

<table width="100%">
  <tr>
    <td width="33%" valign="top">
      <div align="center">
        <a href="https://github.com/wess09/AzurPilot">
          <img src="https://img.shields.io/badge/Repository-AzurPilot-181717?style=for-the-badge&logo=github&logoColor=white" alt="AzurPilot">
        </a>
      </div>
      <br>
      <b>コア自動化エンジン (本リポジトリ)</b>
      <p>WebUI、Textual TUI、MCP SSE サーバー、画像認識・OCR パイプライン、統計データベースを備えた自動化コア。</p>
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
      <b>クロスプラットフォームランチャー</b>
      <p>Tauri 2 + Rust 製の Windows / macOS / Linux ネイティブランチャー。uv と Python 3.14.x を同梱しワンクリックで導入・更新可能（旧 <a href="https://github.com/wess09/alas-launcher">alas-launcher</a> も保守）。</p>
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
      <b>Android 一体型ランタイム</b>
      <p>Ubuntu 24.04 + PRoot により root 不要で Android 端末単体動作を実現。背面仮想ディスプレイ、オーバーレイ制御、NPU OCR 高速化を搭載。</p>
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
      <b>上流プロジェクト (ALAS)</b>
      <p>オリジナル AzurLaneAutoScript。画像認識ループと自動化基盤の原点であり、本リポジトリの土台となっています。</p>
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
      <b>環境特化・地域フォーク</b>
      <p>• <a href="https://github.com/nnieie/AzurPilot">AzurPilot Raspberry Pi 版</a>：Raspberry Pi / Termux 実機向け CN 展開版。<br>• <a href="https://github.com/AliceLiddell01/AzurPilot-private-Ru">AzurPilot-private-Ru</a>：制御可能な更新と外部依存削減を図った個人向けロシア語版。</p>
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
      <b>運用ツール・モバイルクライアント</b>
      <p>• <a href="https://github.com/lajiovo/PerseusAutoScript">PerseusAutoScript</a>：サイレント実行・自動復旧・通知を備えた運用支援スイート。<br>• <a href="https://github.com/syyxl3111/AzurRem">AzurRem</a>：Kotlin + Jetpack Compose 製のネイティブ Android クライアント。</p>
      <hr>
      <div>
        <img src="https://img.shields.io/badge/Ops-Self--Healing-00875a?style=flat-square" alt="Ops">
        <img src="https://img.shields.io/badge/Client-Kotlin%20Compose-7F52FF?style=flat-square" alt="AzurRem">
      </div>
    </td>
  </tr>
</table>

---

## 主な機能

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/モジュール-全海域・日常自動化-0052cc?style=flat-square" alt="Tag"><br>
      <h3>海域周回と母港タスクの完全自動化</h3>
      <p>通常・ハード・イベント・共闘・SP/EX・作戦履歴の攻略およびコンディション管理に対応。委託・科学研究・寮舎・戦術教室・ショップ・一括退役・離島開発（Island）・交流宿舎まで網羅します。</p>
      <div>
        <img src="https://img.shields.io/badge/出撃-通常%20%7C%20イベント%20%7C%20履歴-blue?style=flat-square" alt="Campaign">
        <img src="https://img.shields.io/badge/母港-委託%20%7C%20研究%20%7C%20退役-teal?style=flat-square" alt="Daily">
        <img src="https://img.shields.io/badge/拡張-離島%20%7C%20交流宿舎-orange?style=flat-square" alt="Island">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/モジュール-セイレーン作戦-00875a?style=flat-square" alt="Tag"><br>
      <h3>大世界（セイレーン作戦）侵食ループ</h3>
      <p>侵食海域の自動制圧、秘密/深淵海域、余燼戦（META）、港ショップ巡回、行動力（AP）の賢い配分スケジュールを自動実行します。</p>
      <div>
        <img src="https://img.shields.io/badge/作戦-侵食%20%7C%20深淵%20%7C%20META-brightgreen?style=flat-square" alt="OS">
        <img src="https://img.shields.io/badge/計画-行動力最適化-blue?style=flat-square" alt="AP Strategy">
        <img src="https://img.shields.io/badge/回復-スタック自動復旧-orange?style=flat-square" alt="Guard">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/モジュール-画像認識・OCR-5C3EE8?style=flat-square" alt="Tag"><br>
      <h3>コンピュータビジョンとマルチ OCR</h3>
      <p>1280×720 基準の OpenCV テンプレート・色相マッチングおよび透視マップグリッド認識を搭載。RapidOCR / NCNN と ONNX Runtime（Windows ML / CPU）を柔軟に組み合わせます。</p>
      <div>
        <img src="https://img.shields.io/badge/画像-OpenCV%20%2B%20Numba-5C3EE8?style=flat-square" alt="OpenCV">
        <img src="https://img.shields.io/badge/文字-RapidOCR%20%7C%20NCNN-purple?style=flat-square" alt="OCR">
        <img src="https://img.shields.io/badge/推論-ONNX%20%2F%20WindowsML-0078D6?style=flat-square" alt="WindowsML">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/モジュール-WebUI管理画面-172b4d?style=flat-square" alt="Tag"><br>
      <h3>モダン React 19 WebUI コンソール</h3>
      <p>React 19 + TypeScript + Vite 8 + Tailwind CSS 4 製。分割 WebSocket v1 通信により、複数インスタンスの切替、リアルタイムログ、画面プレビュー、カスタム壁紙を快適に表示します。</p>
      <div>
        <img src="https://img.shields.io/badge/フロント-React%2019%20%2B%20Vite%208-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React 19">
        <img src="https://img.shields.io/badge/通信-分割%20WS%20v1-009688?style=flat-square" alt="WS v1">
        <img src="https://img.shields.io/badge/テーマ-Glass%20%7C%20Plain%20%7C%20Minimal-blue?style=flat-square" alt="Themes">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/モジュール-ターミナルUI-403294?style=flat-square" alt="Tag"><br>
      <h3>Textual 端末 UI（TUI）</h3>
      <p><code>uv run python gui.py --tui</code> で非同期ターミナルコンソールを起動。Textual + Rich により、Linux サーバーや SSH 接続下でもキーボード操作で状態確認・設定変更が行えます。</p>
      <div>
        <img src="https://img.shields.io/badge/基盤-Textual%20%2B%20Rich-purple?style=flat-square" alt="Textual">
        <img src="https://img.shields.io/badge/環境-SSH%20%2F%20ヘッドレス-lightgrey?style=flat-square" alt="Headless">
        <img src="https://img.shields.io/badge/起動-gui.py%20--tui-blue?style=flat-square" alt="TUI Flag">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/モジュール-AI連携-00875a?style=flat-square" alt="Tag"><br>
      <h3>AI Agent 向け MCP SSE サーバー</h3>
      <p>WebUI の <code>/mcp/sse</code>（ポート 25548）または <code>-m module.mcp.server_sse</code>（ポート 22268）で稼働し、検索・設定変更・統計取得・デバイス操作用の 25 個の <code>azurpilot_</code> ツールを提供します。</p>
      <div>
        <img src="https://img.shields.io/badge/プロトコル-MCP%20SSE-00875a?style=flat-square" alt="MCP SSE">
        <img src="https://img.shields.io/badge/ツール-25種類の構造化API-blue?style=flat-square" alt="25 Tools">
        <img src="https://img.shields.io/badge/制御-lease_id%20排他制御-orange?style=flat-square" alt="Lease">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/モジュール-統計・艦隊分析-de350b?style=flat-square" alt="Tag"><br>
      <h3>統計ダッシュボード・艦隊技術・資源収支</h3>
      <p>SQLite v1 永続化データベースと ECharts グラフにより、資源推移・サンキーフロー図・ドロップ統計・共有ドックスキャン台帳・艦隊技術・メンタルユニット計算機を利用できます。</p>
      <div>
        <img src="https://img.shields.io/badge/可視化-ECharts%20%2B%20サンキー図-red?style=flat-square" alt="ECharts">
        <img src="https://img.shields.io/badge/艦隊-艦船技術%20%2B%20計算機-blue?style=flat-square" alt="Fleet">
        <img src="https://img.shields.io/badge/保存-SQLite%20v1-green?style=flat-square" alt="SQLite">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/モジュール-スマート運用-ff5630?style=flat-square" alt="Tag"><br>
      <h3>AI 異常診断とマルチチャネル通知</h3>
      <p>OpenAI SDK によりエラー発生時のスタックと状況から原因と対処案を自動レポート。OnePush による各種通知送信や Discord Rich Presence にも対応します。</p>
      <div>
        <img src="https://img.shields.io/badge/LLM-OpenAI%20エラー診断-412991?style=flat-square" alt="OpenAI">
        <img src="https://img.shields.io/badge/通知-OnePush-brightgreen?style=flat-square" alt="OnePush">
        <img src="https://img.shields.io/badge/連携-Discord%20RPC-5865F2?style=flat-square" alt="Discord RPC">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/モジュール-リモート・セキュリティ-0057ff?style=flat-square" alt="Tag"><br>
      <h3>リモートアクセスと資格情報保護</h3>
      <p>Cloudflare トンネル（<code>pyflared</code>）、WebUI / MCP 共通パスワード認証（<code>--key</code> / <code>password.txt</code>）、TPM / DPAPI によるアカウント暗号化保管をサポートします。</p>
      <div>
        <img src="https://img.shields.io/badge/トンネル-Cloudflare-F38020?style=flat-square" alt="Cloudflare">
        <img src="https://img.shields.io/badge/暗号化-TPM%20%2F%20DPAPI-blue?style=flat-square" alt="Vault">
        <img src="https://img.shields.io/badge/認証-Bearer%20%7C%20X--API--Key-teal?style=flat-square" alt="Auth">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/モジュール-展開・開発効率-ff991f?style=flat-square" alt="Tag"><br>
      <h3>再現性ある環境管理とホットリロード</h3>
      <p><code>uv.lock</code> による厳密なパッケージ固定、公式ランチャー・Linux ワンクリック導入スクリプト・<code>gui.py -r</code> 自動再構築を備え、デスクトップおよび Android 版と基盤を共有します。</p>
      <div>
        <img src="https://img.shields.io/badge/依存-uv.lock%20固定-DE5FE9?style=flat-square" alt="uv.lock">
        <img src="https://img.shields.io/badge/開発-gui.py%20-r%20自動リロード-orange?style=flat-square" alt="Hot Reload">
        <img src="https://img.shields.io/badge/対応-Win%20%7C%20Mac%20%7C%20Linux%20%7C%20Android-3DDC84?style=flat-square" alt="Cross Platform">
      </div>
    </td>
  </tr>
</table>

---

## システム構成

操作UI・ランタイム管理・自動化コア・デバイス制御を明確に分離した階層設計を採用しています：

```mermaid
graph TD
    subgraph Clients ["操作エンドポイント"]
        WEB["React 19 WebUI<br/>(127.0.0.1:25548 · ログ / 統計 / 設定)"]
        TUI["Textual TUI<br/>(gui.py --tui · 端末運用)"]
        MCP["MCP クライアント / AI Agent<br/>(/mcp/sse または 22268 · 25 ツール)"]
        HOST["外部ホスト<br/>(AzurPilotLauncher / Android コンテナ)"]
    end

    subgraph Runtime ["API・プロセス管理層 (Starlette / Uvicorn)"]
        API["WebSocket v1 API<br/>(分割フレーム / 認証 / トランザクション)"]
        PROC["インスタンススーパーバイザ<br/>(プロセス分離 / 復旧制御)"]
        LLM["運用支援サービス<br/>(OpenAI 診断 / OnePush / Cloudflare)"]
    end

    subgraph Engine ["自動化エンジン・永続化 (module/ & campaign/)"]
        SCHED["スケジューラ・設定システム<br/>(YAML -> config_generated.py)"]
        TASKS["ゲームモジュール<br/>(海域 / 大世界 / 委託 / 研究 / 退役 / 離島 / 艦隊)"]
        VISION["画像認識・OCR<br/>(OpenCV + RapidOCR / NCNN / ONNX)"]
        DB["データ永続化<br/>(SQLite v1 統合 DB)"]
    end

    subgraph Device ["デバイス制御層"]
        ADB["adbutils / uiautomator2<br/>(1280x720 取得・タッチ制御)"]
        GAME["『アズールレーン』エミュレータ / 実機<br/>(CN / EN / JP / TW)"]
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

## 動作環境と互換性

<table width="100%">
  <thead>
    <tr>
      <th width="20%">項目</th>
      <th width="36%">要件</th>
      <th width="44%">補足</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><b>Python ランタイム</b></td>
      <td><img src="https://img.shields.io/badge/Python-3.14.6%20~%20%3C3.14.14-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"></td>
      <td><code>uv</code> とルート直下の <code>.venv</code> で管理。配布ランチャー使用時は手動インストール不要です。</td>
    </tr>
    <tr>
      <td><b>Node.js（フロントエンドビルド）</b></td>
      <td><img src="https://img.shields.io/badge/Node.js-%3E%3D%2022.12.0-339933?style=flat-square&logo=nodedotjs&logoColor=white" alt="Node.js"></td>
      <td><code>frontend/</code> を改変・ビルドする場合のみ必要です（CI では Node.js 24 を使用）。</td>
    </tr>
    <tr>
      <td><b>画面解像度・接続</b></td>
      <td><img src="https://img.shields.io/badge/Resolution-1280x720%20(16%3A9)-0052cc?style=flat-square" alt="Resolution"></td>
      <td>ADB デバッグ可能な環境（16:9 <code>1280×720</code>・DPI 240）が必要です。</td>
    </tr>
    <tr>
      <td><b>対応 OS</b></td>
      <td><img src="https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-181717?style=flat-square" alt="OS"></td>
      <td>Linux ソース実行時は <code>libgl1</code>・<code>libglib2.0-0</code>・<code>libgomp1</code> が必要。スマホ単体運用は <a href="https://github.com/wess09/AzurPilot-for-Android">Android 版</a> をご覧ください。</td>
    </tr>
    <tr>
      <td><b>対応サーバー</b></td>
      <td><img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84?style=flat-square" alt="Servers"></td>
      <td>中国版（簡体字）・日本語版・英語版・繁体字版の画像資産と OCR ルールをそれぞれ収録。</td>
    </tr>
  </tbody>
</table>

---

## クイックスタート

<table width="100%">
  <tr>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/Step-01-blue?style=flat-square" alt="Step 1"><br>
        <h4>導入方法を選択</h4>
      </div>
      一般利用には<a href="https://azurpilot.com/download.html">公式ランチャー</a>または Linux ワンクリック導入がおすすめです。
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/Step-02-indigo?style=flat-square" alt="Step 2"><br>
        <h4>依存関係を同期</h4>
      </div>
      ランチャーは uv・Python 3.14・ADB を自動導入。ソース利用時は <code>uv sync --frozen --no-dev</code> を実行します。
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/Step-03-purple?style=flat-square" alt="Step 3"><br>
        <h4>コンソール起動</h4>
      </div>
      <code>uv run python gui.py</code> 実行後に <code>http://127.0.0.1:25548</code> を開くか、<code>--tui</code> で端末 UI を起動します。
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/Step-04-green?style=flat-square" alt="Step 4"><br>
        <h4>ゲーム設定を完了</h4>
      </div>
      <a href="#使用前の設定">使用前の設定</a> に沿ってゲーム内設定を変更し、ADB を接続すれば準備完了です。
    </td>
  </tr>
</table>

### 方法 A：デスクトップランチャー（推奨）

> 💡 **すぐ使える構成**：[AzurPilot ダウンロードページ](https://azurpilot.com/download.html) または [AzurPilotLauncher Releases](https://github.com/wess09/AzurPilotLauncher/releases/latest) から Windows / macOS / Linux 版ランチャーを取得できます。

### 方法 B：Linux ワンクリック導入

```shell
curl -fsSL https://azurpilot.com/install/deploy-image.sh | sudo -E bash
```

### 方法 C：ソースコードからの実行

```bash
# 1. ルートの .venv へ依存関係を同期（uv および Python >= 3.14.6 が必要）
uv sync --frozen --no-dev

# 2. WebUI を起動（既定 http://127.0.0.1:25548）
uv run python gui.py

# オプション：Textual ターミナル UI（SSH やヘッドレス環境向け）
uv run python gui.py --tui

# 開発ホットリロード：.py の変更を検知して WebUI を自動再構築（周回中は使用不可）
uv run python gui.py -r
```

詳細な起動オプションは [WebUI ランチャー文書](modules/entry/gui.md) および [TUI 文書](modules/entry/tui.md) をご覧ください。

> [!IMPORTANT]
> 使用前に必ず [使用前の設定](#使用前の設定) を完了してください。未設定のまま実行すると、画像認識失敗や処理停止の原因になります。

> [!WARNING]
> 本プロジェクトには実験的な機能が含まれています。利用前に `config/` 内の設定をバックアップし、異常時はログを添えてご報告ください。

---

## 使用前の設定

自動化を始める前に、ゲーム内設定を以下の通り変更してください：

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/設定-共通オプション-0052cc?style=flat-square" alt="General">
      <h4>メインメニュー → 右下の設定 → 左サイドバーのオプション</h4>
      <table>
        <thead>
          <tr><th>設定項目</th><th>推奨値</th></tr>
        </thead>
        <tbody>
          <tr><td>フレームレート設定</td><td><b>60 FPS</b></td></tr>
          <tr><td>大型作戦設定、TB チュートリアルの削減</td><td><b>オン</b></td></tr>
          <tr><td>大型作戦設定、自律時にアイテムを自動提出</td><td><b>オン</b></td></tr>
          <tr><td>大型作戦設定、安全海域で自律をデフォルトオン</td><td><b>オフ</b></td></tr>
          <tr><td>ストーリー自動再生</td><td><b>オン</b></td></tr>
          <tr><td>ストーリー自動再生速度調整</td><td><b>特急</b></td></tr>
          <tr><td>待機モード設定、待機モードを有効化</td><td><b>オフ</b></td></tr>
          <tr><td>その他の設定、重複キャラクター取得の通知</td><td><b>オフ</b></td></tr>
          <tr><td>その他の設定、快速交換の再確認ダイアログ</td><td><b>オフ</b></td></tr>
          <tr><td>その他の設定、決算キャラクターの表示</td><td><b>オフ</b></td></tr>
        </tbody>
      </table>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/設定-大型作戦・一括退役-00875a?style=flat-square" alt="OS & Retire">
      <h4>大型作戦 → 右上レーダー → 指令モジュール → 潜水艦支援</h4>
      <table>
        <thead>
          <tr><th>設定項目</th><th>推奨値</th></tr>
        </thead>
        <tbody>
          <tr><td>X 消費時に潜水艦出撃</td><td><b>チェックを外す</b></td></tr>
        </tbody>
      </table>
      <br>
      <h4>メインメニュー → 建造 → 退役 → 歯車アイコン → ワンクリック退役</h4>
      <table>
        <thead>
          <tr><th>設定項目</th><th>推奨値</th></tr>
        </thead>
        <tbody>
          <tr><td>選択優先度 1 / 2 / 3</td><td><b>R / SR / N</b></td></tr>
          <tr><td>満凸の同名艦船を所持時に残す数</td><td><b>残さない</b></td></tr>
          <tr><td>満凸の同名艦船が未所持時に残す数</td><td><b>満凸に必要な数または残さない</b></td></tr>
        </tbody>
      </table>
    </td>
  </tr>
</table>

> [!CAUTION]
> **画像認識の注意事項**：UI 要素を覆い隠すキャラクター装備エフェクト、特殊な動的スキン、および画面上に重なる外部オーバーレイ表示は外してからご利用ください。

---

## MCP サービス

AzurPilot は Model Context Protocol（MCP）サーバーを標準搭載しており、Claude Code・Cursor・Antigravity などの AI クライアントから直接操作できます。

> [!NOTE]
> - 既定では WebUI の `/mcp` 配下（ポート **`25548`**）で同時に起動し、`uv run python -m module.mcp.server_sse` による単独実行（ポート **`22268`**）も可能です。
> - **ポート競合の注意**：`22268` は OCR サービス（`OcrServerPort`）の既定ポートでもあります。同一マシン上で単独起動する際はポート競合にご注意ください。
> - **認証方式**：WebUI パスワード（`--key` / `config/deploy.yaml` の `Password`）を共有します。公開アドレス待機かつ未設定時はリポジトリ直下の `password.txt` に自動生成されます。未認証アクセスは `401` で拒否され、変更後は WebUI の再起動が必要です。

### クライアント接続設定

本サーバーはローカルの stdio コマンドではなくリモート HTTP（SSE トランスポート）として動作するため、`url` に加えて `"type": "sse"` を明示してください：

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/接続-ローカル環境-0052cc?style=flat-square" alt="Local MCP"><br><br>
      <pre lang="json">{
  "mcpServers": {
    "azurpilot": {
      "type": "sse",
      "url": "http://127.0.0.1:25548/mcp/sse",
      "headers": {
        "Authorization": "Bearer &lt;WebUI パスワード&gt;"
      }
    }
  }
}</pre>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/接続-クラウド%20%2F%20イントラネット-6f42c1?style=flat-square" alt="Remote MCP"><br><br>
      <pre lang="json">{
  "mcpServers": {
    "azurpilot": {
      "type": "sse",
      "url": "http://[IP_ADDRESS]:25548/mcp/sse",
      "headers": {
        "Authorization": "Bearer &lt;WebUI パスワード&gt;"
      }
    }
  }
}</pre>
    </td>
  </tr>
</table>

- `[IP_ADDRESS]` はサーバーまたは LAN IP に置き換え、ポートを変更している場合は合わせて修正してください。
- `X-API-Key: <WebUI パスワード>` ヘッダーも利用可能です。ヘッダー指定ができないクライアントではクエリ文字列 `?key=<WebUI パスワード>` も使えますが、URL 自体が認証情報になるため取り扱いにはご注意ください。

### MCP ツール一覧（全 25 個の `azurpilot_` ツール）

| カテゴリ | ツール名 | 機能 |
| --- | --- | --- |
| インスタンス管理 | `azurpilot_list_instances` | インスタンス、プロセス状態、実行中タスクの一覧取得 |
| | `azurpilot_get_context` | 状態・現在タスク・スケジュール/資源概要・直近エラー・端末機能を一括取得 |
| | `azurpilot_start_instance` / `azurpilot_stop_instance` | インスタンスの起動 / 停止 |
| タスク検索 | `azurpilot_search_tasks` | タスク ID・表示名・引数テキストや別名での検索 |
| | `azurpilot_get_task_schema` | パラメータ定義、既定値、選択肢、書き込み可否を取得 |
| 設定とスケジュール | `azurpilot_get_config` | タスクまたはパス単位で設定を取得し revision を返却 |
| | `azurpilot_patch_config` | revision 検証付きの一括原子的更新（`dry_run` 対応） |
| | `azurpilot_set_task_schedule` | 有効フラグと次回実行時刻を設定（予約済み ≠ 完了） |
| ログと観測 | `azurpilot_get_logs` | カーソル・レベル・キーワードによるログ取得 |
| 統計データ | `azurpilot_get_statistics` | 資源・大世界・委託・艦船経験値・ドロップ・研究・倉庫・資源フローを取得 |
| | `azurpilot_get_statistics_schema` | 統計フィールドのカテゴリ・指標キー・単位・説明一覧 |
| | `azurpilot_observe_device` | スクリーンショットと解像度・向き・取得時刻の取得 |
| デバイス制御 | `azurpilot_acquire_device_control` / `azurpilot_release_device_control` | スケジューラ停止後に `lease_id` を取得 / 解放（既定 30 分） |
| | `azurpilot_click` / `azurpilot_swipe` / `azurpilot_long_press` | 座標タップ・スワイプ・長押し（`lease_id` 必須） |
| | `azurpilot_input_text` / `azurpilot_press_key` | テキスト入力とキーイベント送信（`lease_id` 必須） |
| | `azurpilot_adb_shell` | ホワイトリスト内の読み取り専用 ADB 診断（`wm size`、`dumpsys battery` 等） |
| 操作確認 | `azurpilot_get_operation` | `operation_id` による書き込み処理の最終状態確認 |
| メンテナンス | `azurpilot_restart_emulator` | バインドされたエミュレータを再起動 |
| | `azurpilot_restart_adb` | グローバル ADB サービスを再起動 |
| | `azurpilot_update_application` | アプリケーション更新を要求（受付 ≠ 完了） |

全ツールで `inputSchema` / `outputSchema` と安定したエラーコードを定義しています。詳細は [MCP サービス文書](modules/entry/mcp-server.md) をご参照ください。

---

## 開発アクティビティ

<table width="100%">
  <thead>
    <tr>
      <th colspan="3" align="left">
        <img src="https://img.shields.io/badge/Metrics-Repo%20Activity-5C3EE8?style=flat-square&logo=github&logoColor=white" alt="Metrics">
        <b>開発アクティビティと CI 状況</b>
      </th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="33%">
        <b>コミット頻度</b><br>
        <img src="https://img.shields.io/github/commit-activity/m/wess09/AzurPilot?style=flat-square&color=00d4aa" alt="Commit Activity"><br>
        <small>月間コミット推移</small>
      </td>
      <td width="33%">
        <b>クローズ済み PR</b><br>
        <img src="https://img.shields.io/github/issues-pr-closed/wess09/AzurPilot?style=flat-square&color=6f42c1" alt="Closed PRs"><br>
        <small>処理済みプルリクエスト総数</small>
      </td>
      <td width="33%">
        <b>解決済み Issue</b><br>
        <img src="https://img.shields.io/github/issues-closed/wess09/AzurPilot?style=flat-square&color=28a745" alt="Closed Issues"><br>
        <small>クローズ済み Issue 統計</small>
      </td>
    </tr>
    <tr>
      <td width="33%">
        <b>開発ブランチ</b><br>
        <img src="https://img.shields.io/badge/Branch-dev%20%7C%20master-181717?style=flat-square&logo=git&logoColor=white" alt="Branches"><br>
        <small>開発統合・リリースブランチ</small>
      </td>
      <td width="33%">
        <b>CI パイプライン</b><br>
        <img src="https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="CI"><br>
        <small>Python 単体・Ruff・API スキーマ・Playwright</small>
      </td>
      <td width="33%">
        <b>最新コミット</b><br>
        <a href="https://github.com/wess09/AzurPilot/commits/dev"><img src="https://img.shields.io/github/last-commit/wess09/AzurPilot?style=flat-square&color=586069" alt="Last Commit"></a><br>
        <small>最新の更新履歴を確認</small>
      </td>
    </tr>
  </tbody>
</table>

---

## Star 推移

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date&theme=dark" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date" />
    <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date" width="100%" />
  </picture>
  <br>
  <sub>出典：<a href="https://star-history.com/#wess09/AzurPilot&Date">Star-History</a> · クリックでインタラクティブ表示</sub>
</div>

---

## 技術スタックと開発ガイド

### ディレクトリ構成

```
.
├── alas.py                 # コアスケジューラ CLI エントリポイント
├── gui.py                  # WebUI サーバー、--tui 端末 UI、-r ホットリロード
├── module/                 # 自動化コア・OCR・デバイス制御・API・MCP・設定システム
│   └── mcp/server_sse.py   # 単独起動用 MCP SSE サーバー（既定ポート 22268）
├── campaign/               # 通常海域・イベント・特殊海域スクリプト
├── frontend/               # React 19 + TypeScript + Vite WebUI とテスト群
├── assets/                 # CN / EN / JP / TW 各サーバー用 1280x720 画像資産
├── deploy/                 # 環境ブートストラップ・インストーラ・運用ツール
├── config/                 # 設定テンプレート・デプロイ設定・ユーザー設定
├── docs/modules/           # モジュール別設計ドキュメントと執筆ガイド
├── tests/                  # Python 単体テスト・契約/回帰テスト群
└── licenses/               # 152 件のサードパーティライセンスアーカイブ
```

### 開発・検証コマンド

```bash
# 開発用依存関係の同期
uv sync --frozen

# 静的解析（CI と同じ致命的エラー・未定義参照チェック）
uv run ruff check . --select E9,F63,F7,F82 --ignore F821,F722

# Python ユニットテスト
uv run python -m unittest discover -s tests

# 設定 YAML や画像資産変更後の生成更新
uv run -m module.config.config_updater
uv run -m dev_tools.button_extract

# バックエンド API やフロントエンド変更時の契約同期・ビルド検証
uv run python -m dev_tools.export_api_schema
npm run typecheck --prefix frontend
npm test --prefix frontend
```

### 使用技術と AI ツールチェーン

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Stack-バックエンド・画像認識-3776AB?style=flat-square&logo=python&logoColor=white" alt="Backend">
      <h4>コアランタイム・サービス層</h4>
      <table>
        <thead>
          <tr><th>コンポーネント</th><th>用途</th></tr>
        </thead>
        <tbody>
          <tr><td><b>Starlette / Uvicorn</b></td><td>非同期 HTTP / WebSocket v1 / 統合 MCP</td></tr>
          <tr><td><b>OpenCV / RapidOCR / NCNN</b></td><td>テンプレート照合・盤面認識・OCR</td></tr>
          <tr><td><b>ONNX Runtime / WindowsML</b></td><td>DirectML および Linux/ARM64 推論</td></tr>
          <tr><td><b>adbutils / uiautomator2</b></td><td>端末スクリーンショット取得・入力制御</td></tr>
          <tr><td><b>Textual / Rich / OpenAI / OnePush</b></td><td>TUI 端末、AI エラー診断、各種通知</td></tr>
        </tbody>
      </table>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Stack-フロント・AIツール-61DAFB?style=flat-square&logo=react&logoColor=black" alt="Frontend">
      <h4>WebUI スタック・開発ツール</h4>
      <table>
        <thead>
          <tr><th>コンポーネント / ツール</th><th>用途</th></tr>
        </thead>
        <tbody>
          <tr><td><b>React 19 / TypeScript / Vite 8</b></td><td>モダン SPA コンソールおよび最適化ビルド</td></tr>
          <tr><td><b>Tailwind CSS 4 / Radix UI</b></td><td>テーマトークン管理と UI プリミティブ</td></tr>
          <tr><td><b>ECharts / CodeMirror / XyFlow</b></td><td>グラフ可視化・YAML 編集・スケジュール図</td></tr>
          <tr><td><b>Playwright / Vitest</b></td><td>Mock / 実環境 E2E テストと単体テスト</td></tr>
          <tr><td><b>AI モデル・開発ツール</b></td><td>Gemini · GPT · Claude · GLM · MiMo · DeepSeek · Kimi · Qwen · DouBao / Claude Code · Codex · Cursor · Antigravity · TRAE · ZCode · OpenCode · MiMoCode</td></tr>
        </tbody>
      </table>
    </td>
  </tr>
</table>

---

## コミュニティとサポート

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <div align="center">
        <a href="https://github.com/wess09/AzurPilot/graphs/contributors">
          <img src="https://img.shields.io/badge/Community-Open%20Source%20Collaboration-blueviolet?style=for-the-badge&logo=github&logoColor=white" alt="Contributors">
        </a>
        <br><br>
        <h4>開発への参加とフィードバック</h4>
        <p>Issue での不具合報告や Pull Request によるバグ修正・海域対応・ドキュメント改善を歓迎しています。</p>
        <a href="https://github.com/wess09/AzurPilot/graphs/contributors"><img src="https://img.shields.io/badge/Contributors-一覧-181717?style=flat-square&logo=github&logoColor=white" alt="Contributors"></a>
        <a href="https://github.com/wess09/AzurPilot/issues/new/choose"><img src="https://img.shields.io/badge/Issue-作成する-0052cc?style=flat-square&logo=githubissues&logoColor=white" alt="New Issue"></a>
        <a href="modules/README.md"><img src="https://img.shields.io/badge/Docs-モジュール索引-00875a?style=flat-square" alt="Docs"></a>
      </div>
    </td>
    <td width="50%" valign="top">
      <div align="center">
        <a href="https://join.nanoda.work/#/">
          <img src="https://img.shields.io/badge/Community-Official%20Channels-d73a49?style=for-the-badge&logo=tencent-qq&logoColor=white" alt="QQ Community">
        </a>
        <br><br>
        <h4>公式サイト・コミュニティ</h4>
        <p>公式サイトでの導入ガイド確認や、QQ 交流グループでの情報交換にご参加ください。</p>
        <a href="https://azurpilot.com/"><img src="https://img.shields.io/badge/公式サイト-azurpilot.com-0052cc?style=flat-square&logo=google-chrome&logoColor=white" alt="Website"></a>
        <a href="https://azurpilot.com/download.html"><img src="https://img.shields.io/badge/ダウンロード-各OS版-28a745?style=flat-square" alt="Download"></a>
        <a href="https://join.nanoda.work/#/"><img src="https://img.shields.io/badge/QQ-交流グループ-d73a49?style=flat-square&logo=tencent-qq&logoColor=white" alt="QQ Group"></a>
      </div>
    </td>
  </tr>
</table>

### コントリビューター

AzurLaneAutoScript とそのコミュニティフォークをベースに開発されており、コントリビューター一覧には各リポジトリと上流の貢献者が含まれます：

*本プロジェクトのコントリビューター*

<a href="https://github.com/wess09/AzurPilot/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/AzurPilot&max=1000" alt="AzurPilot Contributors">
</a>

*ランチャー（[AzurPilotLauncher](https://github.com/wess09/AzurPilotLauncher) / [alas-launcher](https://github.com/wess09/alas-launcher)）*

<a href="https://github.com/wess09/AzurPilotLauncher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/AzurPilotLauncher&max=1000" alt="AzurPilotLauncher Contributors">
</a>

<a href="https://github.com/wess09/alas-launcher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/alas-launcher&max=1000" alt="Launcher Contributors">
</a>

*ALAS 元プロジェクトのコントリビューター*

<a href="https://github.com/LmeSzinc/AzurLaneAutoScript/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=LmeSzinc/AzurLaneAutoScript&max=1000" alt="AzurLaneAutoScript Contributors">
</a>

---

## ライセンス

<table width="100%">
  <tr>
    <td width="100%">
      <img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square" alt="GPL-3.0">
      <b>オープンソースライセンス</b>
      <p>本プロジェクトは上流の <a href="https://github.com/LmeSzinc/AzurLaneAutoScript">AzurLaneAutoScript</a> と同じく <a href="../LICENSE">GNU General Public License v3.0 (GPL-3.0)</a> に準拠します。ランチャーも GPL-3.0、Android ホストプロジェクトは AGPL-3.0 で提供されています。</p>
      <p>依存する 152 個の上流・サードパーティ製コンポーネントのライセンス全文は <a href="../licenses">licenses/</a> ディレクトリに収録されています。利用・改変・再配布の際は各ライセンス条項も遵守してください。</p>
    </td>
  </tr>
</table>

---

## スポンサー

<p align="center">
  <a href="https://afdian.com/a/miaonaa">
    <img src="images/afdian.jfif" alt="爱发电" width="200">
  </a>
  <br>
  <b>本プロジェクトを支援（サーバー維持費や新モデルのトレーニング等に充当）</b>
</p>

<div align="center">
  <sub>AzurPilot はオープンソースライセンスの下でコミュニティにより保守されています。<a href="https://github.com/wess09/AzurPilot/issues">Issue</a> や <a href="https://github.com/wess09/AzurPilot/pulls">Pull Request</a> での貢献を歓迎します。</sub>
</div>
