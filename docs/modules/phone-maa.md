# 手机端 Maa 任务交接

## 1. 入口与前提

`PhoneMaa` 是 AP 现有调度器中的普通任务，默认关闭，不创建第二套调度器。
只支持 Android 后台虚拟屏模式；串号、截图、输入方式都必须为 `azurpilot_android`。
Android 桥接的 `ping` 必须返回 `capabilities.phoneMaa = 1`。
Maa 宿主必须集成 `com.aliothmoon.maafw.external.ExternalRunActivity`，且已通过自己的界面连接特权服务。
AP 的内嵌 Shizuku 不代表 Maa 已获授权；冷启动未连接时不会弹授权框或自动重启服务。

配置入口：`PhoneMaa.PhoneMaa.Project` 与 `PhoneMaa.PhoneMaa.Registry`。
默认项目为 `maa_kes`；成功间隔 1440 分钟，失败间隔 120 分钟。
启用前先核对注册表中的宿主包名、游戏包名和 Activity；默认指向官方 Maa_Kes 包，不自动改用兼容包。

## 2. 执行链与结果

```text
AP 调度 PhoneMaa
  → Android release（停止 AP capture/input/VD，排空共享帧）
  → 确认 AL 已 force-stop
  → 项目 pre → Maa 显式入口
  → 等待经 nonce 认证的 terminal，分别读取 success 与 drained
  → 已排空才允许 post / 停止目标游戏
  → Android restore → 请求 AP 既有 Restart → 继续原调度器
```

`phone_maa_*` 使用既有 TCP 22301 换行 JSON 协议，不是 HTTP。
`run` 不自动重发；收到 `launch_unknown` 可继续查询同一 run，不能另起任务赌启动结果。
启动返回成功、Maa UI 显示 Idle、超时或协程结束均不等于 native 排空。
业务结果与资源安全分开记账：即使任务成功，`drained=false` 也会停止 AP worker，禁止抢回设备。

| 失败位置 | AP 结果及恢复 |
| --- | --- |
| AP 释放失败 | `recoverable`；只有安全 restore 后才可继续，不计任务失败 |
| AL 停止／切换失败 | `recoverable`；安全恢复后请求 Restart |
| 宿主缺失／启动失败 | `False`，发送失败通知；不自动弹权限请求 |
| 终态超时／排空不明 | `False`，禁止停止仍可能运行的目标游戏；停 worker |
| post／目标游戏清理失败 | 记录清理错误，不覆盖 Maa 业务结果 |
| restore／Restart 请求失败 | 保留业务结果，停 worker，等待人工确认 |

`TaskRestartLimit` 沿用 AP 成功重启模拟器的计数语义；交接本身不扣额度。
只有 `True` 清零任务失败次数，`recoverable` 保留，`False` 增加。

## 3. 增加项目：配置与图标

注册表位于 `module/phone_maa/projects.json`，图标必须位于注册表目录内。
复制禁用的 `demo` 条目，替换以下字段，再设置 `enabled=true`：

```json
{
  "id": "my_maa", "display_name": "My Maa", "icon": "icons/my_maa.svg", "enabled": true,
  "game": {"package": "org.example.game", "activity": "org.example.game.MainActivity",
           "force_stop_before": true, "force_stop_after": true},
  "host": {"package": "org.example.maa",
           "entry": "com.aliothmoon.maafw.external.ExternalRunActivity",
           "args": {"profile": "", "tasks": ["ExampleTask"], "options": {}}},
  "run": {"mode": "activity", "timeout_s": 1800, "wait_for": "broadcast"},
  "pre": [], "post": []
}
```

无需项目专用 Python/Kotlin 适配代码，但新宿主仍须使用同一外部入口协议。
`profile` 空串选择当前激活配置，非空先按 ID、再按唯一名称解析；不修改保存配置。
`tasks` 可省略以使用保存配置中的启用任务；提供时必须是非空、无重复的 PI V2 原始名称列表。
`options` 为 `{任务名: {选项名: case字符串 / case字符串数组 / 输入字段对象}}`，不是 pipeline override。
宿主校验 controller/resource、选项可达性和 case 值；不接受文件路径、任意 agent 或 pipeline 注入。
`pre/post` 只允许顺序执行 `force_stop`、`wait_foreground`，最多各 16 项；仅能操作声明的游戏／宿主。
`timeout_s` 为 1–86400 的整数；单项 primitive 超时为 1–120 秒。
图标是注册表元数据；本补丁未增加自定义图标展示控件。

## 4. 验证

在 AP 仓库根目录执行：

```sh
uv run ruff check . --select E9,F63,F7,F82 --ignore F821,F722
uv run python -m unittest discover -s tests -p test_phone_maa.py
uv run python -m unittest discover -s tests
uv run -m module.config.config_updater
```

真机必须先安装已核对签名、原有修复和完整运行资源的同签构建，不能用 Kotlin 编译成功代替 APK 验证。
在 Maa 界面选好配置并连接特权服务；在 AP 界面启用 PhoneMaa、设置到期时间，再启动正常调度器。
若由现有 WebSocket API 操作，应先取得配置 revision，使用 `config.patch`，再调用 `scheduler.start`。
不要把 `tasks.run(PhoneMaa)` 当成完整闭环验收：该入口只运行单任务，不接着消费 Restart。
API 返回 `authRequired=true` 时停止，使用正常登录流程；不读取或绕过本机令牌。
日志必须依次证明同一 run 的 released、running、terminal、restored，以及 AP Restart 后恢复截图／任务。
对超时、伪造回执和 native 排空失败分别验收；仅 mock 测试通过不证明手机资源互斥。

## 5. 安全边界与人工恢复

Maa 入口受 `android.permission.DUMP` 保护，但该权限也可能授予 development 应用，并非严格 UID 0/2000 白名单。
API 33 及以下不能从 Activity 找回原始 `am` Binder 调用者；结果必须额外通过内存 nonce 认证。
nonce 不进入 Python、日志、状态响应或持久化文件；既有无鉴权 TCP shell 不是本补丁新增的安全边界。
Android 仅持久化一个无密钥 pending 标记。进程重启后若标记仍在，默认拒绝抢回 capture/input。
不要自动删除标记、重装／清数据或以杀进程猜测排空；先人工确认 Maa 特权进程、VD、采集与输入均已退出。
普通 UID 的入口拒绝测试必须由无 DUMP 权限的应用发起；`adb shell am start` 不能证明这一点。
