<div align="center">

<img src="images/logo.webp" alt="AzurPilot Logo" width="360">

# AzurPilot

**Full-Featured Azur Lane Automation Assistant · OS Erosion Cycle · WebUI / TUI / MCP Collaboration**

Continuously evolved from [AzurLaneAutoScript](https://github.com/LmeSzinc/AzurLaneAutoScript), integrating community forks, a modern frontend/backend architecture, and AI-assisted workflows. Controls Android emulators and physical devices via ADB / uiautomator2, using OpenCV template matching and multi-backend OCR across CN / EN / JP / TW servers.

<p align="center">
  <a href="../README.md">简体中文</a> |
  <a href="README.zh-TW.md">繁體中文</a> |
  <b>English</b> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.ko.md">한국어</a>
</p>

---

<!-- Core Stack & Platform Badges -->
<p align="center">
  <a href="../LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-blue.svg?style=flat-square" alt="License: GPL-3.0"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.14.6%2B-3776AB.svg?style=flat-square&logo=python&logoColor=white" alt="Python 3.14.6+"></a>
  <a href="https://github.com/astral-sh/uv"><img src="https://img.shields.io/badge/Packaging-uv-DE5FE9.svg?style=flat-square" alt="Packaging: uv"></a>
  <a href="https://react.dev/"><img src="https://img.shields.io/badge/WebUI-React%2019%20%2B%20Vite-61DAFB.svg?style=flat-square&logo=react&logoColor=black" alt="WebUI: React 19 + Vite"></a>
  <a href="https://textual.textualize.io/"><img src="https://img.shields.io/badge/TUI-Textual-181717.svg?style=flat-square" alt="TUI: Textual"></a>
  <img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84.svg?style=flat-square" alt="Servers: CN | EN | JP | TW">
</p>

<!-- Vision & Capabilities Badges -->
<p align="center">
  <img src="https://img.shields.io/badge/Vision-OpenCV%20%7C%20RapidOCR%20%7C%20NCNN-5C3EE8.svg?style=flat-square&logo=opencv&logoColor=white" alt="Vision">
  <img src="https://img.shields.io/badge/Runtime-ONNX%20%7C%20WindowsML-0078D6.svg?style=flat-square" alt="ONNX / WindowsML">
  <a href="modules/entry/mcp-server.md"><img src="https://img.shields.io/badge/MCP-25%20Tools%20(SSE)-00875a.svg?style=flat-square" alt="MCP: 25 Tools"></a>
  <img src="https://img.shields.io/badge/AI%20Diag-OpenAI%20SDK-412991.svg?style=flat-square" alt="AI Diagnostics">
  <img src="https://img.shields.io/badge/Tunnel-Cloudflare-F38020.svg?style=flat-square&logo=cloudflare&logoColor=white" alt="Cloudflare Tunnel">
  <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></a>
</p>

<!-- Repository Activity Badges -->
<p align="center">
  <a href="https://github.com/wess09/AzurPilot/stargazers"><img src="https://img.shields.io/github/stars/wess09/AzurPilot?style=flat-square&color=f5a623&label=Stars" alt="Stars"></a>
  <a href="https://github.com/wess09/AzurPilot/network/members"><img src="https://img.shields.io/github/forks/wess09/AzurPilot?style=flat-square&color=58a6ff&label=Forks" alt="Forks"></a>
  <a href="https://github.com/wess09/AzurPilot/issues"><img src="https://img.shields.io/github/issues/wess09/AzurPilot?style=flat-square&color=d73a49&label=Issues" alt="Open Issues"></a>
  <a href="https://github.com/wess09/AzurPilot/issues-pr"><img src="https://img.shields.io/github/issues-pr/wess09/AzurPilot?style=flat-square&color=ffb703&label=Pull%20Requests" alt="Pull Requests"></a>
  <a href="https://github.com/wess09/AzurPilot/commits/dev"><img src="https://img.shields.io/github/last-commit/wess09/AzurPilot?style=flat-square&color=586069&label=Last%20Commit" alt="Last Commit"></a>
  <a href="https://github.com/wess09/AzurPilot/graphs/commit-activity"><img src="https://img.shields.io/github/commit-activity/m/wess09/AzurPilot?style=flat-square&color=8957e5&label=Commit%20Activity" alt="Commit Activity"></a>
</p>

<p align="center">
  <a href="#project-overview--metrics">Overview</a> •
  <a href="#gui-preview">Preview</a> •
  <a href="#ecosystem-projects">Ecosystem</a> •
  <a href="#core-features">Features</a> •
  <a href="#system-architecture">Architecture</a> •
  <a href="#requirements--compatibility">Requirements</a> •
  <a href="#quick-start">Quick Start</a> •
  <a href="#before-you-start">In-Game Setup</a> •
  <a href="#mcp-service">MCP Service</a> •
  <a href="#repository-activity">Activity</a> •
  <a href="#star-history">Star History</a> •
  <a href="#tech-stack--development">Tech Stack</a> •
  <a href="#community--support">Community</a>
</p>

</div>

---

## Project Overview & Metrics

<table width="100%">
  <thead>
    <tr>
      <th colspan="4" align="left">
        <img src="https://img.shields.io/badge/Project%20Overview-AzurPilot-181717?style=flat-square&logo=github&logoColor=white" alt="Overview">
        <b>Core Engineering & Runtime Metrics</b>
      </th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="25%"><b>License</b><br><a href="../LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square" alt="GPL-3.0"></a></td>
      <td width="25%"><b>Python Runtime</b><br><img src="https://img.shields.io/badge/Python-3.14.6%2B%20%2B%20uv-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python Runtime"></td>
      <td width="25%"><b>Console UI</b><br><img src="https://img.shields.io/badge/WebUI-React%2019%20%7C%20TUI-61DAFB?style=flat-square&logo=react&logoColor=black" alt="WebUI"></td>
      <td width="25%"><b>Automated Checks</b><br><a href="https://github.com/wess09/AzurPilot/actions"><img src="https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="CI Status"></a></td>
    </tr>
    <tr>
      <td width="25%"><b>Repository Size</b><br><img src="https://img.shields.io/github/repo-size/wess09/AzurPilot?style=flat-square&color=586069" alt="Repo Size"></td>
      <td width="25%"><b>Primary Language</b><br><img src="https://img.shields.io/github/languages/top/wess09/AzurPilot?style=flat-square&color=3776AB" alt="Top Language"></td>
      <td width="25%"><b>Supported Servers</b><br><img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84?style=flat-square" alt="Servers"></td>
      <td width="25%"><b>Default Ports</b><br><img src="https://img.shields.io/badge/Port-25548%20%7C%20MCP%2022268-00875a?style=flat-square" alt="Ports"></td>
    </tr>
    <tr>
      <td colspan="4">
        <b>Quick Action Shortcuts:</b>
        <a href="https://azurpilot.com/"><img src="https://img.shields.io/badge/Web-Official%20Site-0052cc?style=flat-square&logo=google-chrome&logoColor=white" alt="Website"></a>
        <a href="https://azurpilot.com/download.html"><img src="https://img.shields.io/badge/Download-Launchers-28a745?style=flat-square&logo=github&logoColor=white" alt="Download"></a>
        <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://img.shields.io/badge/Wiki-Ask%20DeepWiki-6366F1?style=flat-square" alt="Ask DeepWiki"></a>
        <a href="https://join.nanoda.work/#/"><img src="https://img.shields.io/badge/QQ-Community%20Group-d73a49?style=flat-square&logo=tencent-qq&logoColor=white" alt="QQ Group"></a>
        <a href="https://github.com/wess09/AzurPilot/issues/new/choose"><img src="https://img.shields.io/badge/Issue-Report%20Bug-f5a623?style=flat-square&logo=githubissues&logoColor=white" alt="New Issue"></a>
        <a href="https://github.com/wess09/AzurPilot/pulls"><img src="https://img.shields.io/badge/PR-Contribute-6f42c1?style=flat-square&logo=git&logoColor=white" alt="Pull Request"></a>
      </td>
    </tr>
  </tbody>
</table>

---

<table width="100%">
  <tr>
    <td width="70%" valign="middle">
      <img src="https://img.shields.io/badge/AI%20Doc-DeepWiki-6366F1?style=flat-square" alt="DeepWiki Tag"><br>
      <h3>Ask DeepWiki AI Codebase Assistant</h3>
      <p>Questions about the scheduler loop, Operation Siren smart planning, WebSocket v1 protocol, MCP tool contracts, or internal modules? Query the fully indexed DeepWiki directly or browse the local <a href="modules/README.md">Module Docs Index</a>.</p>
      <div>
        <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></a>
        <a href="modules/README.md"><img src="https://img.shields.io/badge/Docs-Modules%20Index-0052cc?style=flat-square" alt="Module Docs"></a>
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
      <h3>If AzurPilot Helps Your Fleet</h3>
      <p>Notice: large parts of this repository are built with AI assistance (VibeCoding), so edge cases may exist — Issues and Pull Requests are warmly welcomed! Click on the right to Star and follow updates.</p>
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

## GUI Preview

<div align="center">
  <img src="images/GUI.png" alt="AzurPilot WebUI Overview Preview" width="800">
  <p><b>WebUI Overview</b> · Multi-instance scheduling, live resource cards, AI error diagnostics, statistics charts, and light/dark/glass themes</p>
  <p>
    <img src="https://img.shields.io/badge/Themes-Modern%20Light%20%7C%20Dark%20%7C%20Minimal-0052cc?style=flat-square" alt="Themes">
    <img src="https://img.shields.io/badge/Material-Glass%20%7C%20Plain-6366F1?style=flat-square" alt="Material">
    <img src="https://img.shields.io/badge/Default%20URL-127.0.0.1%3A25548-28a745?style=flat-square" alt="Default URL">
  </p>
</div>

---

## Ecosystem Projects

AzurPilot works closely with its cross-platform desktop launcher, Android runtime container, upstream framework, and community forks:

<table width="100%">
  <tr>
    <td width="33%" valign="top">
      <div align="center">
        <a href="https://github.com/wess09/AzurPilot">
          <img src="https://img.shields.io/badge/Repository-AzurPilot-181717?style=for-the-badge&logo=github&logoColor=white" alt="AzurPilot">
        </a>
      </div>
      <br>
      <b>Core Automation Engine (This Repo)</b>
      <p>Full-featured Azur Lane automation engine combining WebUI, Textual TUI, MCP SSE service, CV/OCR pipelines, and multi-dimensional analytics.</p>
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
      <b>Cross-Platform Desktop Launcher</b>
      <p>Native Tauri 2 + Rust launcher for Windows, macOS, and Linux with bundled uv, Python 3.14.x provisioning, and zero-config updates (superseding <a href="https://github.com/wess09/alas-launcher">alas-launcher</a>).</p>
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
      <b>Android All-in-One Runtime</b>
      <p>Runs rootlessly on Android via PRoot + Ubuntu 24.04 with background Virtual Display, floating overlay controls, NPU-accelerated OCR, and SharedMemory screen capture.</p>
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
      <b>Upstream Foundation (ALAS)</b>
      <p>Original AzurLaneAutoScript project establishing the screenshot-recognize-act state loop and game automation core upon which AzurPilot builds.</p>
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
      <b>Platform & Regional Forks</b>
      <p>• <a href="https://github.com/nnieie/AzurPilot">AzurPilot Raspberry Pi</a>: CN deployment adapted for Raspberry Pi / Termux devices.<br>• <a href="https://github.com/AliceLiddell01/AzurPilot-private-Ru">AzurPilot-private-Ru</a>: Russian edition with controlled updates and minimized external dependencies.</p>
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
      <b>Ops Toolkit & Native Client</b>
      <p>• <a href="https://github.com/lajiovo/PerseusAutoScript">PerseusAutoScript</a>: Comprehensive ops suite with silent background control, closed-loop recovery, and notifications.<br>• <a href="https://github.com/syyxl3111/AzurRem">AzurRem</a>: Native Kotlin + Jetpack Compose Android client with PC gateway.</p>
      <hr>
      <div>
        <img src="https://img.shields.io/badge/Ops-Self--Healing-00875a?style=flat-square" alt="Ops">
        <img src="https://img.shields.io/badge/Client-Kotlin%20Compose-7F52FF?style=flat-square" alt="AzurRem">
      </div>
    </td>
  </tr>
</table>

---

## Core Features

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Module-Full%20Automation-0052cc?style=flat-square" alt="Tag"><br>
      <h3>Complete Campaign & Port Automation</h3>
      <p>Handles Main, Hard, Event, Coalition, SP/EX, and War Archives clears with morale management, alongside Commissions, Research, Dorm, Tactical Academy, Shops, One-Click Retire, Island Planner, and Private Quarters.</p>
      <div>
        <img src="https://img.shields.io/badge/Combat-Campaign%20%7C%20Events%20%7C%20Archives-blue?style=flat-square" alt="Campaign">
        <img src="https://img.shields.io/badge/Port-Commissions%20%7C%20Research%20%7C%20Retire-teal?style=flat-square" alt="Daily">
        <img src="https://img.shields.io/badge/Modes-Island%20%7C%20Private%20Quarters-orange?style=flat-square" alt="Island">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Module-Operation%20Siren-00875a?style=flat-square" alt="Tag"><br>
      <h3>Operation Siren Smart Cycle</h3>
      <p>Automates corrosion zone clearing, Abyssal & Obscure zones, META Showdown beacons, port shop resupply, and intelligent Action Point scheduling for sustained low-friction grinding.</p>
      <div>
        <img src="https://img.shields.io/badge/OS-Erosion%20%7C%20Abyssal%20%7C%20META-brightgreen?style=flat-square" alt="OS">
        <img src="https://img.shields.io/badge/Planner-Smart%20AP%20Scheduling-blue?style=flat-square" alt="AP Strategy">
        <img src="https://img.shields.io/badge/Safety-Anti--Stuck%20Recovery-orange?style=flat-square" alt="Guard">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Module-Computer%20Vision-5C3EE8?style=flat-square" alt="Tag"><br>
      <h3>Vision Recognition & Multi-Backend OCR</h3>
      <p>Built on 1280×720 screenshot conventions with OpenCV template/color matching and perspective grid sensing; pairs RapidOCR / NCNN with ONNX Runtime (Windows ML / CPU) and per-region assets.</p>
      <div>
        <img src="https://img.shields.io/badge/Vision-OpenCV%20%2B%20Numba-5C3EE8?style=flat-square" alt="OpenCV">
        <img src="https://img.shields.io/badge/OCR-RapidOCR%20%7C%20NCNN-purple?style=flat-square" alt="OCR">
        <img src="https://img.shields.io/badge/Accel-ONNX%20%2F%20WindowsML-0078D6?style=flat-square" alt="WindowsML">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Module-WebUI%20Console-172b4d?style=flat-square" alt="Tag"><br>
      <h3>Modern React 19 WebUI</h3>
      <p>Built with React 19, TypeScript, Vite 8, and Tailwind CSS 4. Uses chunked WebSocket v1 transport for live schedules, structured logs, screen previews, multi-instance tabs, and customizable themes.</p>
      <div>
        <img src="https://img.shields.io/badge/Frontend-React%2019%20%2B%20Vite%208-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React 19">
        <img src="https://img.shields.io/badge/Protocol-Chunked%20WS%20v1-009688?style=flat-square" alt="WS v1">
        <img src="https://img.shields.io/badge/Themes-Glass%20%7C%20Plain%20%7C%20Minimal-blue?style=flat-square" alt="Themes">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Module-Terminal%20UI-403294?style=flat-square" alt="Tag"><br>
      <h3>Textual Terminal Interface (TUI)</h3>
      <p>Launch via <code>uv run python gui.py --tui</code> for a full async Textual + Rich terminal console tailored for Linux servers, SSH sessions, and headless environments.</p>
      <div>
        <img src="https://img.shields.io/badge/Stack-Textual%20%2B%20Rich-purple?style=flat-square" alt="Textual">
        <img src="https://img.shields.io/badge/Env-SSH%20%2F%20Headless-lightgrey?style=flat-square" alt="Headless">
        <img src="https://img.shields.io/badge/CLI-gui.py%20--tui-blue?style=flat-square" alt="TUI Flag">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Module-Agent%20Control-00875a?style=flat-square" alt="Tag"><br>
      <h3>MCP SSE Server for AI Agents</h3>
      <p>Mounts <code>/mcp/sse</code> alongside the WebUI (port 25548) or standalone via <code>-m module.mcp.server_sse</code> (port 22268), exposing 25 typed <code>azurpilot_</code> tools for scheduling, config patching, stats, and device takeover.</p>
      <div>
        <img src="https://img.shields.io/badge/Transport-MCP%20SSE-00875a?style=flat-square" alt="MCP SSE">
        <img src="https://img.shields.io/badge/Tools-25%20Structured%20APIs-blue?style=flat-square" alt="25 Tools">
        <img src="https://img.shields.io/badge/Control-lease_id%20Lock-orange?style=flat-square" alt="Lease">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Module-Analytics-de350b?style=flat-square" alt="Tag"><br>
      <h3>Statistics, Fleet Tech & Resource Flows</h3>
      <p>Backed by SQLite v1 persistence and ECharts visualizations: resource trends, Sankey flow diagrams, OS/drop/research reports, shared dock scan ledger, Fleet Tech tracking, and Cognitive Chips Calculator.</p>
      <div>
        <img src="https://img.shields.io/badge/Charts-ECharts%20%2B%20Sankey-red?style=flat-square" alt="ECharts">
        <img src="https://img.shields.io/badge/Fleet-Tech%20%2B%20Mind%20Calc-blue?style=flat-square" alt="Fleet">
        <img src="https://img.shields.io/badge/Storage-SQLite%20v1-green?style=flat-square" alt="SQLite">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Module-Smart%20Ops-ff5630?style=flat-square" alt="Tag"><br>
      <h3>AI Diagnostics & Multi-Channel Alerts</h3>
      <p>Integrates OpenAI SDK to analyze error tracebacks, pinpoint root causes, and emit structured remediation reports, paired with OnePush notifications and Discord Rich Presence.</p>
      <div>
        <img src="https://img.shields.io/badge/LLM-OpenAI%20Diagnostics-412991?style=flat-square" alt="OpenAI">
        <img src="https://img.shields.io/badge/Notify-OnePush-brightgreen?style=flat-square" alt="OnePush">
        <img src="https://img.shields.io/badge/Status-Discord%20RPC-5865F2?style=flat-square" alt="Discord RPC">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Module-Security-0057ff?style=flat-square" alt="Tag"><br>
      <h3>Remote Access & Credential Vault</h3>
      <p>Supports Cloudflare Tunnels (<code>pyflared</code>), shared WebUI/MCP authentication (<code>--key</code> / <code>password.txt</code>), and hardware TPM / DPAPI-backed instance account encryption.</p>
      <div>
        <img src="https://img.shields.io/badge/Tunnel-Cloudflare-F38020?style=flat-square" alt="Cloudflare">
        <img src="https://img.shields.io/badge/Vault-TPM%20%2F%20DPAPI-blue?style=flat-square" alt="Vault">
        <img src="https://img.shields.io/badge/Auth-Bearer%20%7C%20X--API--Key-teal?style=flat-square" alt="Auth">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Module-Deployment-ff991f?style=flat-square" alt="Tag"><br>
      <h3>Cross-Platform Ecosystem & Hot Reload</h3>
      <p>Deterministic dependency locking with <code>uv.lock</code>, desktop launcher, Linux one-line setup, <code>gui.py -r</code> dev auto-rebuild, and shared backend engine for Android containers.</p>
      <div>
        <img src="https://img.shields.io/badge/Deps-uv.lock%20Locked-DE5FE9?style=flat-square" alt="uv.lock">
        <img src="https://img.shields.io/badge/Dev-gui.py%20-r%20Hot%20Reload-orange?style=flat-square" alt="Hot Reload">
        <img src="https://img.shields.io/badge/Targets-Win%20%7C%20Mac%20%7C%20Linux%20%7C%20Android-3DDC84?style=flat-square" alt="Cross Platform">
      </div>
    </td>
  </tr>
</table>

---

## System Architecture

Cleanly layered across control surfaces, runtime/process isolation, automation modules, and device drivers:

```mermaid
graph TD
    subgraph Clients ["Control Surfaces & Integrations"]
        WEB["React 19 WebUI<br/>(127.0.0.1:25548 · Logs / Dashboards / Config)"]
        TUI["Textual TUI<br/>(gui.py --tui · Headless Terminal Ops)"]
        MCP["MCP Client / AI Agent<br/>(/mcp/sse or 22268 · 25 Tools)"]
        HOST["Host Apps<br/>(AzurPilotLauncher / Android Container)"]
    end

    subgraph Runtime ["API & Runtime Layer (Starlette / Uvicorn)"]
        API["WebSocket v1 API<br/>(Chunked Frames / Auth / Config Tx)"]
        PROC["Worker Process Supervisor<br/>(Per-Instance Isolation / State Recovery)"]
        LLM["Ops Services<br/>(OpenAI Diagnostics / OnePush / Cloudflare)"]
    end

    subgraph Engine ["Automation Core & Storage (module/ & campaign/)"]
        SCHED["Scheduler & Config Schema<br/>(YAML -> config_generated.py)"]
        TASKS["Game Tasks<br/>(Campaign / OS / Daily / Island / Fleet)"]
        VISION["CV & OCR Pipeline<br/>(OpenCV + RapidOCR / NCNN / ONNX)"]
        DB["Persistence<br/>(SQLite v1 Ledger / Statistics)"]
    end

    subgraph Device ["Device Layer"]
        ADB["adbutils / uiautomator2<br/>(1280x720 Capture & Touch Input)"]
        GAME["Azur Lane Emulator / Device<br/>(CN / EN / JP / TW)"]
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

## Requirements & Compatibility

<table width="100%">
  <thead>
    <tr>
      <th width="20%">Dimension</th>
      <th width="36%">Requirement</th>
      <th width="44%">Notes</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><b>Python Runtime</b></td>
      <td><img src="https://img.shields.io/badge/Python-3.14.6%20~%20%3C3.14.14-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"></td>
      <td>Managed via <code>uv</code> and root <code>.venv</code>; release launchers bundle the runtime automatically.</td>
    </tr>
    <tr>
      <td><b>Node.js (Frontend Build)</b></td>
      <td><img src="https://img.shields.io/badge/Node.js-%3E%3D%2022.12.0-339933?style=flat-square&logo=nodedotjs&logoColor=white" alt="Node.js"></td>
      <td>Only required when modifying or building <code>frontend/</code> from source; CI verifies on Node.js 24.</td>
    </tr>
    <tr>
      <td><b>Game Resolution</b></td>
      <td><img src="https://img.shields.io/badge/Resolution-1280x720%20(16%3A9)-0052cc?style=flat-square" alt="Resolution"></td>
      <td>Requires ADB debugging at 16:9 <code>1280×720</code> (240 DPI) across emulators or physical Android devices.</td>
    </tr>
    <tr>
      <td><b>Operating Systems</b></td>
      <td><img src="https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-181717?style=flat-square" alt="OS"></td>
      <td>Linux source setups need system libs <code>libgl1</code>, <code>libglib2.0-0</code>, <code>libgomp1</code>; mobile users can use <a href="https://github.com/wess09/AzurPilot-for-Android">AzurPilot for Android</a>.</td>
    </tr>
    <tr>
      <td><b>Game Servers</b></td>
      <td><img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84?style=flat-square" alt="Servers"></td>
      <td>Dedicated visual templates and OCR rules maintained for CN, EN, JP, and TW game clients.</td>
    </tr>
  </tbody>
</table>

---

## Quick Start

<table width="100%">
  <tr>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/Step-01-blue?style=flat-square" alt="Step 1"><br>
        <h4>Pick Setup Method</h4>
      </div>
      Download the <a href="https://azurpilot.com/download.html">desktop launcher</a> (recommended), use the Linux one-liner, or clone the repo directly.
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/Step-02-indigo?style=flat-square" alt="Step 2"><br>
        <h4>Prepare Environment</h4>
      </div>
      The launcher provisions uv, Python 3.14, and ADB automatically; source users run <code>uv sync --frozen --no-dev</code>.
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/Step-03-purple?style=flat-square" alt="Step 3"><br>
        <h4>Start Control UI</h4>
      </div>
      Run <code>uv run python gui.py</code> and open <code>http://127.0.0.1:25548</code>, or pass <code>--tui</code> for terminal mode.
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/Step-04-green?style=flat-square" alt="Step 4"><br>
        <h4>Configure Game</h4>
      </div>
      Apply the <a href="#before-you-start">In-Game Settings</a> below, connect ADB, and start scheduling automation tasks.
    </td>
  </tr>
</table>

### Option A: Desktop Launcher (Recommended)

> 💡 **Out of the Box**: Download the Windows / macOS / Linux launcher from the [AzurPilot Download Page](https://azurpilot.com/download.html) or [AzurPilotLauncher Releases](https://github.com/wess09/AzurPilotLauncher/releases/latest) with bundled Python provisioning and tray management.

### Option B: Linux One-Click Deployment

```shell
curl -fsSL https://azurpilot.com/install/deploy-image.sh | sudo -E bash
```

### Option C: Running from Source

```bash
# 1. Sync production dependencies into .venv (requires uv and Python >= 3.14.6)
uv sync --frozen --no-dev

# 2. Start WebUI (default http://127.0.0.1:25548)
uv run python gui.py

# Optional: launch Textual terminal UI (ideal for SSH / headless servers)
uv run python gui.py --tui

# Dev hot-reload: watches .py changes and rebuilds WebUI (restarts active instances; avoid while farming)
uv run python gui.py -r
```

See the [WebUI Launcher docs](modules/entry/gui.md) and [TUI docs](modules/entry/tui.md) for full CLI flags.

> [!IMPORTANT]
> Complete all [In-Game Settings](#before-you-start) before running automation, or image matching and task transitions may fail.

> [!WARNING]
> Experimental features may carry unknown issues. Back up `config/` before testing new options and report bugs with logs.

---

## Before You Start

Configure your Azur Lane client according to the standards below:

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Settings-General%20Options-0052cc?style=flat-square" alt="General">
      <h4>Main Menu → Settings (bottom right) → Options (left sidebar)</h4>
      <table>
        <thead>
          <tr><th>Setting</th><th>Recommended Value</th></tr>
        </thead>
        <tbody>
          <tr><td>Frame Rate</td><td><b>60 FPS</b></td></tr>
          <tr><td>OS Settings, Reduce TB Guidance</td><td><b>On</b></td></tr>
          <tr><td>OS Settings, Auto-submit items during auto mode</td><td><b>On</b></td></tr>
          <tr><td>OS Settings, Auto mode default on in safe seas</td><td><b>Off</b></td></tr>
          <tr><td>Story auto-play</td><td><b>On</b></td></tr>
          <tr><td>Story auto-play speed</td><td><b>Extra Fast</b></td></tr>
          <tr><td>Idle mode settings, enable idle mode</td><td><b>Off</b></td></tr>
          <tr><td>Other settings, duplicate character notification</td><td><b>Off</b></td></tr>
          <tr><td>Other settings, quick-change second confirmation dialog</td><td><b>Off</b></td></tr>
          <tr><td>Other settings, show settlement characters</td><td><b>Off</b></td></tr>
        </tbody>
      </table>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Settings-OS%20%26%20One--Click%20Retire-00875a?style=flat-square" alt="OS & Retire">
      <h4>OS → Radar (top right) → Command Module → Submarine Support</h4>
      <table>
        <thead>
          <tr><th>Setting</th><th>Recommended Value</th></tr>
        </thead>
        <tbody>
          <tr><td>Submarine sortie when X consumes</td><td><b>Unchecked</b></td></tr>
        </tbody>
      </table>
      <br>
      <h4>Main Menu → Build → Retirement → Gear Icon → Quick Retire</h4>
      <table>
        <thead>
          <tr><th>Setting</th><th>Recommended Value</th></tr>
        </thead>
        <tbody>
          <tr><td>Selection priority 1 / 2 / 3</td><td><b>R / SR / N</b></td></tr>
          <tr><td>Keep duplicates when owning max-LB copy</td><td><b>None</b></td></tr>
          <tr><td>Keep duplicates when not owning max-LB copy</td><td><b>Enough for max LB or none</b></td></tr>
        </tbody>
      </table>
    </td>
  </tr>
</table>

> [!CAUTION]
> **Image Recognition Notes**: Remove obstructive equipment effects, dynamic skins covering UI anchors, or third-party screen overlays that obscure game buttons.

---

## MCP Service

AzurPilot exposes a built-in Model Context Protocol (MCP) server for AI clients such as Claude Code, Cursor, or Antigravity.

> [!NOTE]
> - Mounted by default at `/mcp` alongside the WebUI (default port **`25548`**), or run standalone via `uv run python -m module.mcp.server_sse` (port **`22268`**).
> - **Port conflict notice**: Port `22268` is shared with the default `OcrServerPort`. Check for port collisions if running standalone MCP on the same machine as the WebUI.
> - **Authentication**: Reuses the WebUI password (`--key` / `config/deploy.yaml` `Password`). When listening publicly without a password configured, one is auto-generated in root `password.txt`. Unauthenticated requests return `401`; restart WebUI after changing the password.

### Client Configuration

Because this is a remote HTTP service (SSE transport) rather than a stdio command, specify `url` and explicitly set `"type": "sse"`:

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Connection-Localhost-0052cc?style=flat-square" alt="Local MCP"><br><br>
      <pre lang="json">{
  "mcpServers": {
    "azurpilot": {
      "type": "sse",
      "url": "http://127.0.0.1:25548/mcp/sse",
      "headers": {
        "Authorization": "Bearer &lt;WebUI password&gt;"
      }
    }
  }
}</pre>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Connection-Cloud%20%2F%20Intranet-6f42c1?style=flat-square" alt="Remote MCP"><br><br>
      <pre lang="json">{
  "mcpServers": {
    "azurpilot": {
      "type": "sse",
      "url": "http://[IP_ADDRESS]:25548/mcp/sse",
      "headers": {
        "Authorization": "Bearer &lt;WebUI password&gt;"
      }
    }
  }
}</pre>
    </td>
  </tr>
</table>

- Replace `[IP_ADDRESS]` with your server or LAN IP (and update the port if customized).
- `X-API-Key: <WebUI password>` works as an alternative header. URL-only clients may pass `?key=<WebUI password>` in the query string, though headers are strongly preferred since query strings expose credentials.

### MCP Tool Matrix (25 `azurpilot_` Tools)

| Category | Tool Name | Description |
| --- | --- | --- |
| Instances | `azurpilot_list_instances` | List instances with process status and current task |
| | `azurpilot_get_context` | Compact snapshot: status, task, schedule/resources, recent error, device capabilities |
| | `azurpilot_start_instance` / `azurpilot_stop_instance` | Start / stop the instance worker |
| Task Discovery | `azurpilot_search_tasks` | Search tasks by ID, display name, parameter text, or common aliases |
| | `azurpilot_get_task_schema` | Read parameter definitions, defaults, options, and writability |
| Config & Schedule | `azurpilot_get_config` | Read config by task or path, returning a revision |
| | `azurpilot_patch_config` | Atomic batch edit with revision check and `dry_run` |
| | `azurpilot_set_task_schedule` | Set enable flag and next run time (scheduled ≠ completed) |
| Logs & Observation | `azurpilot_get_logs` | Read bounded logs by cursor, level, and keyword |
| Statistics | `azurpilot_get_statistics` | Read metrics, timelines, and tables (resources, OS, commissions, EXP, drops, research, storage, flows) |
| | `azurpilot_get_statistics_schema` | Statistics field catalog: categories, metric keys, units, meanings, filters |
| | `azurpilot_observe_device` | Capture screenshot with frame size, orientation, and timestamp |
| Device Control | `azurpilot_acquire_device_control` / `azurpilot_release_device_control` | Take over device after stopping scheduler; acquire/release `lease_id` (30 min TTL) |
| | `azurpilot_click` / `azurpilot_swipe` / `azurpilot_long_press` | Coordinate tap, swipe, long press (`lease_id` required) |
| | `azurpilot_input_text` / `azurpilot_press_key` | Type text (no implicit Enter) or send key event (`lease_id` required) |
| | `azurpilot_adb_shell` | Run whitelisted read-only ADB diagnostics (`wm size`, `dumpsys battery`, etc.) |
| Operation Status | `azurpilot_get_operation` | Query final state of a write operation by `operation_id` |
| Maintenance | `azurpilot_restart_emulator` | Restart the emulator bound to the instance |
| | `azurpilot_restart_adb` | Restart the global ADB service |
| | `azurpilot_update_application` | Request application update (accepted ≠ completed) |

All tools provide `inputSchema` / `outputSchema`, structured outputs, and stable error codes; write calls support `request_id` deduplication. See [MCP service docs](modules/entry/mcp-server.md).

---

## Repository Activity

<table width="100%">
  <thead>
    <tr>
      <th colspan="3" align="left">
        <img src="https://img.shields.io/badge/Metrics-Repo%20Activity-5C3EE8?style=flat-square&logo=github&logoColor=white" alt="Metrics">
        <b>Repository Activity & CI Status</b>
      </th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="33%">
        <b>Commit Frequency</b><br>
        <img src="https://img.shields.io/github/commit-activity/m/wess09/AzurPilot?style=flat-square&color=00d4aa" alt="Commit Activity"><br>
        <small>Monthly commit cadence</small>
      </td>
      <td width="33%">
        <b>Merged / Closed PRs</b><br>
        <img src="https://img.shields.io/github/issues-pr-closed/wess09/AzurPilot?style=flat-square&color=6f42c1" alt="Closed PRs"><br>
        <small>Total resolved pull requests</small>
      </td>
      <td width="33%">
        <b>Closed Issues</b><br>
        <img src="https://img.shields.io/github/issues-closed/wess09/AzurPilot?style=flat-square&color=28a745" alt="Closed Issues"><br>
        <small>Resolved issue count</small>
      </td>
    </tr>
    <tr>
      <td width="33%">
        <b>Active Branches</b><br>
        <img src="https://img.shields.io/badge/Branch-dev%20%7C%20master-181717?style=flat-square&logo=git&logoColor=white" alt="Branches"><br>
        <small>Integration & release branches</small>
      </td>
      <td width="33%">
        <b>CI Pipelines</b><br>
        <img src="https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="CI"><br>
        <small>Python Tests · Ruff · API Schema · Playwright</small>
      </td>
      <td width="33%">
        <b>Latest Commit</b><br>
        <a href="https://github.com/wess09/AzurPilot/commits/dev"><img src="https://img.shields.io/github/last-commit/wess09/AzurPilot?style=flat-square&color=586069" alt="Last Commit"></a><br>
        <small>Track latest development</small>
      </td>
    </tr>
  </tbody>
</table>

---

## Star History

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date&theme=dark" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date" />
    <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date" width="100%" />
  </picture>
  <br>
  <sub>Powered by <a href="https://star-history.com/#wess09/AzurPilot&Date">Star-History</a> · Click to inspect interactive chart</sub>
</div>

---

## Tech Stack & Development

### Directory Map

```
.
├── alas.py                 # Core scheduler CLI entry point
├── gui.py                  # WebUI server, --tui terminal mode, and -r hot-reload
├── module/                 # Automation engine, OCR, ADB device layer, API, MCP, runtime & config
│   └── mcp/server_sse.py   # Standalone MCP SSE server (default port 22268)
├── campaign/               # Mainline, event, and special mode map scripts
├── frontend/               # React 19 + TypeScript + Vite WebUI and tests
├── assets/                 # 1280x720 game assets for CN / EN / JP / TW servers
├── deploy/                 # Environment bootstrap, installers, and update tooling
├── config/                 # Config templates, deploy settings, and user configs
├── docs/modules/           # Architecture documentation & authoring guidelines
├── tests/                  # Python unit, contract, and regression test suites
└── licenses/               # Archive of 152 upstream dependency licenses
```

### Development Commands

```bash
# Sync dev dependencies
uv sync --frozen

# Lint check (CI validates fatal syntax errors and undefined names)
uv run ruff check . --select E9,F63,F7,F82 --ignore F821,F722

# Python unit tests
uv run python -m unittest discover -s tests

# Regenerate generated configs or image assets after edits
uv run -m module.config.config_updater
uv run -m dev_tools.button_extract

# Sync frontend API contract and run frontend checks after API/UI edits
uv run python -m dev_tools.export_api_schema
npm run typecheck --prefix frontend
npm test --prefix frontend
```

### Tech Stack & AI Toolchain

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Stack-Backend%20%26%20Vision-3776AB?style=flat-square&logo=python&logoColor=white" alt="Backend">
      <h4>Core Runtime & Services</h4>
      <table>
        <thead>
          <tr><th>Component</th><th>Role</th></tr>
        </thead>
        <tbody>
          <tr><td><b>Starlette / Uvicorn</b></td><td>Async HTTP / WebSocket v1 / mounted MCP server</td></tr>
          <tr><td><b>OpenCV / RapidOCR / NCNN</b></td><td>Template matching, grid sensing & OCR</td></tr>
          <tr><td><b>ONNX Runtime / WindowsML</b></td><td>DirectML (Win) and Linux/ARM64 CPU inference</td></tr>
          <tr><td><b>adbutils / uiautomator2</b></td><td>Emulator/device screen capture & input</td></tr>
          <tr><td><b>Textual / Rich / OpenAI / OnePush</b></td><td>TUI console, AI error analysis & alerts</td></tr>
        </tbody>
      </table>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Stack-Frontend%20%26%20Tooling-61DAFB?style=flat-square&logo=react&logoColor=black" alt="Frontend">
      <h4>WebUI Stack & AI Tooling</h4>
      <table>
        <thead>
          <tr><th>Component / Tool</th><th>Role</th></tr>
        </thead>
        <tbody>
          <tr><td><b>React 19 / TypeScript / Vite 8</b></td><td>Modern SPA console and build pipeline</td></tr>
          <tr><td><b>Tailwind CSS 4 / Radix UI</b></td><td>Design tokens, themes, and accessible primitives</td></tr>
          <tr><td><b>ECharts / CodeMirror / XyFlow</b></td><td>Trend/Sankey charts, YAML editor & scheduler graph</td></tr>
          <tr><td><b>Playwright / Vitest</b></td><td>Mock & live E2E suites plus unit tests</td></tr>
          <tr><td><b>AI Models & Agents</b></td><td>Gemini · GPT · Claude · GLM · MiMo · DeepSeek · Kimi · Qwen · DouBao / Claude Code · Codex · Cursor · Antigravity · TRAE · ZCode · OpenCode · MiMoCode</td></tr>
        </tbody>
      </table>
    </td>
  </tr>
</table>

---

## Community & Support

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <div align="center">
        <a href="https://github.com/wess09/AzurPilot/graphs/contributors">
          <img src="https://img.shields.io/badge/Community-Open%20Source%20Collaboration-blueviolet?style=for-the-badge&logo=github&logoColor=white" alt="Contributors">
        </a>
        <br><br>
        <h4>Contribute & Report Issues</h4>
        <p>Feedback, bug fixes, campaign adaptations, and documentation improvements via Issues and Pull Requests are always welcome.</p>
        <a href="https://github.com/wess09/AzurPilot/graphs/contributors"><img src="https://img.shields.io/badge/Contributors-Graph-181717?style=flat-square&logo=github&logoColor=white" alt="Contributors"></a>
        <a href="https://github.com/wess09/AzurPilot/issues/new/choose"><img src="https://img.shields.io/badge/New%20Issue-Feedback-0052cc?style=flat-square&logo=githubissues&logoColor=white" alt="New Issue"></a>
        <a href="modules/README.md"><img src="https://img.shields.io/badge/Architecture-Modules%20Index-00875a?style=flat-square" alt="Docs"></a>
      </div>
    </td>
    <td width="50%" valign="top">
      <div align="center">
        <a href="https://join.nanoda.work/#/">
          <img src="https://img.shields.io/badge/Community-Official%20Channels-d73a49?style=for-the-badge&logo=tencent-qq&logoColor=white" alt="QQ Community">
        </a>
        <br><br>
        <h4>Official Website & Community</h4>
        <p>Visit the official website for guides and downloads, or join the QQ community group to share configs with fellow Commanders.</p>
        <a href="https://azurpilot.com/"><img src="https://img.shields.io/badge/Website-azurpilot.com-0052cc?style=flat-square&logo=google-chrome&logoColor=white" alt="Website"></a>
        <a href="https://azurpilot.com/download.html"><img src="https://img.shields.io/badge/Downloads-All%20Platforms-28a745?style=flat-square" alt="Download"></a>
        <a href="https://join.nanoda.work/#/"><img src="https://img.shields.io/badge/QQ-Community%20Group-d73a49?style=flat-square&logo=tencent-qq&logoColor=white" alt="QQ Group"></a>
      </div>
    </td>
  </tr>
</table>

### Contributors

Continuing from AzurLaneAutoScript and its community forks, contributors across AzurPilot, the launcher, and upstream ALAS include:

*Contributors to this project*

<a href="https://github.com/wess09/AzurPilot/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/AzurPilot&max=1000" alt="AzurPilot Contributors">
</a>

*Launcher projects ([AzurPilotLauncher](https://github.com/wess09/AzurPilotLauncher) / [alas-launcher](https://github.com/wess09/alas-launcher))*

<a href="https://github.com/wess09/AzurPilotLauncher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/AzurPilotLauncher&max=1000" alt="AzurPilotLauncher Contributors">
</a>

<a href="https://github.com/wess09/alas-launcher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/alas-launcher&max=1000" alt="Launcher Contributors">
</a>

*Original ALAS upstream project*

<a href="https://github.com/LmeSzinc/AzurLaneAutoScript/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=LmeSzinc/AzurLaneAutoScript&max=1000" alt="AzurLaneAutoScript Contributors">
</a>

---

## License

<table width="100%">
  <tr>
    <td width="100%">
      <img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square" alt="GPL-3.0">
      <b>Open Source Licensing</b>
      <p>This repository follows the <a href="../LICENSE">GNU General Public License v3.0 (GPL-3.0)</a> of upstream <a href="https://github.com/LmeSzinc/AzurLaneAutoScript">AzurLaneAutoScript</a>. The desktop launcher is licensed under GPL-3.0, and the Android host project under AGPL-3.0.</p>
      <p>License texts for 152 upstream and third-party dependencies are collected in <a href="../licenses">licenses/</a>. When using, modifying, or redistributing this project, please comply with all applicable upstream licenses.</p>
    </td>
  </tr>
</table>

---

## Sponsorship

<p align="center">
  <a href="https://afdian.com/a/miaonaa">
    <img src="images/afdian.jfif" alt="爱发电" width="200">
  </a>
  <br>
  <b>Support this project (for server costs or training new models, etc.?)</b>
</p>

<div align="center">
  <sub>AzurPilot follows open-source licensing and community-driven maintenance. Contributions via <a href="https://github.com/wess09/AzurPilot/issues">Issues</a> and <a href="https://github.com/wess09/AzurPilot/pulls">Pull Requests</a> are always appreciated.</sub>
</div>
