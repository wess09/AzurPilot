"""地图视图模块。定义 View 类继承 MapDetector，管理地图中所有网格的集合，
提供网格查询、遍历、舰队位置计算和滑动偏移等功能。"""

import collections
import time

from module.base.utils import *
from module.exception import MapDetectionError
from module.logger import logger
from module.map.map_grids import SelectedGrids
from module.map_detection.detector import MapDetector
from module.map_detection.grid import Grid
from module.map_detection.utils import *
from module.map_detection.utils_assets import *


class View(MapDetector):
    """地图局部视野类。

    管理当前屏幕视野中的所有网格对象，维护局部坐标系，
    计算视野中心、滑动基准步长及滑动位移预测。

    Attributes:
        grids (dict[tuple[int, int], Grid]): 以局部坐标为键的网格字典。
        shape (np.ndarray): 局部网格尺寸 (width, height)。
        center_loca (tuple[int, int]): 视野中心对应的网格局部坐标。
        center_offset (np.ndarray): 视野中心相对于网格中心的像素偏移。
        swipe_base (np.ndarray): 单个网格对应的横向与纵向像素步长。
        mode (str): 地图模式，'main' 或 'os'。
        grid_class (type): 网格实例化类，默认为 Grid。
    """
    grids: dict
    shape: np.ndarray
    center_loca: tuple
    center_offset: np.ndarray
    swipe_base: np.ndarray

    def __init__(self, config, mode='main', grid_class=Grid):
        """初始化地图局部视野对象。

        Args:
            config (AzurLaneConfig): 配置对象。
            mode (str, optional): 'main' 为普通碧蓝航线地图，'os' 为大世界。默认为 'main'。
            grid_class (type, optional): 网格类。默认为 Grid。
        """
        super().__init__(config)
        self.mode = mode
        self.grid_class = grid_class

    def __iter__(self):
        return iter(self.grids.values())

    def __getitem__(self, item):
        return self.grids[tuple(item)]

    def __contains__(self, item):
        return tuple(item) in self.grids

    def show(self):
        """在日志中打印当前局部视野网格的状态矩阵。"""
        for y in range(self.shape[1] + 1):
            text = ' '.join([self[(x, y)].str if (x, y) in self else '..' for x in range(self.shape[0] + 1)])
            logger.info(text)

    def _image_clear_ui(self, image):
        """应用 UI 蒙版清除遮挡区域。

        Args:
            image (np.ndarray): 原始输入图像。

        Returns:
            np.ndarray: 清除 UI 后的图像。
        """
        if self.mode == 'os':
            return cv2.copyTo(image, ASSETS.ui_mask_os_in_map)
        else:
            return cv2.copyTo(image, ASSETS.ui_mask_in_map)

    def load(self, image):
        """加载图像并构建局部视野网格系统。

        Args:
            image (np.ndarray): 截图图像。

        Raises:
            MapDetectionError: 未检测到网格或相机位于地图外时抛出。
        """
        # copyTo(..., mask) 已返回独立图像，无需提前复制整张截图。
        image = self._image_clear_ui(np.asarray(image))
        self.image = image
        super().load(image)

        # 创建局部视野地图
        grids = {}

        for loca, points in self.generate():
            if area_in_area(area1=corner2area(points), area2=self.config.DETECTING_AREA):
                grids[loca] = self.grid_class(location=loca, image=image, corner=points, config=self.config)

        # 处理网格偏移
        offset = list(grids.keys())
        if not len(offset):
            raise MapDetectionError('No map grids found')
        offset = np.min(offset, axis=0)
        if np.sum(np.abs(offset)) > 0:
            logger.attr_align('grids_offset', tuple(offset.tolist()))
            self.grids = {}
            for loca, grid in grids.items():
                x, y = np.subtract(loca, offset)
                grid.location = (x, y)
                self.grids[(x, y)] = grid
        else:
            self.grids = grids
        self.shape = np.max(list(self.grids.keys()), axis=0)

        # 查找局部视野中心
        for loca, grid in self.grids.items():
            offset = grid.screen2grid([self.config.SCREEN_CENTER])[0].astype(int)
            points = grid.grid2screen(np.add([[0.5, 0], [-0.5, 0], [0, 0.5], [0, -0.5]], offset))
            self.swipe_base = np.array([np.linalg.norm(points[0] - points[1]), np.linalg.norm(points[2] - points[3])])
            self.center_loca = tuple(np.add(loca, offset).tolist())
            logger.attr_align('center_loca', self.center_loca)
            if self.center_loca in self:
                self.center_offset = self.grids[self.center_loca].screen2grid([self.config.SCREEN_CENTER])[0]
            else:
                x = max(self.center_loca[0] - self.shape[0], 0) if self.center_loca[0] > 0 else self.center_loca[0]
                y = max(self.center_loca[1] - self.shape[1], 0) if self.center_loca[1] > 0 else self.center_loca[1]
                self.center_offset = offset - self.center_loca
                raise MapDetectionError(f'Camera outside map: offset=({x}, {y})')
            break

    def predict(self):
        """预测所有网格信息。"""
        start_time = time.time()
        for grid in self:
            grid.predict()
        logger.attr_align('predict', len(self.grids.keys()), front=float2str(time.time() - start_time) + 's')

    def update(self, image):
        """更新所有网格的图像。

        如果摄像机位置未变化，无需重新计算，仅更新图像即可。

        Args:
            image (np.ndarray): 新的屏幕截图。
        """
        image = self._image_clear_ui(image)
        self.image = image
        for grid in self:
            grid.reset()
            grid.image = image

    def select(self, **kwargs):
        """根据属性条件筛选网格。

        Args:
            **kwargs: 网格属性键值对。

        Returns:
            SelectedGrids: 满足条件的网格集合。
        """
        result = []
        for grid in self:
            flag = True
            for k, v in kwargs.items():
                if grid.__getattribute__(k) != v:
                    flag = False
            if flag:
                result.append(grid)

        return SelectedGrids(result)

    def predict_swipe(self, prev, with_current_fleet=True, with_sea_grids=True):
        """预测滑动偏移量。

        Args:
            prev (View): 滑动前的 View 实例。
            with_current_fleet (bool, optional): 是否使用当前舰队的绿色箭头进行预测。默认为 True。
            with_sea_grids (bool, optional): 是否使用所有海洋网格进行预测。注意此方法存在一定的错误率。默认为 True。

        Returns:
            tuple[int, int] | None: 偏移量 (x, y)。无法预测时返回 None。
        """
        start_time = time.time()
        offset = np.subtract(self.center_loca, prev.center_loca)

        if with_current_fleet:
            for grid in self:
                grid.is_fleet = grid.predict_fleet()
                grid.is_current_fleet = grid.predict_current_fleet()
            for grid in prev:
                grid.is_fleet = grid.predict_fleet()
                grid.is_current_fleet = grid.predict_current_fleet()

            # 如果能找到当前舰队，用它来预测滑动
            current_fleet = self.select(is_fleet=True, is_current_fleet=True)
            previous_fleet = prev.select(is_fleet=True, is_current_fleet=True)
            if len(current_fleet) == 1 and len(previous_fleet) == 1:
                diff = np.subtract(current_fleet[0].location, previous_fleet[0].location) - offset
                # print(current_fleet[0].location, previous_fleet[0].location, offset, diff)
                diff = tuple(diff.tolist())
                logger.info(f'[地图检测-视图] 地图滑动预测: {diff} ({float2str(time.time() - start_time) + "s"}'
                            f', 当前舰队匹配)')
                return diff

        if with_sea_grids:
            # 暴力搜索滑动偏移
            swipes = []
            for current_loca, current_piece in self.grids.items():
                for previous_loca, previous_piece in prev.grids.items():
                    if current_piece.is_similar_to(previous_piece):
                        diff = np.subtract(current_loca, previous_loca) - offset
                        swipes.append(tuple(diff.tolist()))
                        # print(current_loca, previous_loca, offset, diff)

            counter = collections.Counter(swipes)
            diff = counter.most_common()
            # print(diff)
            if len(diff) == 1 \
                    or len(diff) >= 2 and diff[0][1] > diff[1][1]:
                logger.info(f'[地图检测-视图] 地图滑动预测: {diff[0][0]} '
                            f'({float2str(time.time() - start_time) + "s"}, {diff[0][1]} 次匹配)')
                return diff[0][0]

        # 无法预测
        logger.info(f'[地图检测-视图] 地图滑动预测: 无 '
                    f'({float2str(time.time() - start_time) + "s"}, 无匹配)')
        return None
