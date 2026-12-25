"""独立仓库统计任务：只浏览材料并在完整扫描后提交快照。"""

from datetime import datetime
import sqlite3
import numpy as np

import module.config.server as server
from module.base.timer import Timer
from module.device.scroll_capture import scroll_capture_device
from module.exception import StorageStatisticsError
from module.logger import logger
from module.statistics.storage_snapshot import save_snapshot
from module.storage.assets import MATERIAL_STATISTICS_SCROLL
from module.storage.statistics_capture import capture_materials
from module.storage.statistics_recognition import (StorageCatalog, StorageRecognitionError,
    StorageTraversal, calibrate_scroll, detect_rows, is_purple, recognize_rows, verify_targets)
from module.storage.ui import StorageUI
from module.ui.page import page_main, page_storage
from module.ui.scroll import Scroll


class StorageStatistics(StorageUI):
    """连续扫描材料仓库；无法确认完整列表时保留旧快照。"""

    def _scroll_materials(self, start, end):
        """精确拖动列表；不支持拖拽的后端只滑动，避免设备层回退点击物品。"""
        if self.config.Emulator_ControlMethod in ('minitouch', 'MaaTouch', 'uiautomator2', 'scrcpy', 'nemu_ipc'):
            self.device.drag(start, end, point_random=(0, 0, 0, 0), shake=(0, 0),
                             shake_random=(0, 0, 0, 0), hold_duration=.3, name='StorageStatistics')
        else:
            self.device.swipe(start, end, duration=.3, name='StorageStatistics', distance_check=False)

    def _supports_continuous_capture(self, catalog):
        return catalog.full and self.device.serial != 'azurpilot_android' and not self.device.is_over_http

    def _scan_pass(self, catalog):
        if not self._supports_continuous_capture(catalog):
            return self._scan_paged(catalog)
        first, rows, single_screen = self._material_top()
        traversal = StorageTraversal()
        if single_screen:
            traversal.append(recognize_rows(first, catalog, rows=rows, target_only=True), at_bottom=True)
            return traversal
        pixels, rows = self._capture_materials(first, rows)
        for row in rows:
            self._check_scan_stop()
            recognize_rows(pixels, catalog, rows=[row], target_only=True)
        traversal.append(rows, at_bottom=True, row_start=0)
        return traversal

    def _check_scan_stop(self):
        event = self.config.stop_event
        if event is not None and event.is_set():
            self.config.task_stop()

    def _material_top(self):
        """确认重新进入仓库后的顶部网格已稳定。"""
        previous = None
        for image in self.loop(skip_first=False, timeout=15):
            self._check_scan_stop()
            if self.handle_info_bar() or not self._storage_in_material():
                previous = None
                continue
            try:
                rows = detect_rows(image, single_screen=True)
                single = True
            except StorageRecognitionError:
                try:
                    rows = detect_rows(image)
                except StorageRecognitionError:
                    previous = None
                    continue
                single = False
            if not 82 <= rows[0][0].area[1] <= 91:
                previous = None
                continue
            layout = (single, tuple(tuple((card.area, card.present) for card in row) for row in rows))
            if layout == previous:
                return image, rows, single
            previous = layout
        raise StorageRecognitionError('材料仓库未显示可扫描的卡片')

    def _capture_materials(self, first, rows):
        device = self.device
        with scroll_capture_device(device, '仓库') as (read_frame, touch):
            pixels, rows, last = capture_materials(first, rows, read_frame, touch, self._check_scan_stop)
        device.image = last
        if not self._storage_in_material():
            raise StorageRecognitionError('滑动结束时已不在仓库材料页面')
        return pixels, rows

    def _scan_paged(self, catalog):
        """标定滚动条后按三行定位；单格失败继续，页面或定位失效时退出。

        Pages:
            in: page_storage, material
            out: page_storage, material
        """
        scroll = Scroll(MATERIAL_STATISTICS_SCROLL, color=(247, 211, 66))
        traversal = StorageTraversal()
        phase = 'top'
        calibrated = False
        origin_rows = None
        origin_thumb = None
        origin_length = None
        origin_y = None
        pitch = scale = None
        goal_thumb = None
        goal_bottom = False
        attempts = 0
        layout = previous = None
        settle = Timer(1.5, count=2)
        stable = Timer(.8)
        action = Timer(2, count=2)
        timeout = Timer(30, count=2).start()
        last_error = '等待材料仓库稳定'
        regular_seen = False
        x = (scroll.area[0] + scroll.area[2]) // 2
        calibration_y = (541, 340)
        for image in self.loop(skip_first=False):
            action_ready = action.reached()
            if timeout.reached():
                raise StorageRecognitionError(last_error)
            if self.handle_info_bar() or not self._storage_in_material():
                if previous is not None:
                    raise StorageRecognitionError('同页核对期间材料页面变化')
                layout = previous = None
                continue
            mask = scroll.match_color(self)
            pixels = np.flatnonzero(mask)
            has_scroll = bool(len(pixels))
            if not has_scroll and (phase != 'top' or calibrated):
                last_error = '无法确认仓库滚动条位置'
                layout = previous = None
                continue
            # 圆角边缘会因像素相位少一行命中，滑块仍可用两端定位。
            if has_scroll and pixels[-1] - pixels[0] + 1 - len(pixels) > 1:
                if previous is not None:
                    raise StorageRecognitionError('同页核对期间滚动条被遮挡')
                last_error = '仓库滚动条被光点或遮挡干扰'
                layout = previous = None
                continue
            thumb = scroll.area[1] + float(np.mean(pixels)) if has_scroll else None
            if previous is not None and layout is not None and len(pixels) and len(layout[1]):
                if abs(float(np.mean(pixels)) - float(np.mean(layout[1]))) > 1.5:
                    raise StorageRecognitionError('同页核对期间滚动条位置变化')
            at_top = not has_scroll or pixels[0] <= 1
            # 滚动条滑块底部的圆角末端有两行像素偏暗，允许最多差 3 像素判定到底。
            at_bottom = not has_scroll or pixels[-1] >= scroll.total - 3
            single_page = at_top and at_bottom
            if phase == 'calibrate' and thumb <= origin_thumb:
                last_error = '仓库滚动条标定未确认向下移动'
                layout = None
                continue
            if phase == 'top' and not at_top or phase == 'position' and not (
                    at_bottom if goal_bottom else abs(thumb - goal_thumb) <= 1.5):
                layout = previous = None
                if action_ready:
                    if attempts >= 3:
                        raise StorageRecognitionError('滚动条未到达指定三行位置')
                    destination = scroll.area[1] - 50 if phase == 'top' else goal_thumb
                    self._scroll_materials((x, round(thumb)), (x, round(destination)))
                    attempts += 1
                    action.reset()
                    timeout.reset()
                    layout = previous = None
                continue
            try:
                rows = detect_rows(image, single_screen=single_page)
            except StorageRecognitionError as error:
                # 页面切换动画和点击反馈会短暂破坏方框轮廓；在统一超时内等待
                # 下一帧重新推导网格，不能把首帧未稳定的画面当成永久布局故障。
                last_error = str(error)
                layout = previous = None
                continue
            current_layout = (tuple(row[0].area[1] for row in rows), tuple(pixels))
            if current_layout != layout:
                # 拖拽松手后可能还有一个像素的取整变化，重新建立同页复核基准。
                layout, previous = current_layout, None
                settle.reset()
                continue
            if not settle.reached():
                continue
            if phase == 'top' and not calibrated and not single_page:
                if len(rows) < 2:
                    raise StorageRecognitionError('滚动条标定需要至少两行完整材料')
                origin_rows, origin_thumb, origin_y = rows, thumb, rows[0][0].area[1]
                origin_length = scroll.length
                if len(rows) == 2:
                    # 两行视口不能拖过一整行，否则标定前后没有共同的完整材料行。
                    half_row = round((rows[1][0].area[1] - rows[0][0].area[1]) / 2)
                    calibration_y = (541, 541 - half_row)
                # 滑块有最小长度，拖动它十几个像素在大仓库可能直接跨过多行。
                # 在列表内只拖约一行，保留完整重叠格来测量滑块响应。
                self._scroll_materials((1160, calibration_y[0]), (1160, calibration_y[1]))
                phase = 'calibrate'
                layout = previous = None
                action.reset()
                timeout.reset()
                continue
            if phase == 'calibrate':
                if abs(scroll.length - origin_length) > 2:
                    raise StorageRecognitionError('标定期间滚动条长度变化，无法确认材料行距')
                pitch, scale = calibrate_scroll(origin_rows, rows, thumb - origin_thumb,
                                                drag_distance=calibration_y[0] - calibration_y[1])
                logger.attr('仓库滚动标定', f'行距 {pitch:.0f}px，三行滑块距离 {3 * pitch / scale:.2f}px')
                calibrated = True
                phase = 'top'
                attempts = 0
                self._scroll_materials((x, round(thumb)), (x, scroll.area[1] - 50))
                layout = previous = None
                action.reset()
                timeout.reset()
                continue
            if len(rows) < 2 and not at_bottom:
                # 拖到列表内部时，下一行可能只露出一部分；两行完整材料已经
                # 足够按滚动距离确定行号，未完整露出的行留给下一次滚动读取。
                last_error = '材料页面未露出至少两行完整材料'
                layout = previous = None
                continue
            if single_page:
                row_start = 0
            else:
                if abs(scroll.length - origin_length) > 2:
                    raise StorageRecognitionError('滚动条长度变化，拒绝沿用旧标定距离')
                offset = (thumb - origin_thumb) * scale
                estimated = (offset + rows[0][0].area[1] - origin_y) / pitch
                row_start = int(round(estimated))
                # 游戏列表会按亚像素位置绘制，滑块中心和首行位置并非严格同步。
                # 相邻候选相差一整行，半行以内的误差仍能唯一确定行号。
                if abs(estimated - row_start) > .35:
                    raise StorageRecognitionError(
                        f'滚动距离与材料行位置不一致：估计第 {estimated:.3f} 行，'
                        f'最近完整行 {row_start}')
                if not at_bottom and row_start != len(traversal.rows):
                    raise StorageRecognitionError(
                        f'三行定位未到达下一组完整材料：定位第 {row_start} 行，'
                        f'已读 {len(traversal.rows)} 行')
            partial = [i for i, row in enumerate(rows) if any(not card.present for card in row)]
            if partial and (partial != [len(rows) - 1] or not at_bottom):
                raise StorageRecognitionError('只有确认到底后的末行才允许空格')
            # Lua 材料排序为 order 降序、rarity 降序、id 升序；目录目标均为 order=0。
            # 前面的活动紫色礼物不可作终点，已读普通目标后的整页紫色才确认金/彩区结束。
            if not catalog.full and regular_seen and all(is_purple(card.image) for row in rows for card in row if card.present):
                logger.info('仓库金/彩材料区域已完整读取，整页紫色物品不再识别')
                return traversal
            if previous is None:
                stable.reset()
                previous = recognize_rows(image, catalog, rows=rows, target_only=True)
                continue
            if not stable.reached():
                continue
            rows = verify_targets(rows, previous, catalog)
            traversal.append(rows, at_bottom=at_bottom, row_start=row_start)
            if row_start > 0 and not at_bottom:
                # 滑块中心取整会影响短距离标定；用已确认的三行位移累计消除量化误差。
                scale = (row_start * pitch + origin_y - rows[0][0].area[1]) / (thumb - origin_thumb)
            self.device.click_record_clear()
            regular_seen = regular_seen or any(card.identifier for row in rows for card in row)
            logger.attr('仓库扫描', f'第 {traversal.pages} 页，累计 {len(traversal.rows)} 行')
            if at_bottom:
                return traversal
            goal_thumb = origin_thumb + len(traversal.rows) * pitch / scale
            goal_bottom = goal_thumb >= scroll.area[3] - scroll.length / 2 - 1
            if goal_bottom:
                goal_thumb = scroll.area[3] + 50
            phase = 'position'
            attempts = 0
            layout = previous = None
            last_error = '等待下一组三行材料稳定'
            action.clear()
            timeout.reset()
        raise StorageRecognitionError('仓库扫描中断')

    def run(self):
        """单遍扫描完成后原子更新；单格错误存为未知，不中断其他物品。

        Pages:
            in: 任意可导航页面
            out: page_storage, material
        """
        logger.hr('仓库统计', level=1)
        started_at = datetime.now().isoformat(sep=' ', timespec='seconds')
        try:
            interval_days = self.config.StorageStatistics_RunIntervalDays
            if type(interval_days) is not int or not 1 <= interval_days <= 3650:
                raise StorageRecognitionError('仓库统计运行间隔必须为 1–3650 的整数天数')
            catalog = StorageCatalog()
            if server.server not in catalog.servers:
                raise StorageRecognitionError('当前仓库模板仅经国服、日服截图验证，尚不支持此服务器')
            if self._supports_continuous_capture(catalog):
                self.device.screenshot()
                if self.ui_page_appear(page_storage):
                    self.ui_ensure(page_main)
            self.ui_goto_storage()
            # ui_goto_storage 的末帧只证明已到仓库页；这里重新截图再判断材料栏，
            # 避免默认停留在装备页或切换动画时把旧画面误判为材料页。
            self._storage_enter_material(skip_first_screenshot=False)
            scan = self._scan_pass(catalog)
            cards = [card for row in scan.rows for card in row if card.present]
            logger.attr('仓库识别', f'共 {len(cards)} 个材料格，成功读取 {sum(card.amount is not None for card in cards)} 格数量')
            items = catalog.snapshot_items(scan.rows)
            save_snapshot(self.config.config_name, server.server, items,
                          started_at=started_at, pages=scan.pages, catalog_version=catalog.version)
            from module.statistics.resource_flow import observe, session_for
            if session_for(self.config) is not None:
                for item in items:
                    if item['id'] in catalog.tracked_ids and item['amount'] is not None:
                        observe(self.config, item['id'], item['amount'])
        except (ValueError, sqlite3.Error, OSError) as error:
            self.config.task_delay(success=False)
            raise StorageStatisticsError(f'仓库统计未更新，保留上次完整快照：{error}') from error
        logger.info('仓库统计单遍扫描并保存成功')
        self.config.task_delay(minute=interval_days * 1440)
