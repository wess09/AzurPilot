# 仓库统计识别资源

`catalog.json` 按材料卡面列出统计分组。每组用 `warehouse_template` 引用一个 `TEMPLATE_` 资源，并用 `item_ids` 记录共享卡面的物品。身份匹配只取卡面图案，统计按卡面组累计数量。采集时排除示例道具。

初始 25 种统计物品保留原有标识，供历史快照和资源收支使用。`templates` 记录这些物品使用过的奖励图案和仓库变体。`reference` 记录历史离线核对位置，运行时按当前截图定位卡框。

`GearDesignPlanTorpedoT5_warehouse.png` 是鱼雷研发图纸 UR 型的仓库原生采样变体，来自 `tests/fixtures/storage_statistics/live_rainbow_plan_phase.png` 第一行第一格的完整 128×128 图标。原有奖励模板在该帧只有 0.899，相同物品的有限采样偏移仍未达到 0.90；新增真实模板后沿用最高分、次优差距和稀有度门槛，不降低置信度。匹配仅裁取图标主体，右下角数量不参与身份模板；数量继续从当前帧严格读取。

`amount_digits.png` 是仓库数量字体的 24×24 字形图集，每列对应 0–9，每行保留一种原始字形变体。数量保留原始分辨率，另核对末位位置、字高、基线和间距，残缺首位或连通图标不作为噪声删除。字形不确定时拒绝提交，不回退猜数或记零。

`partial_rows.png` 保留上下半行的真实截图，完整行的心智单元为 32791、心智单元II 为 1204。这两个已核对数量补充了原生数字边缘变体，匹配误差与次优差距门槛保持不变；截断行仍交给滚动后再读，不从残缺数字训练模板。

离线截图与期望值位于 `tests/fixtures/storage_statistics/`。在仓库根目录执行：

```powershell
uv run python -m unittest tests.test_storage_statistics
```

当前资源经过国服与日服截图验证（`servers: ['cn', 'jp']`）。日服仓库素材页复用同一套卡片/字形模板，离线验证 `tests/fixtures/storage_statistics/jp_material_page.png`（7 列 3 行）：网格、卡片身份与右下角数量全部读出，只有 2 个物品不在目录中（`identify` 返回 `None`，不计入统计）。日服截图中卡片彩色高光/光斑比国服更多，`_amount_parts` 会跳过横向重叠或宽过两位粘连数字的亮块，避免把图标亮边误当数字。其他服务器在进入仓库前报错并保留旧快照。
