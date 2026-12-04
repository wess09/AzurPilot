<div align="center">

<img src="images/logo.webp" alt="AzurPilot Logo" width="360">

# AzurPilot

**올인원 벽람항로 자동화 도우미 · 대형 작전 침식 루프 · WebUI / TUI / MCP 다중 제어**

[AzurLaneAutoScript](https://github.com/LmeSzinc/AzurLaneAutoScript)를 기반으로 지속적으로 발전하며, 커뮤니티 포크·현대적인 프론트/백엔드 아키텍처·AI 보조 도구를 통합했습니다. ADB / uiautomator2를 통해 Android 에뮬레이터 및 실기기를 제어하고, OpenCV 이미지 매칭과 멀티 백엔드 OCR로 CN / EN / JP / TW 4개 서버의 작업을 자동 수행합니다.

<p align="center">
  <a href="../README.md">简体中文</a> |
  <a href="README.zh-TW.md">繁體中文</a> |
  <a href="README.en.md">English</a> |
  <a href="README.ja.md">日本語</a> |
  <b>한국어</b>
</p>

---

<!-- 핵심 환경 및 아키텍처 배지 -->
<p align="center">
  <a href="../LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-blue.svg?style=flat-square" alt="License: GPL-3.0"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.14.6%2B-3776AB.svg?style=flat-square&logo=python&logoColor=white" alt="Python 3.14.6+"></a>
  <a href="https://github.com/astral-sh/uv"><img src="https://img.shields.io/badge/Packaging-uv-DE5FE9.svg?style=flat-square" alt="Packaging: uv"></a>
  <a href="https://react.dev/"><img src="https://img.shields.io/badge/WebUI-React%2019%20%2B%20Vite-61DAFB.svg?style=flat-square&logo=react&logoColor=black" alt="WebUI: React 19 + Vite"></a>
  <a href="https://textual.textualize.io/"><img src="https://img.shields.io/badge/TUI-Textual-181717.svg?style=flat-square" alt="TUI: Textual"></a>
  <img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84.svg?style=flat-square" alt="Servers: CN | EN | JP | TW">
</p>

<!-- 비전 인식 및 확장 기능 배지 -->
<p align="center">
  <img src="https://img.shields.io/badge/Vision-OpenCV%20%7C%20RapidOCR%20%7C%20NCNN-5C3EE8.svg?style=flat-square&logo=opencv&logoColor=white" alt="Vision">
  <img src="https://img.shields.io/badge/Runtime-ONNX%20%7C%20WindowsML-0078D6.svg?style=flat-square" alt="ONNX / WindowsML">
  <a href="modules/entry/mcp-server.md"><img src="https://img.shields.io/badge/MCP-25%20Tools%20(SSE)-00875a.svg?style=flat-square" alt="MCP: 25 Tools"></a>
  <img src="https://img.shields.io/badge/AI%20Diag-OpenAI%20SDK-412991.svg?style=flat-square" alt="AI Diagnostics">
  <img src="https://img.shields.io/badge/Tunnel-Cloudflare-F38020.svg?style=flat-square&logo=cloudflare&logoColor=white" alt="Cloudflare Tunnel">
  <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></a>
</p>

<!-- 저장소 지표 배지 -->
<p align="center">
  <a href="https://github.com/wess09/AzurPilot/stargazers"><img src="https://img.shields.io/github/stars/wess09/AzurPilot?style=flat-square&color=f5a623&label=Stars" alt="Stars"></a>
  <a href="https://github.com/wess09/AzurPilot/network/members"><img src="https://img.shields.io/github/forks/wess09/AzurPilot?style=flat-square&color=58a6ff&label=Forks" alt="Forks"></a>
  <a href="https://github.com/wess09/AzurPilot/issues"><img src="https://img.shields.io/github/issues/wess09/AzurPilot?style=flat-square&color=d73a49&label=Issues" alt="Open Issues"></a>
  <a href="https://github.com/wess09/AzurPilot/issues-pr"><img src="https://img.shields.io/github/issues-pr/wess09/AzurPilot?style=flat-square&color=ffb703&label=Pull%20Requests" alt="Pull Requests"></a>
  <a href="https://github.com/wess09/AzurPilot/commits/dev"><img src="https://img.shields.io/github/last-commit/wess09/AzurPilot?style=flat-square&color=586069&label=Last%20Commit" alt="Last Commit"></a>
  <a href="https://github.com/wess09/AzurPilot/graphs/commit-activity"><img src="https://img.shields.io/github/commit-activity/m/wess09/AzurPilot?style=flat-square&color=8957e5&label=Commit%20Activity" alt="Commit Activity"></a>
</p>

<p align="center">
  <a href="#프로젝트-개요-및-지표">개요 및 지표</a> •
  <a href="#gui-미리보기">미리보기</a> •
  <a href="#연계-생태계-프로젝트">생태계</a> •
  <a href="#핵심-기능">핵심 기능</a> •
  <a href="#시스템-아키텍처">아키텍처</a> •
  <a href="#환경-요구-사항-및-호환성">환경 규격</a> •
  <a href="#빠른-시작">빠른 시작</a> •
  <a href="#사용-전-설정">사용 전 설정</a> •
  <a href="#mcp-서비스">MCP 서비스</a> •
  <a href="#개발-활성도">개발 활성도</a> •
  <a href="#star-성장-추이">Star 추이</a> •
  <a href="#기술-스택-및-개발-가이드">기술 스택</a> •
  <a href="#커뮤니티-및-지원">커뮤니티</a>
</p>

</div>

---

## 프로젝트 개요 및 지표

<table width="100%">
  <thead>
    <tr>
      <th colspan="4" align="left">
        <img src="https://img.shields.io/badge/Project%20Overview-AzurPilot-181717?style=flat-square&logo=github&logoColor=white" alt="Overview">
        <b>프로젝트 핵심 실행 및 개발 지표</b>
      </th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="25%"><b>오픈소스 라이선스</b><br><a href="../LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square" alt="GPL-3.0"></a></td>
      <td width="25%"><b>Python 런타임</b><br><img src="https://img.shields.io/badge/Python-3.14.6%2B%20%2B%20uv-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python Runtime"></td>
      <td width="25%"><b>콘솔 인터페이스</b><br><img src="https://img.shields.io/badge/WebUI-React%2019%20%7C%20TUI-61DAFB?style=flat-square&logo=react&logoColor=black" alt="WebUI"></td>
      <td width="25%"><b>자동화 검증</b><br><a href="https://github.com/wess09/AzurPilot/actions"><img src="https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="CI Status"></a></td>
    </tr>
    <tr>
      <td width="25%"><b>저장소 크기</b><br><img src="https://img.shields.io/github/repo-size/wess09/AzurPilot?style=flat-square&color=586069" alt="Repo Size"></td>
      <td width="25%"><b>주요 언어</b><br><img src="https://img.shields.io/github/languages/top/wess09/AzurPilot?style=flat-square&color=3776AB" alt="Top Language"></td>
      <td width="25%"><b>지원 서버</b><br><img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84?style=flat-square" alt="Servers"></td>
      <td width="25%"><b>기본 포트</b><br><img src="https://img.shields.io/badge/Port-25548%20%7C%20MCP%2022268-00875a?style=flat-square" alt="Ports"></td>
    </tr>
    <tr>
      <td colspan="4">
        <b>빠른 바로가기:</b>
        <a href="https://azurpilot.com/"><img src="https://img.shields.io/badge/Web-공식%20웹사이트-0052cc?style=flat-square&logo=google-chrome&logoColor=white" alt="Website"></a>
        <a href="https://azurpilot.com/download.html"><img src="https://img.shields.io/badge/Download-런처%20다운로드-28a745?style=flat-square&logo=github&logoColor=white" alt="Download"></a>
        <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://img.shields.io/badge/Wiki-Ask%20DeepWiki-6366F1?style=flat-square" alt="Ask DeepWiki"></a>
        <a href="https://join.nanoda.work/#/"><img src="https://img.shields.io/badge/QQ-커뮤니티-d73a49?style=flat-square&logo=tencent-qq&logoColor=white" alt="QQ Group"></a>
        <a href="https://github.com/wess09/AzurPilot/issues/new/choose"><img src="https://img.shields.io/badge/Issue-버그%20제보-f5a623?style=flat-square&logo=githubissues&logoColor=white" alt="New Issue"></a>
        <a href="https://github.com/wess09/AzurPilot/pulls"><img src="https://img.shields.io/badge/PR-코드%20기여-6f42c1?style=flat-square&logo=git&logoColor=white" alt="Pull Request"></a>
      </td>
    </tr>
  </tbody>
</table>

---

<table width="100%">
  <tr>
    <td width="70%" valign="middle">
      <img src="https://img.shields.io/badge/AI%20Doc-DeepWiki-6366F1?style=flat-square" alt="DeepWiki Tag"><br>
      <h3>Ask DeepWiki AI 코드베이스 질의응답</h3>
      <p>스케줄러 루프, 대형 작전 스마트 계획, WebSocket v1 프로토콜, MCP 도구 규격이나 내부 모듈 위치가 궁금하다면 전체 저장소가 색인된 DeepWiki에 직접 질문하거나 <a href="modules/README.md">모듈 문서 색인</a>을 참고하세요.</p>
      <div>
        <a href="https://deepwiki.com/wess09/AzurPilot"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></a>
        <a href="modules/README.md"><img src="https://img.shields.io/badge/Docs-모듈%20문서%20색인-0052cc?style=flat-square" alt="Module Docs"></a>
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
      <h3>AzurPilot이 도움이 되셨다면</h3>
      <p>안내: 이 프로젝트의 핵심 개선과 새 아키텍처는 상당 부분 AI 보조(VibeCoding)로 작성되어 예외 상황이 있을 수 있습니다. Issue 제보와 Pull Request를 통한 기여를 환영하며, 오른쪽 버튼으로 Star를 눌러 응원해 주세요!</p>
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

## GUI 미리보기

<div align="center">
  <img src="images/GUI.png" alt="AzurPilot WebUI 미리보기" width="800">
  <p><b>WebUI 실행 개요</b> · 다중 인스턴스 스케줄링, 실시간 자원 카드, AI 오류 진단 로그, 통계 차트 및 라이트/다크/글래스 테마 지원</p>
  <p>
    <img src="https://img.shields.io/badge/Themes-Modern%20Light%20%7C%20Dark%20%7C%20Minimal-0052cc?style=flat-square" alt="Themes">
    <img src="https://img.shields.io/badge/Material-Glass%20%7C%20Plain-6366F1?style=flat-square" alt="Material">
    <img src="https://img.shields.io/badge/Default%20URL-127.0.0.1%3A25548-28a745?style=flat-square" alt="Default URL">
  </p>
</div>

---

## 연계 생태계 프로젝트

크로스 플랫폼 런처, Android 실행 환경, 업스트림 프레임워크 및 커뮤니티 포크와 함께 동작합니다:

<table width="100%">
  <tr>
    <td width="33%" valign="top">
      <div align="center">
        <a href="https://github.com/wess09/AzurPilot">
          <img src="https://img.shields.io/badge/Repository-AzurPilot-181717?style=for-the-badge&logo=github&logoColor=white" alt="AzurPilot">
        </a>
      </div>
      <br>
      <b>핵심 자동화 엔진 (현재 저장소)</b>
      <p>WebUI, Textual TUI, MCP SSE 서버, 비전 인식 파이프라인 및 다차원 통계 데이터베이스를 통합한 자동화 코어입니다.</p>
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
      <b>크로스 플랫폼 데스크톱 런처</b>
      <p>Tauri 2 + Rust 기반의 Windows / macOS / Linux 네이티브 런처로, 내장 uv와 Python 3.14.x 원클릭 배포 및 업데이트를 지원합니다(<a href="https://github.com/wess09/alas-launcher">alas-launcher</a> 포함).</p>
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
      <b>Android 올인원 실행 환경</b>
      <p>내장 Ubuntu 24.04 + PRoot로 루팅 없이 모바일 단말 실행을 지원하며, 백그라운드 가상 화면, 전역 플로팅 오버레이, NPU OCR 가속을 제공합니다.</p>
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
      <b>업스트림 원본 프로젝트 (ALAS)</b>
      <p>오리지널 AzurLaneAutoScript 저장소로, 스크린샷-인식-제어 상태 루프와 자동화 프레임워크의 기반입니다.</p>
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
      <b>플랫폼 및 지역 파생 버전</b>
      <p>• <a href="https://github.com/nnieie/AzurPilot">AzurPilot 라즈베리파이 버전</a>: 라즈베리파이 / Termux 실기기용 CN 배포판.<br>• <a href="https://github.com/AliceLiddell01/AzurPilot-private-Ru">AzurPilot-private-Ru</a>: 제어 가능한 업데이트와 외부 의존성을 줄인 개인용 러시아어 버전.</p>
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
      <b>운영 도구 및 모바일 클라이언트</b>
      <p>• <a href="https://github.com/lajiovo/PerseusAutoScript">PerseusAutoScript</a>: 백그라운드 무인 제어, 폐루프 자가 치유, 다중 알림 툴킷.<br>• <a href="https://github.com/syyxl3111/AzurRem">AzurRem</a>: Kotlin + Jetpack Compose 네이티브 Android 클라이언트 및 PC 게이트웨이.</p>
      <hr>
      <div>
        <img src="https://img.shields.io/badge/Ops-Self--Healing-00875a?style=flat-square" alt="Ops">
        <img src="https://img.shields.io/badge/Client-Kotlin%20Compose-7F52FF?style=flat-square" alt="AzurRem">
      </div>
    </td>
  </tr>
</table>

---

## 핵심 기능

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/모듈-전역%20및%20일상%20자동화-0052cc?style=flat-square" alt="Tag"><br>
      <h3>해역 공략과 모항 일상 완전 자동화</h3>
      <p>일반/어려움/이벤트/공투/SP/EX/작전 문서 해역 자동 출격 및 컨디션 관리와 함께, 의뢰·과학연구·숙소·전술학원·상점·일괄 퇴역·아일랜드(Island)·프라이빗 숙소를 지원합니다.</p>
      <div>
        <img src="https://img.shields.io/badge/전투-메인%20%7C%20이벤트%20%7C%20작전문서-blue?style=flat-square" alt="Campaign">
        <img src="https://img.shields.io/badge/모항-의뢰%20%7C%20연구%20%7C%20퇴역-teal?style=flat-square" alt="Daily">
        <img src="https://img.shields.io/badge/확장-아일랜드%20%7C%20숙소-orange?style=flat-square" alt="Island">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/모듈-대형%20작전-00875a?style=flat-square" alt="Tag"><br>
      <h3>대형 작전(세이렌 작전) 스마트 루프</h3>
      <p>침식 해역 정리, 비밀/심연 해역 도전, 애쉬 비콘(META), 항구 상점 순회 보급 및 스마트 행동력 스케줄링을 자동 수행합니다.</p>
      <div>
        <img src="https://img.shields.io/badge/작전-침식%20%7C%20심연%20%7C%20META-brightgreen?style=flat-square" alt="OS">
        <img src="https://img.shields.io/badge/계획-행동력%20최적화-blue?style=flat-square" alt="AP Strategy">
        <img src="https://img.shields.io/badge/안정성-멈춤%20자동%20복구-orange?style=flat-square" alt="Guard">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/모듈-컴퓨터%20비전-5C3EE8?style=flat-square" alt="Tag"><br>
      <h3>비전 인식 및 멀티 백엔드 OCR</h3>
      <p>1280×720 표준 스크린샷 규격을 기반으로 OpenCV 템플릿/색상 매칭과 원근 맵 격자 인식을 수행하며, RapidOCR / NCNN과 ONNX Runtime(Windows ML / CPU)을 결합합니다.</p>
      <div>
        <img src="https://img.shields.io/badge/비전-OpenCV%20%2B%20Numba-5C3EE8?style=flat-square" alt="OpenCV">
        <img src="https://img.shields.io/badge/OCR-RapidOCR%20%7C%20NCNN-purple?style=flat-square" alt="OCR">
        <img src="https://img.shields.io/badge/가속-ONNX%20%2F%20WindowsML-0078D6?style=flat-square" alt="WindowsML">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/모듈-WebUI%20콘솔-172b4d?style=flat-square" alt="Tag"><br>
      <h3>현대적인 React 19 WebUI</h3>
      <p>React 19 + TypeScript + Vite 8 + Tailwind CSS 4로 구축되었으며, 청크 분할 WebSocket v1 채널로 실시간 일정, 구조화된 로그, 화면 미리보기와 다중 인스턴스 탭을 제공합니다.</p>
      <div>
        <img src="https://img.shields.io/badge/프론트-React%2019%20%2B%20Vite%208-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React 19">
        <img src="https://img.shields.io/badge/프로토콜-분할%20WS%20v1-009688?style=flat-square" alt="WS v1">
        <img src="https://img.shields.io/badge/테마-Glass%20%7C%20Plain%20%7C%20Minimal-blue?style=flat-square" alt="Themes">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/모듈-터미널%20UI-403294?style=flat-square" alt="Tag"><br>
      <h3>Textual 터미널 UI(TUI)</h3>
      <p><code>uv run python gui.py --tui</code>로 비동기 터미널 콘솔을 실행합니다. Textual + Rich 기반으로 Linux 서버와 SSH 환경에서 단축키 기반 제어와 설정 편집을 지원합니다.</p>
      <div>
        <img src="https://img.shields.io/badge/스택-Textual%20%2B%20Rich-purple?style=flat-square" alt="Textual">
        <img src="https://img.shields.io/badge/환경-SSH%20%2F%20헤드리스-lightgrey?style=flat-square" alt="Headless">
        <img src="https://img.shields.io/badge/실행-gui.py%20--tui-blue?style=flat-square" alt="TUI Flag">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/모듈-AI%20에이전트-00875a?style=flat-square" alt="Tag"><br>
      <h3>AI Agent 연동을 위한 MCP SSE 서버</h3>
      <p>WebUI <code>/mcp/sse</code>(포트 25548) 또는 <code>-m module.mcp.server_sse</code> 단독 실행(포트 22268)을 통해 탐색·설정 패치·통계 조회·기기 제어를 위한 25개의 <code>azurpilot_</code> 도구를 제공합니다.</p>
      <div>
        <img src="https://img.shields.io/badge/전송-MCP%20SSE-00875a?style=flat-square" alt="MCP SSE">
        <img src="https://img.shields.io/badge/도구-25개%20구조화%20API-blue?style=flat-square" alt="25 Tools">
        <img src="https://img.shields.io/badge/제어-lease_id%20잠금-orange?style=flat-square" alt="Lease">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/모듈-통계%20및%20함대%20분석-de350b?style=flat-square" alt="Tag"><br>
      <h3>통계 대시보드, 도크 원장 및 자원 흐름</h3>
      <p>SQLite v1 영속 DB와 ECharts 시각화로 자원 추이, 생키(Sankey) 흐름도, 드롭/연구 통계, 공유 도크 스캔 원장, 함대 기술 및 멘탈 유닛 계산기를 제공합니다.</p>
      <div>
        <img src="https://img.shields.io/badge/차트-ECharts%20%2B%20Sankey-red?style=flat-square" alt="ECharts">
        <img src="https://img.shields.io/badge/함대-함대기술%20%2B%20계산기-blue?style=flat-square" alt="Fleet">
        <img src="https://img.shields.io/badge/저장소-SQLite%20v1-green?style=flat-square" alt="SQLite">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/모듈-스마트%20운영-ff5630?style=flat-square" alt="Tag"><br>
      <h3>AI 오류 진단 및 다중 채널 알림</h3>
      <p>OpenAI SDK로 오류 트레이스를 자동 분석하여 근본 원인과 조치 가이드를 리포트하며, OnePush 다중 채널 알림과 Discord Rich Presence 상태를 지원합니다.</p>
      <div>
        <img src="https://img.shields.io/badge/LLM-OpenAI%20진단-412991?style=flat-square" alt="OpenAI">
        <img src="https://img.shields.io/badge/알림-OnePush-brightgreen?style=flat-square" alt="OnePush">
        <img src="https://img.shields.io/badge/상태-Discord%20RPC-5865F2?style=flat-square" alt="Discord RPC">
      </div>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/모듈-원격%20접속%20보안-0057ff?style=flat-square" alt="Tag"><br>
      <h3>원격 접속 및 자격 증명 금고</h3>
      <p>Cloudflare 터널(<code>pyflared</code>), WebUI·MCP 공용 비밀번호 인증(<code>--key</code> / <code>password.txt</code>), TPM / DPAPI 기반 인스턴스 계정 금고 암호화를 지원합니다.</p>
      <div>
        <img src="https://img.shields.io/badge/터널-Cloudflare-F38020?style=flat-square" alt="Cloudflare">
        <img src="https://img.shields.io/badge/보안-TPM%20%2F%20DPAPI-blue?style=flat-square" alt="Vault">
        <img src="https://img.shields.io/badge/인증-Bearer%20%7C%20X--API--Key-teal?style=flat-square" alt="Auth">
      </div>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/모듈-배포%20및%20개발-ff991f?style=flat-square" alt="Tag"><br>
      <h3>재현 가능한 의존성과 핫 리로드</h3>
      <p><code>uv.lock</code> 기반 의존성 잠금, 데스크톱 런처, Linux 원클릭 배포 및 <code>gui.py -r</code> 핫 리로드를 제공하며, 데스크톱·Android 환경과 코어 엔진을 공유합니다.</p>
      <div>
        <img src="https://img.shields.io/badge/의존성-uv.lock%20고정-DE5FE9?style=flat-square" alt="uv.lock">
        <img src="https://img.shields.io/badge/디버그-gui.py%20-r%20자동%20재빌드-orange?style=flat-square" alt="Hot Reload">
        <img src="https://img.shields.io/badge/지원-Win%20%7C%20Mac%20%7C%20Linux%20%7C%20Android-3DDC84?style=flat-square" alt="Cross Platform">
      </div>
    </td>
  </tr>
</table>

---

## 시스템 아키텍처

제어 인터페이스, 런타임 감독자, 자동화 코어 및 기기 계층이 명확히 분리된 구조입니다:

```mermaid
graph TD
    subgraph Clients ["제어 인터페이스 및 연동"]
        WEB["React 19 WebUI<br/>(127.0.0.1:25548 · 로그 / 대시보드 / 설정)"]
        TUI["Textual TUI<br/>(gui.py --tui · 터미널 운영)"]
        MCP["MCP 클라이언트 / AI Agent<br/>(/mcp/sse 또는 22268 · 25개 도구)"]
        HOST["외부 호스트<br/>(AzurPilotLauncher / Android 컨테이너)"]
    end

    subgraph Runtime ["API 및 런타임 계층 (Starlette / Uvicorn)"]
        API["WebSocket v1 API<br/>(분할 전송 / 인증 / 설정 트랜잭션)"]
        PROC["워커 프로세스 감독자<br/>(인스턴스 격리 / 상태 복구)"]
        LLM["운영 보조 서비스<br/>(OpenAI 진단 / OnePush / Cloudflare)"]
    end

    subgraph Engine ["자동화 코어 및 저장소 (module/ & campaign/)"]
        SCHED["스케줄러 및 설정 스키마<br/>(YAML -> config_generated.py)"]
        TASKS["게임 모듈<br/>(해역 / 대세계 / 의뢰 / 연구 / 퇴역 / 아일랜드 / 함대)"]
        VISION["비전 및 OCR 파이프라인<br/>(OpenCV + RapidOCR / NCNN / ONNX)"]
        DB["영속 저장소<br/>(SQLite v1 통합 DB)"]
    end

    subgraph Device ["기기 제어 계층"]
        ADB["adbutils / uiautomator2<br/>(1280x720 캡처 및 터치 입력)"]
        GAME["벽람항로 에뮬레이터 / 실기기<br/>(CN / EN / JP / TW)"]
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

## 환경 요구 사항 및 호환성

<table width="100%">
  <thead>
    <tr>
      <th width="20%">항목</th>
      <th width="36%">요구 사양</th>
      <th width="44%">설명</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><b>Python 환경</b></td>
      <td><img src="https://img.shields.io/badge/Python-3.14.6%20~%20%3C3.14.14-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"></td>
      <td><code>uv</code>와 루트 <code>.venv</code>로 관리하며, 배포용 런처에는 전체 런타임이 포함됩니다.</td>
    </tr>
    <tr>
      <td><b>Node.js(프론트엔드 빌드)</b></td>
      <td><img src="https://img.shields.io/badge/Node.js-%3E%3D%2022.12.0-339933?style=flat-square&logo=nodedotjs&logoColor=white" alt="Node.js"></td>
      <td><code>frontend/</code> 수정 또는 소스 빌드 시에만 필요하며, CI는 Node.js 24를 사용합니다.</td>
    </tr>
    <tr>
      <td><b>화면 해상도</b></td>
      <td><img src="https://img.shields.io/badge/Resolution-1280x720%20(16%3A9)-0052cc?style=flat-square" alt="Resolution"></td>
      <td>ADB 디버깅 가능한 16:9 <code>1280×720</code>(DPI 240) 에뮬레이터 및 기기를 지원합니다.</td>
    </tr>
    <tr>
      <td><b>운영체제</b></td>
      <td><img src="https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-181717?style=flat-square" alt="OS"></td>
      <td>Linux 소스 실행 시 <code>libgl1</code>, <code>libglib2.0-0</code>, <code>libgomp1</code>가 필요하며 모바일은 <a href="https://github.com/wess09/AzurPilot-for-Android">Android 버전</a>을 지원합니다.</td>
    </tr>
    <tr>
      <td><b>지원 서버</b></td>
      <td><img src="https://img.shields.io/badge/Servers-CN%20%7C%20EN%20%7C%20JP%20%7C%20TW-3DDC84?style=flat-square" alt="Servers"></td>
      <td>CN / EN / JP / TW 클라이언트별 이미지 템플릿과 OCR 규칙을 독립적으로 유지합니다.</td>
    </tr>
  </tbody>
</table>

---

## 빠른 시작

<table width="100%">
  <tr>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/Step-01-blue?style=flat-square" alt="Step 1"><br>
        <h4>실행 방식 선택</h4>
      </div>
      일반 사용자는 <a href="https://azurpilot.com/download.html">공식 런처</a> 또는 Linux 원클릭 배포를 권장합니다.
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/Step-02-indigo?style=flat-square" alt="Step 2"><br>
        <h4>의존성 준비</h4>
      </div>
      런처는 uv·Python 3.14·ADB를 자동 설치하며, 소스 사용자는 <code>uv sync --frozen --no-dev</code>를 실행합니다.
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/Step-03-purple?style=flat-square" alt="Step 3"><br>
        <h4>콘솔 시작</h4>
      </div>
      <code>uv run python gui.py</code> 실행 후 <code>http://127.0.0.1:25548</code>에 접속하거나 <code>--tui</code>로 터미널 UI를 엽니다.
    </td>
    <td width="25%" valign="top">
      <div align="center">
        <img src="https://img.shields.io/badge/Step-04-green?style=flat-square" alt="Step 4"><br>
        <h4>게임 설정 완료</h4>
      </div>
      <a href="#사용-전-설정">사용 전 설정</a>을 완료하고 ADB를 연결하면 자동화를 시작할 수 있습니다.
    </td>
  </tr>
</table>

### 방법 A: 데스크톱 런처 (권장)

> 💡 **바로 실행**: [AzurPilot 다운로드 페이지](https://azurpilot.com/download.html) 또는 [AzurPilotLauncher Releases](https://github.com/wess09/AzurPilotLauncher/releases/latest)에서 Windows / macOS / Linux 런처를 내려받을 수 있습니다.

### 방법 B: Linux 원클릭 배포

```shell
curl -fsSL https://azurpilot.com/install/deploy-image.sh | sudo -E bash
```

### 방법 C: 소스 코드 실행

```bash
# 1. 루트 .venv에 프로덕션 의존성 동기화 (uv 및 Python >= 3.14.6 필요)
uv sync --frozen --no-dev

# 2. WebUI 시작 (기본 http://127.0.0.1:25548)
uv run python gui.py

# 선택: Textual 터미널 UI 시작 (SSH / 헤드리스 서버용)
uv run python gui.py --tui

# 개발 핫 리로드: .py 변경 감지 시 WebUI 자동 재빌드 (실행 중인 인스턴스가 재시작되므로 파밍 중 사용 금지)
uv run python gui.py -r
```

자세한 실행 옵션은 [WebUI 런처 문서](modules/entry/gui.md) 및 [TUI 문서](modules/entry/tui.md)를 참고하세요.

> [!IMPORTANT]
> 사용 전에 반드시 아래 [사용 전 설정](#사용-전-설정)을 완료하세요. 설정이 누락되면 이미지 인식 실패나 작업 정지가 발생할 수 있습니다.

> [!WARNING]
> 실험적 기능이 포함되어 있으므로 사용 전 `config/` 설정을 백업하고, 문제 발생 시 로그와 함께 제보해 주세요.

---

## 사용 전 설정

사용 전에 아래 기준에 따라 게임 내 설정을 변경해야 합니다:

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/설정-일반%20옵션-0052cc?style=flat-square" alt="General">
      <h4>메인 메뉴 → 오른쪽 하단 설정 → 왼쪽 사이드바 옵션</h4>
      <table>
        <thead>
          <tr><th>설정 이름</th><th>권장 값</th></tr>
        </thead>
        <tbody>
          <tr><td>프레임 설정</td><td><b>60 FPS</b></td></tr>
          <tr><td>대형 작전 설정, TB 안내 축소</td><td><b>켜기</b></td></tr>
          <tr><td>대형 작전 설정, 자율 모드 중 아이템 자동 제출</td><td><b>켜기</b></td></tr>
          <tr><td>대형 작전 설정, 안전 해역에서 자율 모드 기본 켜기</td><td><b>끄기</b></td></tr>
          <tr><td>스토리 자동 재생</td><td><b>켜기</b></td></tr>
          <tr><td>스토리 자동 재생 속도 조정</td><td><b>초고속</b></td></tr>
          <tr><td>대기 모드 설정, 대기 모드 활성화</td><td><b>끄기</b></td></tr>
          <tr><td>기타 설정, 중복 캐릭터 획득 알림</td><td><b>끄기</b></td></tr>
          <tr><td>기타 설정, 빠른 교체 재확인 화면</td><td><b>끄기</b></td></tr>
          <tr><td>기타 설정, 정산 캐릭터 표시</td><td><b>끄기</b></td></tr>
        </tbody>
      </table>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/설정-대형%20작전%20및%20퇴역-00875a?style=flat-square" alt="OS & Retire">
      <h4>대형 작전 → 오른쪽 상단 레이더 → 지휘 모듈 → 잠수함 지원</h4>
      <table>
        <thead>
          <tr><th>설정 이름</th><th>권장 값</th></tr>
        </thead>
        <tbody>
          <tr><td>X 소모 시 잠수함 출격</td><td><b>체크 해제</b></td></tr>
        </tbody>
      </table>
      <br>
      <h4>메인 메뉴 → 건조 → 퇴역 → 톱니바퀴 아이콘 → 원클릭 퇴역</h4>
      <table>
        <thead>
          <tr><th>설정 이름</th><th>권장 값</th></tr>
        </thead>
        <tbody>
          <tr><td>선택 우선순위 1 / 2 / 3</td><td><b>R / SR / N</b></td></tr>
          <tr><td>풀돌파 동명 함선 보유 시 보존 수</td><td><b>보존 안 함</b></td></tr>
          <tr><td>풀돌파 동명 함선 미보유 시 보존 수</td><td><b>풀돌파 필요 수 또는 보존 안 함</b></td></tr>
        </tbody>
      </table>
    </td>
  </tr>
</table>

> [!CAUTION]
> **이미지 인식 주의사항**: UI 요소를 가리는 캐릭터 장비 효과, 특수 동적 스킨 및 화면을 덮는 외부 오버레이 표시를 제거해 주세요.

---

## MCP 서비스

AzurPilot은 Claude Code, Cursor, Antigravity 등의 AI 클라이언트에서 직접 연동할 수 있는 내장 MCP(Model Context Protocol) 서버를 제공합니다.

> [!NOTE]
> - 기본적으로 WebUI와 함께 `/mcp` 경로(기본 포트 **`25548`**)로 시작되며, `uv run python -m module.mcp.server_sse`로 단독 실행(포트 **`22268`**)할 수도 있습니다.
> - **포트 충돌 주의**: `22268` 포트는 OCR 서비스(`OcrServerPort`)의 기본 포트이기도 합니다. 같은 머신에서 WebUI와 단독 MCP를 동시에 실행할 때 포트 충돌에 주의하세요.
> - **인증 공유**: WebUI 비밀번호(`--key` / `config/deploy.yaml`의 `Password`)를 그대로 사용합니다. 비밀번호 없이 공용 주소를 수신하면 저장소 루트의 `password.txt`에 자동 생성됩니다. 미인증 요청은 `401`로 거부되며, 비밀번호 변경 후에는 WebUI 재시작이 필요합니다.

### 클라이언트 연결 설정

로컬 stdio 명령이 아닌 원격 HTTP 서비스(SSE 전송)이므로 `url`과 함께 `"type": "sse"`를 명시하세요:

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/연결-로컬%20호스트-0052cc?style=flat-square" alt="Local MCP"><br><br>
      <pre lang="json">{
  "mcpServers": {
    "azurpilot": {
      "type": "sse",
      "url": "http://127.0.0.1:25548/mcp/sse",
      "headers": {
        "Authorization": "Bearer &lt;WebUI 비밀번호&gt;"
      }
    }
  }
}</pre>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/연결-클라우드%20%2F%20인트라넷-6f42c1?style=flat-square" alt="Remote MCP"><br><br>
      <pre lang="json">{
  "mcpServers": {
    "azurpilot": {
      "type": "sse",
      "url": "http://[IP_ADDRESS]:25548/mcp/sse",
      "headers": {
        "Authorization": "Bearer &lt;WebUI 비밀번호&gt;"
      }
    }
  }
}</pre>
    </td>
  </tr>
</table>

- `[IP_ADDRESS]`를 실제 서버 또는 LAN 주소로 바꾸고, 변경된 포트가 있다면 함께 수정하세요.
- `X-API-Key: <WebUI 비밀번호>` 헤더도 지원합니다. URL만 입력 가능한 클라이언트는 `?key=<WebUI 비밀번호>` 쿼리를 사용할 수 있으나 URL 자체가 자격 증명이므로 공유에 유의하세요.

### MCP 도구 목록 (총 25개 `azurpilot_` 도구)

| 카테고리 | 도구 이름 | 기능 |
| --- | --- | --- |
| 인스턴스 관리 | `azurpilot_list_instances` | 인스턴스, 프로세스 상태, 현재 작업 목록 조회 |
| | `azurpilot_get_context` | 상태·현재 작업·일정/자원 요약·최근 오류·기기 기능 일괄 조회 |
| | `azurpilot_start_instance` / `azurpilot_stop_instance` | 인스턴스 시작 / 중지 |
| 작업 탐색 | `azurpilot_search_tasks` | 작업 ID, 표시 이름, 인자 문구 및 별칭 검색 |
| | `azurpilot_get_task_schema` | 매개변수 정의, 기본값, 선택지, 쓰기 가능 여부 조회 |
| 설정 및 일정 | `azurpilot_get_config` | 작업 또는 경로 단위로 설정 조회 및 revision 반환 |
| | `azurpilot_patch_config` | revision 검증을 포함한 원자적 일괄 수정(`dry_run` 지원) |
| | `azurpilot_set_task_schedule` | 활성 상태 및 다음 실행 시각 설정(예약 ≠ 완료) |
| 로그 및 관찰 | `azurpilot_get_logs` | 커서·레벨·키워드 기반 로그 조회 |
| 통계 | `azurpilot_get_statistics` | 자원·세이렌 작전·의뢰·함선 경험치·드롭·연구·창고·자원 흐름 조회 |
| | `azurpilot_get_statistics_schema` | 통계 필드 목록: 분류, 지표 키, 단위, 설명, 필터 |
| | `azurpilot_observe_device` | 스크린샷 및 해상도·방향·캡처 시각 메타데이터 조회 |
| 기기 제어 | `azurpilot_acquire_device_control` / `azurpilot_release_device_control` | 스케줄러 중지 후 `lease_id` 획득/해제(기본 30분) |
| | `azurpilot_click` / `azurpilot_swipe` / `azurpilot_long_press` | 좌표 탭, 스와이프, 길게 누르기(`lease_id` 필요) |
| | `azurpilot_input_text` / `azurpilot_press_key` | 텍스트 입력 및 키 전송(`lease_id` 필요) |
| | `azurpilot_adb_shell` | 화이트리스트 기반 읽기 전용 ADB 진단(`wm size`, `dumpsys battery` 등) |
| 작업 확인 | `azurpilot_get_operation` | `operation_id`로 쓰기 작업 최종 상태 확인 |
| 유지보수 | `azurpilot_restart_emulator` | 연결된 에뮬레이터 재시작 |
| | `azurpilot_restart_adb` | 전역 ADB 서비스 재시작 |
| | `azurpilot_update_application` | 애플리케이션 업데이트 요청(접수 ≠ 완료) |

모든 도구는 `inputSchema` / `outputSchema`와 안정적인 오류 코드를 제공합니다. 자세한 내용은 [MCP 서비스 문서](modules/entry/mcp-server.md)를 참고하세요.

---

## 개발 활성도

<table width="100%">
  <thead>
    <tr>
      <th colspan="3" align="left">
        <img src="https://img.shields.io/badge/Metrics-Repo%20Activity-5C3EE8?style=flat-square&logo=github&logoColor=white" alt="Metrics">
        <b>저장소 개발 활성도 및 CI 현황</b>
      </th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="33%">
        <b>커밋 빈도</b><br>
        <img src="https://img.shields.io/github/commit-activity/m/wess09/AzurPilot?style=flat-square&color=00d4aa" alt="Commit Activity"><br>
        <small>월간 커밋 활동 추이</small>
      </td>
      <td width="33%">
        <b>처리된 PR</b><br>
        <img src="https://img.shields.io/github/issues-pr-closed/wess09/AzurPilot?style=flat-square&color=6f42c1" alt="Closed PRs"><br>
        <small>완료된 Pull Request 합계</small>
      </td>
      <td width="33%">
        <b>해결된 Issue</b><br>
        <img src="https://img.shields.io/github/issues-closed/wess09/AzurPilot?style=flat-square&color=28a745" alt="Closed Issues"><br>
        <small>해결 완료된 Issue 통계</small>
      </td>
    </tr>
    <tr>
      <td width="33%">
        <b>개발 브랜치</b><br>
        <img src="https://img.shields.io/badge/Branch-dev%20%7C%20master-181717?style=flat-square&logo=git&logoColor=white" alt="Branches"><br>
        <small>개발 통합 및 릴리스 브랜치</small>
      </td>
      <td width="33%">
        <b>CI 파이프라인</b><br>
        <img src="https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="CI"><br>
        <small>Python 테스트 · Ruff · 스키마 · Playwright</small>
      </td>
      <td width="33%">
        <b>최신 커밋</b><br>
        <a href="https://github.com/wess09/AzurPilot/commits/dev"><img src="https://img.shields.io/github/last-commit/wess09/AzurPilot?style=flat-square&color=586069" alt="Last Commit"></a><br>
        <small>최신 코드 이력 추적</small>
      </td>
    </tr>
  </tbody>
</table>

---

## Star 성장 추이

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date&theme=dark" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date" />
    <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=wess09/AzurPilot&type=Date" width="100%" />
  </picture>
  <br>
  <sub>데이터 출처: <a href="https://star-history.com/#wess09/AzurPilot&Date">Star-History</a> · 클릭하여 대화형 차트 보기</sub>
</div>

---

## 기술 스택 및 개발 가이드

### 디렉터리 구조

```
.
├── alas.py                 # 핵심 스케줄러 CLI 진입점
├── gui.py                  # WebUI 서버, --tui 터미널 UI, -r 핫 리로드 진입점
├── module/                 # 자동화 코어, OCR, 기기 제어, API, MCP, 런타임, 설정 시스템
│   └── mcp/server_sse.py   # 단독 실행용 MCP SSE 서버 (기본 포트 22268)
├── campaign/               # 메인·이벤트·특수 해역 스크립트
├── frontend/               # React 19 + TypeScript + Vite WebUI 소스 및 테스트
├── assets/                 # CN / EN / JP / TW 서버별 1280x720 인식 에셋
├── deploy/                 # 환경 부트스트랩, 인스톨러 및 배포 도구
├── config/                 # 설정 템플릿, 배포 설정 및 인스턴스 파일
├── docs/modules/           # 모듈별 아키텍처 문서 및 작성 가이드
├── tests/                  # Python 유닛·계약·회귀 테스트 모음
└── licenses/               # 152개 서드파티 의존성 라이선스 모음
```

### 개발 및 검증 명령어

```bash
# 개발 의존성 동기화
uv sync --frozen

# 코드 검사 (CI와 동일한 치명적 구문 오류 및 미정의 이름 검사)
uv run ruff check . --select E9,F63,F7,F82 --ignore F821,F722

# Python 유닛 테스트
uv run python -m unittest discover -s tests

# 설정 YAML 또는 이미지 에셋 변경 후 생성 파일 업데이트
uv run -m module.config.config_updater
uv run -m dev_tools.button_extract

# 백엔드 API 또는 프론트엔드 변경 시 계약 동기화 및 빌드 검증
uv run python -m dev_tools.export_api_schema
npm run typecheck --prefix frontend
npm test --prefix frontend
```

### 핵심 기술 스택 및 AI 도구 카드

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Stack-백엔드%20및%20비전%20엔진-3776AB?style=flat-square&logo=python&logoColor=white" alt="Backend">
      <h4>코어 런타임 및 서비스 계층</h4>
      <table>
        <thead>
          <tr><th>구성 요소</th><th>역할</th></tr>
        </thead>
        <tbody>
          <tr><td><b>Starlette / Uvicorn</b></td><td>비동기 HTTP / WebSocket v1 / 내장 MCP 서버</td></tr>
          <tr><td><b>OpenCV / RapidOCR / NCNN</b></td><td>템플릿 매칭, 원근 격자 인식 및 OCR</td></tr>
          <tr><td><b>ONNX Runtime / WindowsML</b></td><td>DirectML 및 Linux/ARM64 추론 백엔드</td></tr>
          <tr><td><b>adbutils / uiautomator2</b></td><td>화면 캡처 및 터치 제어 브리지</td></tr>
          <tr><td><b>Textual / Rich / OpenAI / OnePush</b></td><td>TUI 콘솔, AI 오류 분석 및 다중 알림</td></tr>
        </tbody>
      </table>
    </td>
    <td width="50%" valign="top">
      <img src="https://img.shields.io/badge/Stack-프론트엔드%20및%20AI%20도구-61DAFB?style=flat-square&logo=react&logoColor=black" alt="Frontend">
      <h4>WebUI 스택 및 AI 개발 도구</h4>
      <table>
        <thead>
          <tr><th>구성 요소 / 도구</th><th>역할</th></tr>
        </thead>
        <tbody>
          <tr><td><b>React 19 / TypeScript / Vite 8</b></td><td>모던 SPA 콘솔 및 번들링 파이프라인</td></tr>
          <tr><td><b>Tailwind CSS 4 / Radix UI</b></td><td>디자인 토큰 기반 테마 및 접근성 컴포넌트</td></tr>
          <tr><td><b>ECharts / CodeMirror / XyFlow</b></td><td>통계/생키 차트, YAML 편집기 및 스케줄 그래프</td></tr>
          <tr><td><b>Playwright / Vitest</b></td><td>Mock / 실환경 E2E 및 단위 테스트</td></tr>
          <tr><td><b>AI 모델 및 개발 도구</b></td><td>Gemini · GPT · Claude · GLM · MiMo · DeepSeek · Kimi · Qwen · DouBao / Claude Code · Codex · Cursor · Antigravity · TRAE · ZCode · OpenCode · MiMoCode</td></tr>
        </tbody>
      </table>
    </td>
  </tr>
</table>

---

## 커뮤니티 및 지원

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <div align="center">
        <a href="https://github.com/wess09/AzurPilot/graphs/contributors">
          <img src="https://img.shields.io/badge/Community-Open%20Source%20Collaboration-blueviolet?style=for-the-badge&logo=github&logoColor=white" alt="Contributors">
        </a>
        <br><br>
        <h4>오픈소스 기여 및 피드백</h4>
        <p>Issue를 통한 오류 제보나 Pull Request를 통한 기능 개선·버그 수정·문서 보완을 언제든 환영합니다.</p>
        <a href="https://github.com/wess09/AzurPilot/graphs/contributors"><img src="https://img.shields.io/badge/Contributors-목록-181717?style=flat-square&logo=github&logoColor=white" alt="Contributors"></a>
        <a href="https://github.com/wess09/AzurPilot/issues/new/choose"><img src="https://img.shields.io/badge/New%20Issue-피드백-0052cc?style=flat-square&logo=githubissues&logoColor=white" alt="New Issue"></a>
        <a href="modules/README.md"><img src="https://img.shields.io/badge/Docs-모듈%20색인-00875a?style=flat-square" alt="Docs"></a>
      </div>
    </td>
    <td width="50%" valign="top">
      <div align="center">
        <a href="https://join.nanoda.work/#/">
          <img src="https://img.shields.io/badge/Community-Official%20Channels-d73a49?style=for-the-badge&logo=tencent-qq&logoColor=white" alt="QQ Community">
        </a>
        <br><br>
        <h4>공식 웹사이트 및 커뮤니티</h4>
        <p>공식 사이트에서 설치 가이드를 확인하거나 QQ 커뮤니티에서 다른 지휘관들과 설정을 공유해 보세요.</p>
        <a href="https://azurpilot.com/"><img src="https://img.shields.io/badge/공식%20사이트-azurpilot.com-0052cc?style=flat-square&logo=google-chrome&logoColor=white" alt="Website"></a>
        <a href="https://azurpilot.com/download.html"><img src="https://img.shields.io/badge/다운로드-전체%20플랫폼-28a745?style=flat-square" alt="Download"></a>
        <a href="https://join.nanoda.work/#/"><img src="https://img.shields.io/badge/QQ-커뮤니티-d73a49?style=flat-square&logo=tencent-qq&logoColor=white" alt="QQ Group"></a>
      </div>
    </td>
  </tr>
</table>

### 기여자

AzurLaneAutoScript와 커뮤니티 포크를 기반으로 계속 개발되고 있으며, 본 프로젝트와 런처, 업스트림 원본의 기여자들이 포함됩니다:

*본 프로젝트 기여자*

<a href="https://github.com/wess09/AzurPilot/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/AzurPilot&max=1000" alt="AzurPilot Contributors">
</a>

*런처 프로젝트([AzurPilotLauncher](https://github.com/wess09/AzurPilotLauncher) / [alas-launcher](https://github.com/wess09/alas-launcher))*

<a href="https://github.com/wess09/AzurPilotLauncher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/AzurPilotLauncher&max=1000" alt="AzurPilotLauncher Contributors">
</a>

<a href="https://github.com/wess09/alas-launcher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=wess09/alas-launcher&max=1000" alt="Launcher Contributors">
</a>

*ALAS 원본 프로젝트 기여자*

<a href="https://github.com/LmeSzinc/AzurLaneAutoScript/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=LmeSzinc/AzurLaneAutoScript&max=1000" alt="AzurLaneAutoScript Contributors">
</a>

---

## 라이선스 안내

<table width="100%">
  <tr>
    <td width="100%">
      <img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square" alt="GPL-3.0">
      <b>오픈소스 라이선스</b>
      <p>이 프로젝트는 업스트림 <a href="https://github.com/LmeSzinc/AzurLaneAutoScript">AzurLaneAutoScript</a>의 <a href="../LICENSE">GNU General Public License v3.0 (GPL-3.0)</a> 라이선스를 따릅니다. 데스크톱 런처 역시 GPL-3.0, Android 호스트 프로젝트는 AGPL-3.0 라이선스로 제공됩니다.</p>
      <p>의존하는 152개 업스트림 및 서드파티 컴포넌트의 라이선스 전문은 <a href="../licenses">licenses/</a> 디렉터리에 보관되어 있습니다. 사용·수정·배포 시 관련 라이선스 요건을 함께 준수하세요.</p>
    </td>
  </tr>
</table>

---

## 후원

<p align="center">
  <a href="https://afdian.com/a/miaonaa">
    <img src="images/afdian.jfif" alt="爱发电" width="200">
  </a>
  <br>
  <b>이 프로젝트 후원(서버 비용 또는 새 모델 훈련 등에 사용)</b>
</p>

<div align="center">
  <sub>AzurPilot은 오픈소스 라이선스를 준수하며 커뮤니티 주도로 유지관리됩니다. <a href="https://github.com/wess09/AzurPilot/issues">Issue</a> 또는 <a href="https://github.com/wess09/AzurPilot/pulls">Pull Request</a>를 통한 참여를 환영합니다.</sub>
</div>
