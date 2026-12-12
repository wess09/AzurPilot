# AzurPilot Android 虚拟屏可中断长按协议 v1

**状态：待两端实现。** Android 端扩展现有代理，不需要识别游戏、读取食物数量或计算喂食时长。Python 端负责截图、判断何时松手，以及兼容旧代理。

## 1. Android 端要交付什么

1. 在现有 `ping` 响应的 `capabilities` 字符串数组里追加 `touch_v1`，保留原字段。只有当前虚拟屏支持完整手势和按住期间截图时才声明。
2. 新增一个 `touch` 方法，接受 `down`、`move`、`up`、`cancel` 四个动作。首版只需单指。每次注入后立即应答，按住期间允许同一连接继续请求 `screencap`。
3. 连接断开、超时或屏幕销毁时主动取消触摸。每个虚拟屏同时只允许一个触点。

现有 [Python 桥接](../../module/device/method/azurpilot_android.py) 的 `long_click_azurpilot_android` 使用固定时长的原地 `swipe`。后宅需要根据游戏画面提前松手。Python 的请求与截图共用一把锁，如果 `down` 一直等到手势结束才回复，客户端就无法发送截图和松手请求。

## 2. 传输和字段

沿用本机 TCP 长连接，默认地址 `127.0.0.1:22301`。请求和响应各占一行 UTF-8 JSON，行尾为 LF。一次请求对应一次响应，原样返回整数 `id`。除现有截图帧外没有二进制负载。不要主动发送超时通知行，否则会打乱下一条响应。

| 请求字段 | 类型 | 约定 |
| --- | --- | --- |
| `id` | 整数 | 单次请求编号，每次动作不同 |
| `method` | 字符串 | 固定为 `touch` |
| `action` | 字符串 | `down`、`move`、`up` 或 `cancel` |
| `gesture_id` | 字符串 | 客户端为每次按下生成 UUID，直到释放都用同一个值 |
| `x`、`y` | 整数 | 仅 `down`、`move` 必填。左上角为原点，横屏 1280×720，范围 0–1279 和 0–719。释放使用最后成功注入的位置 |

复用现有 `click` 对应的虚拟屏和坐标映射，坐标只转换一次。手势期间固定屏幕实例，禁止回落到物理主屏。无需传入 `duration`、`displayId` 或多指编号。

## 3. 完整往返示例

下方每组相邻两行依次为请求和响应。示例坐标仅说明格式，联调时请在测试画布上使用。实际截图的 JSON 行后紧跟 `length` 字节，示例省略像素。读取完整帧后才能解析下一行。

```jsonl
{"id":1,"method":"ping"}
{"id":1,"ok":true,"capabilities":["touch_v1"]}
{"id":2,"method":"touch","action":"down","gesture_id":"ed232f67-7bc4-45c0-9447-1c909a44dca7","x":640,"y":360}
{"id":2,"ok":true,"state":"pressed"}
{"id":3,"method":"screencap"}
{"id":3,"ok":true,"width":1280,"height":720,"channels":3,"length":2764800}
{"id":4,"method":"touch","action":"move","gesture_id":"ed232f67-7bc4-45c0-9447-1c909a44dca7","x":640,"y":360}
{"id":4,"ok":true,"state":"pressed"}
{"id":5,"method":"touch","action":"up","gesture_id":"ed232f67-7bc4-45c0-9447-1c909a44dca7"}
{"id":5,"ok":true,"state":"idle"}
```

异常退出时用下面的请求替代正常的 `up`。同一手势已释放时重复取消也返回成功，不再注入事件。

```jsonl
{"id":6,"method":"touch","action":"cancel","gesture_id":"ed232f67-7bc4-45c0-9447-1c909a44dca7"}
{"id":6,"ok":true,"state":"idle"}
```

## 4. Android 端状态机

按虚拟屏串行处理触摸状态变更。保存连接标识、手势 ID、屏幕实例、按下时间、最后坐标和最近一次触摸时间。截图编码和网络写入期间不要持有触摸状态锁。

