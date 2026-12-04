<div align="center">

<img src="docs/images/logo.webp" alt="AzurPilot Logo" width="360">

# AzurPilot

**全功能《碧蓝航线》自动化助手 · 大世界侵蚀循环 · WebUI / TUI / MCP 多端协同**

基于 [AzurLaneAutoScript](https://github.com/LmeSzinc/AzurLaneAutoScript) 持续演化，集成多社区分支、现代前后端架构与 AI 辅助工具链；通过 ADB / uiautomator2 驱动安卓模拟器或真机，以 OpenCV 图像匹配与多后端 OCR 自动完成全服游戏任务（支持 CN / EN / JP / TW 四服）。

<p align="center">
  <b>简体中文</b> |
  <a href="docs/README.zh-TW.md">繁體中文</a> |
  <a href="docs/README.en.md">English</a> |
  <a href="docs/README.ja.md">日本語</a> |
  <a href="docs/README.ko.md">한국어</a>
</p>

---

<!-- 核心环境与架构标签组 -->
<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-blue.svg?style=flat-square" alt="License: GPL-3.0"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.14.6%2B-3776AB.svg?style=flat-square&logo=python&logoColor=white" alt="Python 3.14.6+"></a>
  <a href="https://github.com/astral-sh/uv"><img src="https://img.shields.io/badge/Packaging-uv-DE5FE9.svg?style=flat-square" alt="Packaging: uv"></a>
  <a href="https://react.dev/"><img src="https://img.shields.io/badge/WebUI-React%2019%20%2B%20Vite-61DAFB.svg?style=flat-square&logo=react&logoColor=black" alt="WebUI: React 19 + Vite"></a>
  <a href="https://textual.textualize.io/"><img src="https://img.shields.io/badge/TUI-Textual-181717.svg?style=flat-square" alt="TUI: Textual"></a>
  <img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84.svg?style=flat-square" alt="Servers: CN | EN | JP | TW">
</p>

<!-- 视觉识别与扩展能力标签组 -->
<p align="center">
  <img src="https://img.shields.io/badge/Vision-OpenCV%20%7C%20RapidOCR%20%7C%20NCNN-5C3EE8.svg?style=flat-square&logo=opencv&logoColor=white" alt="Vision">
  <img src="https://img.shields.io/badge/Runtime-ONNX%20%7C%20WindowsML-0078D6.svg?style=flat-square" alt="ONNX / WindowsML">
  <a href="docs/modules/entry/mcp-server.md"><img src="https://img.shields.io/badge/MCP-25%20Tools%20(SSE)-00875a.svg?style=flat-square" alt="MCP: 25 Tools"></a>
  <img src="https://img.shields.io/badge/AI%20Diag-OpenAI%20SDK-412991.svg?style=flat-square" alt="AI Diagnostics">
  <img src="https://img.shields.io/badge/Tunnel-Cloudflare-F38020.svg?style=flat-square&logo=cloudflare&logoColor=white" alt="Cloudflare Tunnel">
  <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></a>
</p>

<!-- 仓库动态与社区指标标签组 -->
<p align="center">
  <a href="https://github.com/wess09/AzurPilot/stargazers"><img src="https://img.shields.io/github/stars/wess09/AzurPilot?style=flat-square&color=f5a623&label=Stars" alt="Stars"></a>
  <a href="https://github.com/wess09/AzurPilot/network/members"><img src="https://img.shields.io/github/forks/wess09/AzurPilot?style=flat-square&color=58a6ff&label=Forks" alt="Forks"></a>
  <a href="https://github.com/wess09/AzurPilot/issues"><img src="https://img.shields.io/github/issues/wess09/AzurPilot?style=flat-square&color=d73a49&label=Issues" alt="Open Issues"></a>
  <a href="https://github.com/wess09/AzurPilot/issues-pr"><img src="https://img.shields.io/github/issues-pr/wess09/AzurPilot?style=flat-square&color=ffb703&label=Pull%20Requests" alt="Pull Requests"></a>
  <a href="https://github.com/wess09/AzurPilot/commits/dev"><img src="https://img.shields.io/github/last-commit/wess09/AzurPilot?style=flat-square&color=586069&label=Last%20Commit" alt="Last Commit"></a>
  <a href="https://github.com/wess09/AzurPilot/graphs/commit-activity"><img src="https://img.shields.io/github/commit-activity/m/wess09/AzurPilot?style=flat-square&color=8957e5&label=Commit%20Activity" alt="Commit Activity"></a>
</p>

<p align="center">
  <a href="#工程总览与指标">工程总览</a> •
  <a href="#界面预览">界面预览</a> •
  <a href="#关联生态工程">关联生态</a> •
  <a href="#核心特性">核心特性</a> •
  <a href="#系统架构全景">系统架构</a> •
  <a href="#环境规格与兼容性">环境规格</a> •
  <a href="#快速开始">快速开始</a> •
  <a href="#使用前设置">使用前设置</a> •
  <a href="#mcp-服务">MCP 服务</a> •
  <a href="#研发活跃度">研发活跃</a> •
  <a href="#star-增长趋势">增长趋势</a> •
  <a href="#技术栈与开发指南">技术栈</a> •
  <a href="#社区生态与支持">社区支持</a>
</p>

</div>

---

## 工程总览与指标

<table width="100%">
  <thead>
    <tr>
      <th colspan="4" align="left">
        <img src="https://img.shields.io/badge/Project%20Overview-AzurPilot-181717?style=flat-square&logo=github&logoColor=white" alt="Overview">
        <b>工程核心运行与研发指标</b>
      </th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="25%"><b>开源许可证</b><br><a href="LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square" alt="GPL-3.0"></a></td>
      <td width="25%"><b>Python 运行时</b><br><img src="https://img.shields.io/badge/Python-3.14.6%2B%20%2B%20uv-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python Runtime"></td>
      <td width="25%"><b>控制台界面</b><br><img src="https://img.shields.io/badge/WebUI-React%2019%20%7C%20TUI-61DAFB?style=flat-square&logo=react&logoColor=black" alt="WebUI"></td>
      <td width="25%"><b>自动化检查</b><br><a href="https://github.com/wess09/AzurPilot/actions"><img src="https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="CI Status"></a></td>
    </tr>
    <tr>
      <td width="25%"><b>代码库体积</b><br><img src="https://img.shields.io/github/repo-size/wess09/AzurPilot?style=flat-square&color=586069" alt="Repo Size"></td>
      <td width="25%"><b>主要开发语言</b><br><img src="https://img.shields.io/github/languages/top/wess09/AzurPilot?style=flat-square&color=3776AB" alt="Top Language"></td>
      <td width="25%"><b>支持游戏区服</b><br><img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84?style=flat-square" alt="Servers"></td>
      <td width="25%"><b>默认服务端口</b><br><img src="https://img.shields.io/badge/Port-25548%20%7C%20MCP%2022268-00875a?style=flat-square" alt="Ports"></td>
    </tr>
    <tr>
      <td colspan="4">
        <b>快速操作快捷入口：</b>
        <a href="https://azurpilot.com/"><img src="https://img.shields.io/badge/Web-AzurPilot%20官网-0052cc?style=flat-square&logo=google-chrome&logoColor=white" alt="Website"></a>
        <a href="https://azurpilot.com/download.html"><img src="https://img.shields.io/badge/Download-获取各平台客户端-28a745?style=flat-square&logo=github&logoColor=white" alt="Download"></a>
        <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://img.shields.io/badge/Wiki-Ask%20DeepWiki-6366F1?style=flat-square" alt="Ask DeepWiki"></a>
        <a href="https://join.nanoda.work/#/"><img src="https://img.shields.io/badge/QQ-加入交流群-d73a49?style=flat-square&logo=tencent-qq&logoColor=white" alt="QQ Group"></a>
        <a href="https://github.com/wess09/AzurPilot/issues/new/choose"><img src="https://img.shields.io/badge/Issue-提交反馈-f5a623?style=flat-square&logo=githubissues&logoColor=white" alt="New Issue"></a>
        <a href="https://github.com/wess09/AzurPilot/pulls"><img src="https://img.shields.io/badge/PR-参与代码共建-6f42c1?style=flat-square&logo=git&logoColor=white" alt="Pull Request"></a>
      </td>
    </tr>
  </tbody>
</table>

---

<table width="100%">
  <tr>
    <td width="70%" valign="middle">
      <img src="https://img.shields.io/badge/AI%20Doc-DeepWiki-6366F1?style=flat-square" alt="DeepWiki Tag"><br>
      <h3>Ask DeepWiki 代码库智能问答</h3>
      <p>想了解调度器循环、大世界智能规划、WebSocket 协议、MCP 工具契约或模块文档定位？直接向已索引本仓库的 DeepWiki 发起提问，快速获取架构解读与源码导引；也可直接查阅仓库内的 <a href="docs/modules/README.md">模块文档索引</a>。</p>
      <div>
        <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></a>
        <a href="docs/modules/README.md"><img src="https://img.shields.io/badge/Docs-模块文档索引-0052cc?style=flat-square" alt="Module Docs"></a>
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
      <h3>如果 AzurPilot 为你带来了便利</h3>
      <p>本项目核心改进与新架构大量采用 AI 辅助编码（VibeCoding），可能仍存在边界问题，非常欢迎通过 Issue 反馈或直接提交 Pull Request 共同完善！如果项目对你有帮助，欢迎点亮右侧 Star。</p>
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

## 界面预览

<div align="center">
  <img src="docs/images/GUI.png" alt="AzurPilot WebUI 主页预览" width="800">
  <p><b>WebUI 运行总览</b> · 支持多实例调度、实时资源看板、AI 错误诊断日志、统计图表与多套明暗/毛玻璃主题</p>
  <p>
    <img src="https://img.shields.io/badge/Themes-Modern%20Light%20%7C%20Dark%20%7C%20Minimal-0052cc?style=flat-square" alt="Themes">
    <img src="https://img.shields.io/badge/Material-Glass%20%7C%20Plain-6366F1?style=flat-square" alt="Material">
    <img src="https://img.shields.io/badge/Default%20URL-127.0.0.1%3A25548-28a745?style=flat-square" alt="Default URL">
  </p>
</div>

---

## 关联生态工程

本项目与跨平台启动器、移动端运行环境及社区项目紧密协同，生态矩阵如下：

<table width="100%">
  <tr>
    <td width="33%" valign="top">
      <div align="center">
        <a href="https://github.com/wess09/AzurPilot">
          <img src="https://img.shields.io/badge/Repository-AzurPilot-181717?style=for-the-badge&logo=github&logoColor=white" alt="AzurPilot">
        </a>
      </div>
      <br>
      <b>核心自动化引擎 (当前项目)</b>
      <p>全功能《碧蓝航线》自动化脚本核心，集成 WebUI、Textual TUI、MCP SSE 服务、视觉识别引擎与多维度数据统计。</p>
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
      <b>跨平台桌面启动器</b>
      <p>基于 Tauri 2 + Rust 构建的 Windows / macOS / Linux 原生桌面启动器，内置 uv 与 Python 3.14.x 一键部署与更新管理（亦维护过 <a href="https://github.com/wess09/alas-launcher">alas-launcher</a>）。</p>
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
      <b>Android 移动端运行环境</b>
      <p>通过内置 Ubuntu 24.04 + PRoot 实现手机端免 Root 运行，支持后台虚拟屏无感挂机、悬浮窗、独立 NPU OCR 加速与 SharedMemory 截屏。</p>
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
      <b>上游奠基项目 (ALAS)</b>
      <p>AzurLaneAutoScript 原版仓库，《碧蓝航线》视觉识别框架与状态循环范式的发源地，本项目的自动化基座由此演进。</p>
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
      <b>社区多平台与本地化分支</b>
      <p>• <a href="https://github.com/nnieie/AzurPilot">AzurPilot 树莓派版</a>：面向树莓派 / Termux 真机的 CN 部署适配。<br>• <a href="https://github.com/AliceLiddell01/AzurPilot-private-Ru">AzurPilot-private-Ru</a>：精简外部网络依赖并支持可控更新的俄语个人分支。</p>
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
      <b>运维工具与移动端网关</b>
      <p>• <a href="https://github.com/lajiovo/PerseusAutoScript">PerseusAutoScript</a>：面向 AzurPilot 的综合运维工具库（后台静默、闭环自愈、多端推送）。<br>• <a href="https://github.com/syyxl3111/AzurRem">AzurRem</a>：Kotlin + Jetpack Compose 重写的原生安卓客户端与 PC 网关。</p>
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
      <img src="https://img.shields.io/badge/模块-全玩法调度-0052cc?style=flat-square" alt="Tag"><br>
      <h3>全自动战役与港区日常</h3>
      <p>完整支持主线/困难/共斗/SP/EX/作战档案地图自律推进与心情控制，并涵盖委托、科研、后宅、战术学院、商店采购、一键退役、岛屿经营（Island）与私密宿舍。</p>
      <div>
        <img src="https://img.shields.io/badge/战役-主线%20%7C%20活动%20%7C%20档案-blue?style=flat-square" alt="Campaign">
        <img src="https://img.shields.io/badge/港区-委托%20%7C%20科研%20%7C%20退役-teal?style=flat-square" alt="Daily">
        <img src="https://img.shields.io/badge/拓展-岛屿%20%7C%20私密宿舍-orange?style=flat-square" alt="Island">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模块-大型作战-00875a?style=flat-square" alt="Tag"><br>
      <h3>大世界（Operation Siren）智能循环</h3>
      <p>自动执行侵蚀海域压制、隐秘/深渊海域挑战、余烬信标（Meta Showdown）、港口商店轮询补给与智能行动力规划，兼顾低损巡航与高收益刷取。</p>
      <div>
        <img src="https://img.shields.io/badge/玩法-侵蚀循环%20%7C%20深渊%20%7C%20信标-brightgreen?style=flat-square" alt="OS">
        <img src="https://img.shields.io/badge/策略-智能行动力调度-blue?style=flat-square" alt="AP Strategy">
        <img src="https://img.shields.io/badge/保障-心情与自律防卡死-orange?style=flat-square" alt="Guard">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模块-视觉识别-5C3EE8?style=flat-square" alt="Tag"><br>
      <h3>计算机视觉与多后端 OCR</h3>
      <p>基于 1280×720 标准截图体系，结合 OpenCV 模板匹配、色域统计与透视地图网格识别；集成 RapidOCR / NCNN 及 ONNX Runtime（支持 Windows ML / CPU），全服资产独立提取。</p>
      <div>
        <img src="https://img.shields.io/badge/图像-OpenCV%20%2B%20Numba-5C3EE8?style=flat-square" alt="OpenCV">
        <img src="https://img.shields.io/badge/文字-RapidOCR%20%7C%20NCNN-purple?style=flat-square" alt="OCR">
        <img src="https://img.shields.io/badge/加速-ONNX%20%2F%20WindowsML-0078D6?style=flat-square" alt="WindowsML">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模块-WebUI控制台-172b4d?style=flat-square" alt="Tag"><br>
      <h3>现代化 WebUI 控制台</h3>
      <p>前端采用 React 19 + TypeScript + Vite 8 + Tailwind CSS 4 构建，通过 WebSocket v1 分片传输实时输出调度进度、结构化日志、截图预览与多实例标签页切换。</p>
      <div>
        <img src="https://img.shields.io/badge/前端-React%2019%20%2B%20Vite%208-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React 19">
        <img src="https://img.shields.io/badge/协议-WebSocket%20v1%20分片-009688?style=flat-square" alt="WS v1">
        <img src="https://img.shields.io/badge/外观-明暗%20%2F%20毛玻璃%20%2F%20壁纸-blue?style=flat-square" alt="Themes">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模块-终端界面-403294?style=flat-square" alt="Tag"><br>
      <h3>Textual 终端界面（TUI）</h3>
      <p>通过 <code>uv run python gui.py --tui</code> 启动纯终端交互界面，基于 Textual + Rich 打造，专为 Linux 服务器、SSH 会话与无图形桌面环境提供轻量控制与配置能力。</p>
      <div>
        <img src="https://img.shields.io/badge/框架-Textual%20%2B%20Rich-purple?style=flat-square" alt="Textual">
        <img src="https://img.shields.io/badge/场景-SSH%20%2F%20无头服务器-lightgrey?style=flat-square" alt="Headless">
        <img src="https://img.shields.io/badge/入口-gui.py%20--tui-blue?style=flat-square" alt="TUI Flag">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模块-AI协同-00875a?style=flat-square" alt="Tag"><br>
      <h3>MCP SSE 服务接入 AI Agent</h3>
      <p>默认随 WebUI 挂载 <code>/mcp/sse</code>（25548），亦可通过 <code>-m module.mcp.server_sse</code> 独立部署（22268）；提供 25 个结构化 <code>azurpilot_</code> 工具，支持搜索任务、事务改配、日志读取与设备接管。</p>
      <div>
        <img src="https://img.shields.io/badge/协议-MCP%20SSE-00875a?style=flat-square" alt="MCP SSE">
        <img src="https://img.shields.io/badge/工具-25%20个结构化接口-blue?style=flat-square" alt="25 Tools">
        <img src="https://img.shields.io/badge/控制-lease_id%20安全接管-orange?style=flat-square" alt="Lease">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模块-统计分析-de350b?style=flat-square" alt="Tag"><br>
      <h3>数据看板、船坞底账与资源流向</h3>
      <p>整合 SQLite v1 持久化总库与 ECharts 可视化图表，提供资源趋势、桑基流向图、大世界/掉落/科研统计、共享船坞扫描底账、舰队科技及心智单元计算器。</p>
      <div>
        <img src="https://img.shields.io/badge/图表-ECharts%20趋势%20%2B%20桑基图-red?style=flat-square" alt="ECharts">
        <img src="https://img.shields.io/badge/舰队-科技%20%2B%20心智计算器-blue?style=flat-square" alt="Fleet">
        <img src="https://img.shields.io/badge/存储-SQLite%20v1-green?style=flat-square" alt="SQLite">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模块-智能诊断-ff5630?style=flat-square" alt="Tag"><br>
      <h3>AI 错误分析诊断与多端通知</h3>
      <p>集成 OpenAI SDK 对脚本异常现场进行智能分析、提取根因并生成处置建议报告；结合 OnePush 多渠道推送与 Discord Rich Presence 实时汇报运行状态。</p>
      <div>
        <img src="https://img.shields.io/badge/LLM-OpenAI%20报错归因-412991?style=flat-square" alt="OpenAI">
        <img src="https://img.shields.io/badge/推送-OnePush%20多平台-brightgreen?style=flat-square" alt="OnePush">
        <img src="https://img.shields.io/badge/状态-Discord%20RPC-5865F2?style=flat-square" alt="Discord RPC">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模块-远程安全-0057ff?style=flat-square" alt="Tag"><br>
      <h3>远程访问与凭据保险库</h3>
      <p>支持 Cloudflare 隧道（<code>pyflared</code>）安全映射、WebUI 与 MCP 统一密码校验（<code>--key</code> / <code>password.txt</code>）及硬件 TPM / DPAPI 保护的实例账号保险库。</p>
      <div>
        <img src="https://img.shields.io/badge/穿透-Cloudflare%20Tunnel-F38020?style=flat-square" alt="Cloudflare">
        <img src="https://img.shields.io/badge/加密-TPM%20%2F%20DPAPI%20保险库-blue?style=flat-square" alt="Vault">
        <img src="https://img.shields.io/badge/鉴权-Bearer%20%7C%20X--API--Key-teal?style=flat-square" alt="Auth">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/模块-多端生态-ff991f?style=flat-square" alt="Tag"><br>
      <h3>跨平台部署与热开发工作流</h3>
      <p>配合 <code>uv</code> 锁定环境，支持启动器开箱即用、Linux 一键脚本、Docker/源码部署以及 <code>gui.py -r</code> 自动监听重载；同时为桌面启动器与 Android 容器提供核心后端支撑。</p>
      <div>
        <img src="https://img.shields.io/badge/包管理-uv.lock%20零漂移-DE5FE9?style=flat-square" alt="uv.lock">
        <img src="https://img.shields.io/badge/调试-gui.py%20-r%20自动重建-orange?style=flat-square" alt="Hot Reload">
        <img src="https://img.shields.io/badge/兼容-Win%20%7C%20Mac%20%7C%20Linux%20%7C%20Android-3DDC84?style=flat-square" alt="Cross Platform">
      </div>
    </td>
  </tr>
</table>

---

## 系统架构全景

项目采用前后端与调度进程隔离设计，控制入口、视觉引擎与持久化层之间通过明确契约协作：

```mermaid
graph TD
    subgraph Clients ["控制端与生态接入"]
        WEB["React 19 WebUI<br/>(127.0.0.1:25548 · 实时日志 / 看板 / 配置)"]
        TUI["Textual TUI<br/>(gui.py --tui · 终端快捷键运维)"]
        MCP["MCP Client / AI Agent<br/>(/mcp/sse 或独立 22268 · 25 个工具)"]
        HOST["外部宿主<br/>(AzurPilotLauncher / Android 容器)"]
    end

    subgraph Runtime ["API 与进程运行时层 (Starlette / Uvicorn)"]
        API["WebSocket v1 API<br/>(分片通道 / 鉴权 / 配置事务 / 契约校验)"]
        PROC["实例工作进程管理器<br/>(单实例隔离 / 状态机 / 崩溃回收)"]
        LLM["运维增强服务<br/>(LLM 错误诊断 / OnePush / Cloudflare 隧道)"]
    end

    subgraph Engine ["自动化引擎与存储 (module/ & campaign/)"]
        SCHED["任务调度器 & 配置系统<br/>(YAML 定义 -> config_generated.py)"]
        TASKS["业务模块<br/>(战役 / 大世界 / 委托 / 科研 / 退役 / 岛屿 / 舰队)"]
        VISION["视觉与 OCR 管线<br/>(OpenCV 模板识别 + RapidOCR / NCNN / ONNX)"]
        DB["数据持久化<br/>(SQLite v1 总库 / 掉落与统计报表)"]
    end

    subgraph Device ["设备控制层"]
        ADB["adbutils / uiautomator2<br/>(1280x720 截图与触控注入)"]
        GAME["《碧蓝航线》模拟器或真机<br/>(CN / EN / JP / TW 四服)"]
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

## 环境规格与兼容性

<table width="100%">
  <thead>
    <tr>
      <th width="20%">维度</th>
      <th width="36%">最低 / 准入要求</th>
      <th width="44%">说明与补充建议</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><b>Python 环境</b></td>
      <td><img src="https://img.shields.io/badge/Python-3.14.6%20~%20%3C3.14.14-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"></td>
      <td>通过 <code>uv</code> 与根目录 <code>.venv</code> 严格锁定依赖；发布版启动器内置全套运行时，无需手动安装。</td>
    </tr>
    <tr>
      <td><b>Node.js（前端构建）</b></td>
      <td><img src="https://img.shields.io/badge/Node.js-%3E%3D%2022.12.0-339933?style=flat-square&logo=nodedotjs&logoColor=white" alt="Node.js"></td>
      <td>仅在源码修改或从源码构建 <code>frontend/</code> 时需要；CI 使用 Node.js 24 验证构建。</td>
    </tr>
    <tr>
      <td><b>游戏端与分辨率</b></td>
      <td><img src="https://img.shields.io/badge/Resolution-1280x720%20(16%3A9)-0052cc?style=flat-square" alt="Resolution"></td>
      <td>需支持 ADB 调试（16:9 <code>1280×720</code>，DPI 240）；兼容主流 Windows/macOS 安卓模拟器及真机。</td>
    </tr>
    <tr>
      <td><b>系统运行平台</b></td>
      <td><img src="https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-181717?style=flat-square" alt="OS"></td>
      <td>Linux 源码运行图形相关依赖需安装系统库 <code>libgl1</code>、<code>libglib2.0-0</code>、<code>libgomp1</code>；移动端可使用 <a href="https://github.com/wess09/AzurPilot-for-Android">Android 版</a>。</td>
    </tr>
    <tr>
      <td><b>支持区服</b></td>
      <td><img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84?style=flat-square" alt="Servers"></td>
      <td>国服（官服 / B 服）、日服、美服、台服图像模板与 OCR 规则独立维护，可在各实例配置内切换。</td>
    </tr>
  </tbody>
</table>

---

## 快速开始

<table width="100%">
  <tr>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/步骤-01-blue?style=flat-square" alt="Step 1"><br>
        <h4>选择运行方式</h4>
      </div>
      普通用户推荐直接下载 <a href="https://azurpilot.com/download.html">官网启动器</a> 或使用 Linux 一键脚本；开发者可直接拉取仓库源码运行。
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/步骤-02-indigo?style=flat-square" alt="Step 2"><br>
        <h4>就绪依赖环境</h4>
      </div>
      启动器自动部署 uv、Python 3.14、ADB 与前端资源；源码用户执行 <code>uv sync --frozen --no-dev</code> 即可同步依赖。
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/步骤-03-purple?style=flat-square" alt="Step 3"><br>
        <h4>启动控制台</h4>
      </div>
      运行 <code>uv run python gui.py</code> 后访问 <code>http://127.0.0.1:25548</code>，或追加 <code>--tui</code> 在终端内操作。
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/步骤-04-green?style=flat-square" alt="Step 4"><br>
        <h4>完成游戏设置</h4>
      </div>
      按 <a href="#使用前设置">使用前设置</a> 调整游戏内选项并开启模拟器 ADB 调试，即可启动自动巡航。
    </td>
  </tr>
</table>

### 方式一：桌面启动器（推荐）

> 💡 **开箱即用**：前往 [AzurPilot 官网下载页](https://azurpilot.com/download.html) 或 [AzurPilotLauncher Releases](https://github.com/wess09/AzurPilotLauncher/releases/latest) 获取 Windows / macOS / Linux 启动器，内置环境管理、自动更新与系统托盘保活。

### 方式二：Linux 一键部署

```shell
curl -fsSL https://azurpilot.com/install/deploy-image.sh | sudo -E bash
```

### 方式三：源码运行与开发调试

```bash
# 1. 同步生产依赖到根目录 .venv（需提前安装 uv，Python >= 3.14.6）
uv sync --frozen --no-dev

# 2. 启动 WebUI（默认访问 http://127.0.0.1:25548）
uv run python gui.py

# 可选：启动 Textual 终端界面（适合 SSH / 无图形界面服务器）
uv run python gui.py --tui

# 开发热重载：监听 .py 变更后自动重建 WebUI（会重启运行中的实例，请勿在挂机时使用）
uv run python gui.py -r
```

更多启动参数与工作模式详见 [WebUI 启动器文档](docs/modules/entry/gui.md) 与 [TUI 终端文档](docs/modules/entry/tui.md)。

> [!IMPORTANT]
> 本项目包含大量自动化逻辑与图像识别功能，使用前务必完成下方 [使用前设置](#使用前设置)，否则可能导致识别失败、流程卡住或任务无法正常执行。

> [!WARNING]
> 本项目包含实验性功能，使用前建议备份 `config/` 下配置文件，发现异常时欢迎携日志与截图提交反馈。

---

## 使用前设置

使用前必须按照以下标准修改游戏内设置：

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/设置区-系统与通用选项-0052cc?style=flat-square" alt="General">
      <h4>主界面 → 右下角设置 → 左侧边栏选项</h4>
      <table>
        <thead>
          <tr><th>设置名称</th><th>推荐值</th></tr>
        </thead>
        <tbody>
          <tr><td>帧数设置</td><td><b>60 帧</b></td></tr>
          <tr><td>大型作战设置，减少 TB 引导</td><td><b>开</b></td></tr>
          <tr><td>大型作战设置，自律时自动提交道具</td><td><b>开</b></td></tr>
          <tr><td>大型作战设置，安全海域默认开启自律</td><td><b>关</b></td></tr>
          <tr><td>剧情自动播放</td><td><b>开启</b></td></tr>
          <tr><td>剧情自动播放速度调整</td><td><b>特快</b></td></tr>
          <tr><td>待机模式设置，启用待机模式</td><td><b>关</b></td></tr>
          <tr><td>其他设置，重复角色获得提示</td><td><b>关</b></td></tr>
          <tr><td>其他设置，快速更换二次确认界面</td><td><b>关</b></td></tr>
          <tr><td>其他设置，展示结算角色</td><td><b>关</b></td></tr>
        </tbody>
      </table>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/设置区-大型作战与一键退役-00875a?style=flat-square" alt="OS & Retire">
      <h4>大型作战 → 右上角雷达 → 指令模块 → 潜艇支援</h4>
      <table>
        <thead>
          <tr><th>设置名称</th><th>推荐值</th></tr>
        </thead>
        <tbody>
          <tr><td>X 消耗时潜艇出击</td><td><b>取消勾选</b></td></tr>
        </tbody>
      </table>
      <br>
      <h4>主界面 → 建造 → 退役 → 左侧齿轮 → 一键退役设置</h4>
      <table>
        <thead>
          <tr><th>设置名称</th><th>推荐值</th></tr>
        </thead>
        <tbody>
          <tr><td>选择优先级 1 / 2 / 3</td><td><b>R / SR / N</b></td></tr>
          <tr><td>拥有满星同名舰船时，保留数量</td><td><b>不保留</b></td></tr>
          <tr><td>没有满星同名舰船时，保留数量</td><td><b>满星所需或不保留</b></td></tr>
        </tbody>
      </table>
    </td>
  </tr>
</table>

> [!CAUTION]
> **图像识别注意事项**：请尽量移除或避开**角色设备装备特效**、**遮挡按钮的动态皮肤**以及**任何可能遮盖游戏原生 UI 元素的悬浮挂件**，避免模板匹配失败。

---

## MCP 服务

AzurPilot 内置 MCP（Model Context Protocol）服务端，可直接被支持 MCP 的 AI 客户端（如 Claude Code、Cursor、Antigravity 等）接入与操控。

> [!NOTE]
> - MCP 服务默认随 WebUI 启动并挂载于 `/mcp` 路径下（WebUI 默认端口 **`25548`**），也可通过 `uv run python -m module.mcp.server_sse` 独立运行（独立端口 **`22268`**）。
> - **端口冲突提示**：`22268` 并非 MCP 专用端口，OCR 服务（`OcrServerPort`）默认也使用该端口；同机运行独立 MCP 时请留意端口占用冲突。
> - **鉴权复用**：MCP 复用 WebUI 密码（`--key` / `config/deploy.yaml` 的 `Password`）；监听公网且未设密码时会自动生成并写入根目录 `password.txt`。未携带凭据将返回 `401`，修改密码后需重启 WebUI 生效。

### 客户端连接配置

本服务为远程 HTTP 服务（SSE 传输）而非本地 stdio 命令，请在 `mcpServers` 中填写 `url` 并显式声明 `"type": "sse"`（部分客户端默认优先尝试 Streamable HTTP）：

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/连接方式-本机回环-0052cc?style=flat-square" alt="Local MCP"><br><br>
      <pre lang="json">{
  "mcpServers": {
    "azurpilot": {
      "type": "sse",
      "url": "http://127.0.0.1:25548/mcp/sse",
      "headers": {
        "Authorization": "Bearer &lt;WebUI 密码&gt;"
      }
    }
  }
}</pre>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/连接方式-云服务器%20%2F%20内网-6f42c1?style=flat-square" alt="Remote MCP"><br><br>
      <pre lang="json">{
  "mcpServers": {
    "azurpilot": {
      "type": "sse",
      "url": "http://[IP_ADDRESS]:25548/mcp/sse",
      "headers": {
        "Authorization": "Bearer &lt;WebUI 密码&gt;"
      }
    }
  }
}</pre>
    </td>
  </tr>
</table>

- 将 `[IP_ADDRESS]` 替换为实际服务器或内网地址；如修改了 WebUI 端口请同步更新 URL 中的端口。
- 支持使用 `X-API-Key: <WebUI 密码>` 请求头替代 `Authorization`。无法自定义请求头的客户端可将密码放入查询参数 `http://[IP_ADDRESS]:25548/mcp/sse?key=<WebUI 密码>`（注意 URL 本身即凭据，切勿外泄或截图分享）。

### MCP 工具清单（共 25 个 `azurpilot_` 工具）

| 类别 | 工具名称 | 功能 |
| --- | --- | --- |
| 实例管理 | `azurpilot_list_instances` | 列出实例及进程状态、当前任务 |
| | `azurpilot_get_context` | 一次获取状态、当前任务、调度/资源摘要、最近错误与设备能力 |
| | `azurpilot_start_instance` / `azurpilot_stop_instance` | 启动 / 停止实例工作进程 |
| 任务发现 | `azurpilot_search_tasks` | 按任务标识、中文名、参数文案查找任务；支持常见口语别名 |
| | `azurpilot_get_task_schema` | 读取参数定义、默认值、可选值与可写性 |
| 配置与调度 | `azurpilot_get_config` | 按任务或路径读取配置，返回 revision |
| | `azurpilot_patch_config` | 原子批量修改，校验 revision，支持 `dry_run` |
| | `azurpilot_set_task_schedule` | 设置任务启用与下次执行时间（只表示已安排） |
| 日志与观测 | `azurpilot_get_logs` | 按游标、级别、关键词读取有限日志 |
| 统计数据 | `azurpilot_get_statistics` | 读取统计与概览页指标、时间线与表格（资源、大世界、委托、舰船经验、掉落、科研、仓库与资源流向） |
| | `azurpilot_get_statistics_schema` | 统计字段目录：分类、指标键、单位、说明与筛选参数 |
| | `azurpilot_observe_device` | 采集截图与帧尺寸、方向、时间等元数据 |
| 设备控制 | `azurpilot_acquire_device_control` / `azurpilot_release_device_control` | 调度器停止后接管设备，取得/释放 `lease_id`（默认 30 分钟，调用续期） |
| | `azurpilot_click` / `azurpilot_swipe` / `azurpilot_long_press` | 坐标点击、滑动、长按；需 `lease_id`，分别回报命令下发与画面变化 |
| | `azurpilot_input_text` / `azurpilot_press_key` | 输入文本（不自动回车）、发送按键；需 `lease_id` |
| | `azurpilot_adb_shell` | 执行白名单内的只读 ADB 诊断命令（如 `wm size`、`dumpsys battery`） |
| 操作确认 | `azurpilot_get_operation` | 按 `operation_id` 查询写操作终态 |
| 维护工具 | `azurpilot_restart_emulator` | 重启实例绑定的模拟器 |
| | `azurpilot_restart_adb` | 重启全局 ADB 服务 |
| | `azurpilot_update_application` | 请求应用更新（已接受 ≠ 已完成） |

所有工具均具备 `inputSchema` / `outputSchema`、结构化结果与稳定错误码；写操作支持 `request_id` 去重，超时后先通过 `azurpilot_get_operation` 查询。完整协议说明见 [MCP 服务文档](docs/modules/entry/mcp-server.md)。

---

## 研发活跃度

<table width="100%">
  <thead>
    <tr>
      <th colspan="3" align="left">
        <img src="https://img.shields.io/badge/Metrics-Repo%20Activity-5C3EE8?style=flat-square&logo=github&logoColor=white" alt="Metrics">
        <b>仓库研发活跃度与响应态势</b>
      </th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="33%">
        <b>代码提交频度</b><br>
        <img src="https://img.shields.io/github/commit-activity/m/wess09/AzurPilot?style=flat-square&color=00d4aa" alt="Commit Activity"><br>
        <small>月度提交活跃状态</small>
      </td>
      <td width="33%">
        <b>合并请求处理</b><br>
        <img src="https://img.shields.io/github/issues-pr-closed/wess09/AzurPilot?style=flat-square&color=6f42c1" alt="Closed PRs"><br>
        <small>已归档合并请求总计</small>
      </td>
      <td width="33%">
        <b>问题反馈解决</b><br>
        <img src="https://img.shields.io/github/issues-closed/wess09/AzurPilot?style=flat-square&color=28a745" alt="Closed Issues"><br>
        <small>已成功解决 Issue 统计</small>
      </td>
    </tr>
    <tr>
      <td width="33%">
        <b>活跃开发分支</b><br>
        <img src="https://img.shields.io/badge/Branch-dev%20%7C%20master-181717?style=flat-square&logo=git&logoColor=white" alt="Branches"><br>
        <small>日常开发集成分支与发布主干</small>
      </td>
      <td width="33%">
        <b>自动化验证</b><br>
        <img src="https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="CI"><br>
        <small>Python 单测 · Ruff · 契约 · Playwright E2E</small>
      </td>
      <td width="33%">
        <b>最新提交记录</b><br>
        <a href="https://github.com/wess09/AzurPilot/commits/dev"><img src="https://img.shields.io/github/last-commit/wess09/AzurPilot?style=flat-square&color=586069" alt="Last Commit"></a><br>
        <small>追踪最新代码演进</small>
      </td>
    </tr>
  </tbody>
</table>

---

## Star 增长趋势

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date&theme=dark" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date" />
    <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date" width="100%" />
  </picture>
  <br>
  <sub>数据源基于 <a href="https://star-history.com/#wess09/AzurPilot&Date">Star-History</a> 实时更新 · 点击可查看交互式完整走势</sub>
</div>

---

## 技术栈与开发指南

### 目录结构速览

```
.
├── alas.py                 # 核心调度器命令行入口
├── gui.py                  # WebUI 服务、--tui 终端界面与 -r 热重载入口
├── module/                 # 自动化引擎、OCR、设备控制、API、MCP、运行时与配置系统
│   └── mcp/server_sse.py   # 独立 MCP SSE 服务器入口（默认端口 22268）
├── campaign/               # 主线、活动与限时玩法地图脚本
├── frontend/               # React 19 + TypeScript + Vite WebUI 源码与测试
├── assets/                 # CN / EN / JP / TW 四服 1280x720 识别图像资源
├── deploy/                 # 环境自举、安装器与运维工具链
├── config/                 # 配置模板、部署设置与实例配置文件
├── docs/modules/           # 分模块架构设计文档与写作指南
├── tests/                  # Python 单元测试与契约/回归测试集
└── licenses/               # 152 项第三方依赖许可证归档
```

### 开发与校验命令

```bash
# 安装全量开发依赖
uv sync --frozen

# 代码检查（CI 使用 ruff 检查致命语法错误与未定义名称）
uv run ruff check . --select E9,F63,F7,F82 --ignore F821,F722

# Python 单元测试
uv run python -m unittest discover -s tests

# 修改配置 YAML 或游戏资产后重新生成对应文件
uv run -m module.config.config_updater
uv run -m dev_tools.button_extract

# 修改后端 API 后同步前端 TypeScript 契约，并校验前端构建与测试
uv run python -m dev_tools.export_api_schema
npm run typecheck --prefix frontend
npm test --prefix frontend
```

### 核心技术栈与工具链卡片

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/技术栈-后端与视觉引擎-3776AB?style=flat-square&logo=python&logoColor=white" alt="Backend">
      <h4>核心运行时与服务层</h4>
      <table>
        <thead>
          <tr><th>组件</th><th>主要用途</th></tr>
        </thead>
        <tbody>
          <tr><td><b>Starlette / Uvicorn</b></td><td>异步 HTTP / WebSocket v1 / MCP 挂载服务</td></tr>
          <tr><td><b>OpenCV / RapidOCR / NCNN</b></td><td>图像模板匹配、网格透视与跨平台 OCR</td></tr>
          <tr><td><b>ONNX Runtime / WindowsML</b></td><td>Windows DirectML 与 Linux / ARM64 推理后端</td></tr>
          <tr><td><b>adbutils / uiautomator2</b></td><td>模拟器与真机屏幕采集及触控交互</td></tr>
          <tr><td><b>Textual / Rich / OpenAI / OnePush</b></td><td>TUI 终端、AI 报错归因与多平台通知推送</td></tr>
        </tbody>
      </table>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/技术栈-前端与AI工具链-61DAFB?style=flat-square&logo=react&logoColor=black" alt="Frontend">
      <h4>WebUI 技术栈与辅助开发工具</h4>
      <table>
        <thead>
          <tr><th>组件 / 工具</th><th>主要用途</th></tr>
        </thead>
        <tbody>
          <tr><td><b>React 19 / TypeScript / Vite 8</b></td><td>现代化单页 Web 控制台与分包构建</td></tr>
          <tr><td><b>Tailwind CSS 4 / Radix UI</b></td><td>主题样式原子化与无障碍交互组件</td></tr>
          <tr><td><b>ECharts / CodeMirror / XyFlow</b></td><td>统计趋势图、YAML 编辑与可视化编排</td></tr>
          <tr><td><b>Playwright / Vitest</b></td><td>Mock E2E、真实服务 E2E 与组件单元测试</td></tr>
          <tr><td><b>AI 模型与编码工具</b></td><td>Gemini · GPT · Claude · GLM · MiMo · DeepSeek · Kimi · Qwen · DouBao / Claude Code · Codex · Cursor · Antigravity · TRAE · ZCode · OpenCode · MiMoCode</td></tr>
        </tbody>
      </table>
    </td>
  </tr>
</table>

---

## 社区生态与支持

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <div align="center">
        <a href="https://github.com/wess09/AzurPilot/graphs/contributors">
          <img src="https://img.shields.io/badge/Community-Open%20Source%20Collaboration-blueviolet?style=for-the-badge&logo=github&logoColor=white" alt="Contributors">
        </a>
        <br><br>
        <h4>开源共建与问题反馈</h4>
        <p>欢迎提交 Issue 反馈识别或调度问题，或发起 Pull Request 改进功能、修复漏洞与完善文档。</p>
        <a href="https://github.com/wess09/AzurPilot/graphs/contributors"><img src="https://img.shields.io/badge/贡献者图谱-Contributors-181717?style=flat-square&logo=github&logoColor=white" alt="Contributors"></a>
        <a href="https://github.com/wess09/AzurPilot/issues/new/choose"><img src="https://img.shields.io/badge/提交反馈-New%20Issue-0052cc?style=flat-square&logo=githubissues&logoColor=white" alt="New Issue"></a>
        <a href="docs/modules/README.md"><img src="https://img.shields.io/badge/架构文档-Modules%20Index-00875a?style=flat-square" alt="Docs"></a>
      </div>
    </td>
    <td width="50%" valign="top">
      <div align="center">
        <a href="https://join.nanoda.work/#/">
          <img src="https://img.shields.io/badge/Community-Official%20Channels-d73a49?style=for-the-badge&logo=tencent-qq&logoColor=white" alt="QQ Community">
        </a>
        <br><br>
        <h4>官方站点与社区交流</h4>
        <p>访问官方网站获取安装教程、版本发布与使用技巧，或加入 QQ 交流群与指挥官们共同交流自动化配置。</p>
        <a href="https://azurpilot.com/"><img src="https://img.shields.io/badge/官方网站-azurpilot.com-0052cc?style=flat-square&logo=google-chrome&logoColor=white" alt="Website"></a>
        <a href="https://azurpilot.com/download.html"><img src="https://img.shields.io/badge/下载中心-全平台启动器-28a745?style=flat-square" alt="Download"></a>
        <a href="https://join.nanoda.work/#/"><img src="https://img.shields.io/badge/QQ群-社区交流-d73a49?style=flat-square&logo=tencent-qq&logoColor=white" alt="QQ Group"></a>
      </div>
    </td>
  </tr>
</table>

### 贡献者致谢

由于本项目基于 AzurLaneAutoScript 及其社区分支持续演化，贡献者名单包含本仓库、启动器与上游项目的各位作者：

*本项目的贡献名单*

<a href="https://github.com/wess09/AzurPilot/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/AzurPilot&max=1000" alt="AzurPilot Contributors">
</a>

*启动器项目（[AzurPilotLauncher](https://github.com/wess09/AzurPilotLauncher) / [alas-launcher](https://github.com/wess09/alas-launcher)）与 Android 端（[AzurPilot-for-Android](https://github.com/wess09/AzurPilot-for-Android)）*

<a href="https://github.com/wess09/AzurPilotLauncher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/AzurPilotLauncher&max=1000" alt="AzurPilotLauncher Contributors">
</a>

<a href="https://github.com/wess09/alas-launcher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/alas-launcher&max=1000" alt="Launcher Contributors">
</a>

*ALAS 原项目的贡献名单*

<a href="https://github.com/LmeSzinc/AzurLaneAutoScript/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=LmeSzinc/AzurLaneAutoScript&max=1000" alt="AzurLaneAutoScript Contributors">
</a>

---

## 许可证说明

<table width="100%">
  <tr>
    <td width="100%">
      <img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square" alt="GPL-3.0">
      <b>开源许可声明</b>
      <p>本项目遵循原项目 <a href="https://github.com/LmeSzinc/AzurLaneAutoScript">AzurLaneAutoScript</a> 的 <a href="LICENSE">GNU General Public License v3.0 (GPL-3.0)</a> 开源协议，桌面启动器项目同样遵循 GPL-3.0，Android 宿主流遵循 AGPL-3.0。</p>
      <p>本项目依赖的 152 项相关上游与第三方开源组件许可证文本均汇总保存在 <a href="licenses">licenses/</a> 目录；使用、修改或分发本项目时，请同时遵守相关上游项目的许可证要求。</p>
    </td>
  </tr>
</table>

---

## 赞助支持

<p align="center">
  <a href="https://afdian.com/a/miaonaa">
    <img src="docs/images/afdian.jfif" alt="爱发电" width="200">
  </a>
  <br>
  <b>支持本项目（用于支付服务器费用或训练新模型等？）</b>
</p>

<div align="center">
  <sub>AzurPilot 遵守开源协议并由社区持续维护。如遇问题欢迎通过 <a href="https://github.com/wess09/AzurPilot/issues">Issue</a> 或 <a href="https://github.com/wess09/AzurPilot/pulls">Pull Request</a> 参与反馈。</sub>
</div>