| 当前状态 | 输入 | 行为 |
| --- | --- | --- |
| 空闲 | 合法 down | 注入一次 ACTION_DOWN，成功后记录手势，返回 pressed |
| 按住 | 同连接、同手势 move | 注入 ACTION_MOVE，允许原地移动，更新坐标和活动时间 |
| 按住 | 同连接、同手势 up | 注入 ACTION_UP，清理状态，返回 idle |
| 按住 | 同连接、同手势 cancel | 注入 ACTION_CANCEL，清理状态，返回 idle |
| 按住 | ping 或 screencap | 正常服务，保持按住，不续期 |
| 按住 | 另一手势 down、click 或 swipe | 返回 TOUCH_BUSY，原手势保持不变 |
| 按住 | 其他连接或错误手势的 move、up、cancel | 返回 GESTURE_MISMATCH，不动当前触点 |
| 空闲 | move 或 up | 返回 NO_ACTIVE_TOUCH |
| 空闲 | cancel | 返回 idle，便于异常清理 |

**事件构造。** 若底层使用 [Android MotionEvent](https://developer.android.com/reference/android/view/MotionEvent)，整次手势保持相同的 pointer ID、触屏来源、目标屏幕和 `downTime`。首次按下时用 `SystemClock.uptimeMillis()` 记录 `downTime`，后续每个事件用同一时钟取 `eventTime`。不要把 move 实现为新的点击。若底层已有分离触控接口，直接映射即可。

**超时与退出。** v1 约定 5 秒未收到有效 down 或 move，或单次按住达到 30 秒，自动取消。用独立定时器检查，避免阻塞读 socket 时无法释放。定时回调先核对连接和手势 ID，防止旧定时器取消下一次按压。连接 EOF、写失败、服务停止和虚拟屏即将销毁时也取消所属手势。屏幕已失效时清理本地状态，不向新屏幕补发旧事件。

**重发。** 现有 Python 桥在通信失败时可能用相同请求 ID 重连重发。Android 端对仍在进行的同连接同手势重复 down 返回原成功状态，不再注入。保留最近 60 秒已结束的手势 ID，拒绝重新 down，返回 GESTURE_ENDED。新连接不接管旧连接手势。Python 接入时应关闭触摸动作的自动重发，丢失应答后断开连接，让代理清理，重新截图再决策。

## 5. 错误响应

```json
{"id":7,"ok":false,"code":"NO_ACTIVE_TOUCH","error":"No active touch on this display"}
```

保留 `error` 字符串供现有客户端记录。`code` 使用上表错误码，参数无效用 `INVALID_ARGUMENT`，虚拟屏不可用用 `DISPLAY_UNAVAILABLE`，底层注入失败用 `INJECT_FAILED`。校验失败不得注入。注入结果不确定时尝试取消本次手势，清理状态并返回失败。不要把请求已入队当作注入成功。

## 6. Python 接入约定

- 连接建立后先查 `ping`。无能力字段或缺少 `touch_v1` 时沿用连点并刷新截图。重连后重新探测。
- [后宅喂食](../../module/dorm/dorm.py) 在普通批量喂食超过 3 个时使用分离触摸。保留最后一个食物的精确计数流程继续使用现有逻辑。
- 在食物按钮内选一次坐标，发送 down。按住期间循环发同坐标 move、读取新截图、检查食物耗尽、信息栏或确认弹窗。无需每次重新选点。正常结束发 up，异常退出在 finally 中取消仍活动的手势。触摸期间不要插入其他点击。
- 松手后再截一帧，检查弹窗、库存和饱食度。中途出错时先确认手势已清理并重新识别，避免按旧数量重复投喂。

## 7. 联调验收

| 场景 | 通过条件 |
| --- | --- |
| 测试画布按下后连续截图 3 次，再松开 | 同一 TCP 连接能读完每帧，画布持续显示按下，事件序列仅一次 DOWN、一次 UP |
| 原地 move 后移动到另一坐标再 cancel | 触点保持连续，最终收到 CANCEL，画布恢复空闲 |
| 按住后断开连接或停止发送 move | 分别在断开被检测到时或 5 秒超时后释放，下一次新手势可用 |
| 按住时另一个连接请求点击或松手 | 返回对应错误，原触点不受影响 |
| 重发 down、释放后重放 down、坐标越界 | 不产生第二次按下，后两项分别返回 GESTURE_ENDED 和 INVALID_ARGUMENT |
| 旧代理没有 touch_v1 | 继续连点，点击后重新截图。模拟饱食度 21952/42000，使用 4 个 5000 食物后应读到 41952/42000，停止本轮投喂 |

Android 端可先独立完成前五项。交接时请附一份实际 ping 响应、一次按住期间截图的请求顺序和断连释放结果，无需提供游戏账号或截图像素。
