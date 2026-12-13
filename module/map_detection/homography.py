"""单应性变换模块。通过特征点匹配计算截图与地图模板之间的单应性矩阵，
用于确定截图在地图中的位置和视角变换。"""

import time

import numpy as np
from PIL import ImageDraw, ImageOps

from module.base.utils import *
from module.config.config import AzurLaneConfig
from module.exception import MapDetectionError
from module.logger import logger
from module.map_detection.perspective import Perspective
from module.map_detection.utils import *
from module.map_detection.utils_assets import *


class Homography:
    """单应性变换检测器。

    通过透视变换和特征匹配计算截图与地图网格之间的单应性映射，
    用于快速精准确定截图在地图中的相对位置与视角变换。

    Attributes:
        image (np.ndarray): 输入的地图图像。
        config (AzurLaneConfig): 配置对象。
        left_edge (int | bool): 左边缘坐标或布尔标记。
        right_edge (int | bool): 右边缘坐标或布尔标记。
        lower_edge (int | bool): 下边缘坐标或布尔标记。
        upper_edge (int | bool): 上边缘坐标或布尔标记。
        homo_storage (tuple): 单应性变换的存储格式数据。
        homo_data (np.ndarray): 单应性变换矩阵。
        homo_invt (np.ndarray): 单应性逆变换矩阵。
        homo_size (tuple): 变换后的输出尺寸。
        homo_loca (np.ndarray): 单应性对齐位置坐标。
        homo_loaded (bool): 是否已加载单应性数据。
        map_inner (np.ndarray): 内部区域坐标。
        _map_edge_count (tuple): 检测到的垂直和水平边缘线计数。
    """

    image: np.ndarray
    config: AzurLaneConfig
    # 四条边缘线，bool 类型或具有 __bool__ 属性
    left_edge: int
    right_edge: int
    lower_edge: int
    upper_edge: int

    homo_storage: tuple
    homo_data: np.ndarray
    homo_invt: np.ndarray
    homo_size: tuple
    homo_loca: np.ndarray
    homo_loaded: bool

    map_inner: np.ndarray
    _map_edge_count: tuple

    def __init__(self, config):
        """初始化单应性变换检测器。

        Args:
            config (AzurLaneConfig): 配置对象。
        """
        self.config = config
        self.homo_loaded = False
        self._last_os_detection = None
        self._os_anchors = None
        self._os_tracked_frames = 0
        self._os_block_match = None
        self._tile_log = None

    @cached_property
    def ui_mask_homo_stroke(self):
        """获取经单应性变换并腐蚀后的 UI 蒙版轮廓。"""
        if self.config.Scheduler_Command.startswith('Opsi'):
            mask = ASSETS.ui_mask_os
        else:
            mask = ASSETS.ui_mask
        image = cv2.warpPerspective(mask, self.homo_data, self.homo_size)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
        image = cv2.erode(image, kernel).astype('uint8')
        # 移除边缘，透视变换可能产生锯齿
        pad = 2
        image[:pad, :] = 0
        image[-pad:, :] = 0
        image[:, :pad] = 0
        image[:, -pad:] = 0
        return image

    def load(self, image):
        """加载图像并执行检测。

        Args:
            image (np.ndarray): 截图图像，形状 (720, 1280, 3)。
        """
        if not self.homo_loaded:
            self.load_homography(storage=self.config.HOMO_STORAGE, image=image)

        self.detect(image)

    def load_homography(self, storage=None, perspective=None, image=None, file=None):
        """从多种数据源加载单应性变换参数。

        Args:
            storage (tuple): 存储格式 ((x, y), [左上, 右上, 左下, 右下])。
            perspective (Perspective): 透视检测器实例。
            image (np.ndarray): 截图图像。
            file (str): 图像文件路径。
        """
        if storage is not None:
            self.find_homography(*storage)
        elif perspective is not None:
            hori = perspective.horizontal[0].add(perspective.horizontal[-1])
            vert = perspective.vertical[0].add(perspective.vertical[-1])
            src_pts = hori.cross(vert).points
            x = len(perspective.vertical) - 1
            y = len(perspective.horizontal) - 1
            self.find_homography(size=(x, y), src_pts=src_pts)
        elif image is not None:
            perspective_ = Perspective(self.config)
            perspective_.load(image)
            self.load_homography(perspective=perspective_)
        elif file is not None:
            image_ = load_image(file)
            perspective_ = Perspective(self.config)
            perspective_.load(image_)
            self.load_homography(perspective=perspective_)
        else:
            raise MapDetectionError('No data feed to load_homography, please input at least one.')

    def find_homography(self, size, src_pts, overflow=True):
        """计算单应性变换矩阵。

        Args:
            size (tuple): 网格尺寸 (x, y)。
            src_pts (list[tuple]): 源角点 [左上, 右上, 左下, 右下]。
            overflow (bool): True 获取完整变换图像，False 仅获取有效区域。
        """
        self.homo_storage = (size, [(x, y) for x, y in np.round(src_pts, 3)])
        logger.attr('单应存储', self.homo_storage)

        # 生成透视变换数据
        src_pts = np.array(src_pts) - self.config.DETECTING_AREA[:2]
        dst_pts = src_pts[0] + area2corner((0, 0, *np.multiply(size, self.config.HOMO_TILE)))
        homo = cv2.getPerspectiveTransform(src_pts.astype(np.float32), dst_pts.astype(np.float32))

        # 重新生成以将图像对齐到左上角
        area = area2corner(self.config.DETECTING_AREA) - self.config.DETECTING_AREA[:2]
        transformed = perspective_transform(area, data=homo)
        if overflow:
            transformed -= np.min(transformed, axis=0)
            size = np.ceil(np.max(transformed, axis=0)).astype(int)
        else:
            x0, y0, x1, y1, x2, y2, x3, y3 = transformed.flatten()
            inner = np.array((max(x0, x2), max(y0, y1), min(x1, x3), min(y2, y3)))
            transformed -= inner[:2]
            size = np.ceil(inner[2:] - inner[:2]).astype(int)
        homo = cv2.getPerspectiveTransform(area.astype(np.float32), transformed.astype(np.float32))

        self.homo_data = homo
        self.homo_invt = cv2.invert(homo)[1]
        self.homo_size = tuple(size.tolist())
        self.homo_loaded = True

    def _os_detection_key(self, gray):
        """保存检测参数和灰度快照。截图缓冲区可能被原地改写。"""
        c = self.config
        return (
            gray.shape, gray.tobytes(), self.homo_data.tobytes(), self.homo_size,
            c.DETECTING_AREA, c.HOMO_TILE, c.HOMO_CANNY_THRESHOLD, c.HOMO_CENTER_OFFSET,
            tuple(map(tuple, c.HOMO_CORNER_OFFSET_LIST)), c.HOMO_RECTANGLE_THRESHOLD,
            c.HOMO_EDGE_DETECT, c.HOMO_EDGE_COLOR_RANGE, c.HOMO_EDGE_HOUGHLINES_THRESHOLD,
            lower_template_match_similarity(c.HOMO_CENTER_GOOD_THRESHOLD),
            lower_template_match_similarity(c.HOMO_CENTER_THRESHOLD),
            lower_template_match_similarity(c.HOMO_CORNER_THRESHOLD),
            ASSETS.tile_center_image.tobytes(), tuple(t.tobytes() for t in ASSETS.tile_corner_image_list),
        )

    def _os_camera_stationary(self, image, key, cached):
        """用上次完整定位的瓦片确认相机静止，只复用几何信息，不复用格子内容。"""
        if self._os_anchors is None or self._os_tracked_frames >= 5:
            return False
        previous = cached[0]
        if previous[0] != key[0] or previous[2:] != key[2:]:
            return False
        source = np.frombuffer(previous[1], dtype=np.uint8).reshape(image.shape)
        diff = cv2.absdiff(image, source)
        if cv2.countNonZero(diff) > image.size * 0.16:
            return False

        # 透视还原到原图后，定位点及分散在视野中的多个瓦片必须逐像素相同。
        # 始终与完整检测帧比较，不逐帧更新参考图，以免累积漂移。
        points, rectangles = self._os_anchors
        unchanged = []
        for point, (x1, y1, x2, y2) in zip(points, rectangles):
            if cv2.countNonZero(diff[y1:y2, x1:x2]) == 0:
                unchanged.append(point)
            elif np.array_equal(point, cached[2]):
                return False
        if len(unchanged) < max(6, len(points) * 0.6):
            return False
        hull = cv2.convexHull(np.asarray(unchanged, dtype=np.float32))
        return cv2.contourArea(hull) >= 8 * np.prod(self.config.HOMO_TILE)

    def detect(self, image):
        """对截图执行单应性变换检测。

        Args:
            image (np.ndarray): 截图图像。

        Returns:
            bool: 是否检测成功。
        """
        start_time = time.time()
        self.image = image

        # 图像初始化
        image = rgb2gray(crop(image, self.config.DETECTING_AREA, copy=False))
        key = None
        if self.config.Scheduler_Command.startswith('Opsi'):
            key = self._os_detection_key(image)
            cached = self._last_os_detection
            if cached is not None and (cached[0] == key or self._os_camera_stationary(image, key, cached)):
                if cached[0] != key:
                    self._os_tracked_frames += 1
                (_, location, inner, self._map_edge_count, self.lower_edge, self.upper_edge,
                 self.left_edge, self.right_edge) = cached
                self.homo_loca, self.map_inner = location.copy(), inner.copy()
                logger.info('[地图-单应性] %.3fs  镜头静止  单应位置: %s' % (
                    time.time() - start_time, point2str(*self.homo_loca, length=3)))
                return
        self._last_os_detection = None
        self._os_anchors = None
        self._os_tracked_frames = 0

        self._tile_log = [] if key is not None else None
        # 透视变换
        image_trans = cv2.warpPerspective(image, self.homo_data, self.homo_size)

        # 边缘检测
        image_edge = cv2.Canny(image_trans, *self.config.HOMO_CANNY_THRESHOLD)
        cv2.bitwise_and(image_edge, self.ui_mask_homo_stroke, dst=image_edge)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        cv2.morphologyEx(image_edge, cv2.MORPH_CLOSE, kernel, dst=image_edge)
        # Image.fromarray(image_edge, mode='L').show()

        # 查找空闲瓦片
        if self.search_tile_center(image_edge, threshold_good=self.config.HOMO_CENTER_GOOD_THRESHOLD,
                                   threshold=self.config.HOMO_CENTER_THRESHOLD):
            pass
        elif self.search_tile_corner(image_edge, threshold=self.config.HOMO_CORNER_THRESHOLD):
            pass
        elif self.search_tile_rectangle(image_edge, threshold=self.config.HOMO_RECTANGLE_THRESHOLD):
            pass
        else:
            if self._tile_log:
                logger.info('[地图-单应性] ' + '  '.join(self._tile_log))
                self._tile_log = None
            raise MapDetectionError('Failed to find a free tile')

        self.homo_loca %= self.config.HOMO_TILE

        # 检测地图边缘
        self.lower_edge, self.upper_edge, self.left_edge, self.right_edge = False, False, False, False
        self._map_edge_count = (0, 0)
        if self.config.HOMO_EDGE_DETECT:
            # image_edge = cv2.bitwise_and(cv2.dilate(image_edge, kernel),
            #                              cv2.inRange(image_trans, *self.config.HOMO_EDGE_COLOR_RANGE))
            # image_edge = cv2.bitwise_and(image_edge, self.ui_mask_homo_stroke)
            cv2.dilate(image_edge, kernel, dst=image_edge)
            cv2.inRange(image_trans, *self.config.HOMO_EDGE_COLOR_RANGE, dst=image_trans)
            cv2.bitwise_and(image_edge, image_trans, dst=image_edge)
            cv2.bitwise_and(image_edge, self.ui_mask_homo_stroke, dst=image_edge)
            self.detect_edges(image_edge, hough_th=self.config.HOMO_EDGE_HOUGHLINES_THRESHOLD)

        if key is not None:
            self._last_os_detection = (
                key, self.homo_loca.copy(), self.map_inner.copy(), self._map_edge_count,
                self.lower_edge, self.upper_edge, self.left_edge, self.right_edge,
            )

        # 日志输出
        time_cost = round(time.time() - start_time, 3)
        summary = '[地图-单应性] %ss  %s   边缘线: %s 水平, %s 垂直' % (
            float2str(time_cost), '_' if self.lower_edge else ' ',
            self._map_edge_count[1], self._map_edge_count[0])
        position = '边缘: %s%s%s   单应位置: %s' % (
            '/' if self.left_edge else ' ', '_' if self.upper_edge else ' ', '\\' if self.right_edge else ' ',
            point2str(*self.homo_loca, length=3))
        if self._tile_log is not None:
            logger.info('  '.join((summary, position, *self._tile_log)))
            self._tile_log = None
        else:
            logger.info(summary)
            logger.info('[地图-单应性] ' + position)

    def _log_tile(self, name, value):
        # 大世界连续扫描时，每帧只格式化、发送一条日志。
        if self._tile_log is None:
            logger.attr_align(name, value)
        else:
            self._tile_log.append(f'{name}: {value}')

    @staticmethod
    def _tile_minimum(image, size, points, threshold):
        """按窗口内纯白点数，求二值模板达到阈值至少需要覆盖的非零点数。"""
        white = cv2.threshold(image, 254, 1, cv2.THRESH_BINARY)[1]
        counts = cv2.boxFilter(white, -1, (size, size), normalize=False)
        start = size // 2
        counts = counts[start:image.shape[0] - size + start + 1, start:image.shape[1] - size + start + 1]
        # 模板 m 个亮点中仅 k 个非零，窗口有 n 个纯白点。最优情况是 k 点全白，
        # 其余只保留不得不放在模板外的白点。正相关上限为 k / sqrt(m * max(k, n))。
        # 饱和到 255 的计数已远超可匹配范围。留出浮点误差，临界分数再走全图。
        limit = threshold - 1e-4
        required = np.ceil(np.maximum(points * limit ** 2, limit * np.sqrt(points * np.arange(256))))
        required[required > points] = 255
        return cv2.LUT(counts, required.astype(np.uint8))

    @staticmethod
    def _tile_candidates(image, template, mask, threshold):
        """按行优先顺序计算候选窗口的归一化相关系数，None 表示回退全图匹配。"""
        count = cv2.countNonZero(mask)
        if count == 0:
            return np.empty((0, 2), dtype=int), np.empty(0)
        if count * template.size > 2_000_000:
            return None
        xy = cv2.findNonZero(mask).reshape(-1, 2)
        windows = np.lib.stride_tricks.sliding_window_view(image, template.shape)
        patches = windows[xy[:, 1], xy[:, 0]].astype(np.float32)
        patches -= patches.mean(axis=(1, 2), keepdims=True)
        points = cv2.countNonZero(template)
        norm = np.sqrt(np.einsum('ijk,ijk->i', patches, patches) * (points * (1 - points / template.size)))
        scores = patches[:, template != 0].sum(axis=1) / np.maximum(norm, 1e-6)
        if np.any(np.abs(scores - threshold) < 1e-4):
            return None
        keep = scores > threshold
        return xy[keep], scores[keep]

    def _os_resolve_ties(self, image, template, tied, threshold_good):
        """按全图匹配的分块边界复算同分点，保留 OpenCV 的舍入和取点顺序。"""
        if self._os_block_match is False or image.shape != (1282, 1845) or len(tied) > 8:
            return None

        # 当前 OpenCV 对 46×46 模板使用 256×256 DFT，每块输出 211×211。
        # 分块是内部实现，首次遇到并列时逐块与全图结果比对，不一致则停用。
        reference = None
        if self._os_block_match is None:
            reference = cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED)
        scores = []
        blocks = {}
        for x, y in tied:
            left, top = int(x) // 211 * 211, int(y) // 211 * 211
            # 末块不足 256 像素时带上前一块，避免 OpenCV 缩小 DFT 尺寸。
            x0 = left - 211 if left + 256 > image.shape[1] else left
            y0 = top - 211 if top + 256 > image.shape[0] else top
            key = (left, top)
            if key not in blocks:
                area = image[y0:top + 256, x0:left + 256]
                block = cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED)
                if reference is not None and not np.array_equal(block, reference[y0:top + 211, x0:left + 211]):
                    self._os_block_match = False
                blocks[key] = block
            scores.append(blocks[key][y - y0, x - x0])

        if reference is not None:
            _, peak, _, point = cv2.minMaxLoc(reference)
            self._os_block_match = self._os_block_match is not False and tuple(tied[np.argmax(scores)]) == point
            if peak <= threshold_good:
                return None
            return np.array([point]), np.array([peak])
        if max(scores) <= threshold_good:
            return None
        return tied, np.asarray(scores)

    def _os_tile_center(self, image, template, threshold, threshold_good):
        if not 0.75 <= threshold <= threshold_good <= 1 or template.shape != (46, 46) or min(image.shape) < 46:
            return None
        corners = np.zeros_like(template)
        corners[:3, :3] = corners[:3, -3:] = corners[-3:, :3] = corners[-3:, -3:] = 255
        if cv2.countNonZero(template) != 32 or np.count_nonzero((template == 255) & (corners != 0)) != 32:
            return None

        # 四个 3×3 的外接框只会多计，不会漏掉模板亮点。
        minimum = self._tile_minimum(image, 46, 32, threshold)
        occupied = cv2.threshold(image, 0, 1, cv2.THRESH_BINARY)[1]
        counts = cv2.boxFilter(occupied, -1, (3, 3), normalize=False)
        top = cv2.add(counts[1:-44, 1:-44], counts[1:-44, 44:-1])
        bottom = cv2.add(counts[44:-1, 1:-44], counts[44:-1, 44:-1])
        cv2.add(top, bottom, dst=top)
        hits = self._tile_candidates(image, template, cv2.compare(top, minimum, cv2.CMP_GE), threshold)
        if hits is None:
            return None
        xy, scores = hits
        if not len(scores):
            return hits
        peak = scores.max()
        # 同分时，周围海面动画会影响分块计算的舍入，必须每帧重新选点。
        if abs(peak - threshold_good) < 1e-4:
            return None
        if peak > threshold_good:
            tied = xy[scores >= peak - 1e-4]
            if len(tied) > 1:
                return self._os_resolve_ties(image, template, tied, threshold_good)
        if peak > max(0.9, threshold_good) and self._tile_log is not None:
            points = xy[scores >= 0.85]
            if len(points) >= 6:
                # 在原始检测区保留额外边距，覆盖插值、边缘检测和闭运算的邻域。
                corners = points[:, None, :] + np.array([[-8, -8], [54, -8], [-8, 54], [54, 54]])
                src = perspective_transform(corners.reshape(-1, 2), self.homo_invt).reshape(-1, 4, 2)
                lo = np.floor(src.min(axis=1)).astype(int)
                hi = np.ceil(src.max(axis=1)).astype(int) + 1
                bounds = np.subtract(self.config.DETECTING_AREA[2:], self.config.DETECTING_AREA[:2])
                if np.all(lo >= 0) and np.all(hi <= bounds):
                    self._os_anchors = points, np.column_stack((lo, hi)).tolist()
        return hits

    def _os_tile_corners(self, image, threshold):
        templates = ASSETS.tile_corner_image_list
        if not 0.75 <= threshold <= 1 or min(image.shape) < 19:
            return None
        if any(t.shape != (19, 19) or cv2.countNonZero(t) != 36 or np.count_nonzero(t == 255) != 36
               or cv2.boundingRect(t)[2:] != (7, 8) for t in templates):
            return None
        # 四个朝向共用窗口统计，只移动 7×8 外接框。
        minimum = self._tile_minimum(image, 19, 36, threshold)
        occupied = cv2.threshold(image, 0, 1, cv2.THRESH_BINARY)[1]
        counts = cv2.boxFilter(occupied, -1, (7, 8), normalize=False)
        locations = []
        similarity = 0.
        for template, offset in zip(templates, self.config.HOMO_CORNER_OFFSET_LIST):
            x, y, _, _ = cv2.boundingRect(template)
            region = counts[y + 4:y + 4 + minimum.shape[0], x + 3:x + 3 + minimum.shape[1]]
            hits = self._tile_candidates(image, template, cv2.compare(region, minimum, cv2.CMP_GE), threshold)
            if hits is None:
                return None
            xy, scores = hits
            if len(scores):
                similarity = max(similarity, float(scores.max()))
                locations.append(xy - offset)
        return similarity, np.concatenate(locations) if locations else np.empty((0, 2), dtype=int)

    def search_tile_center(self, image, threshold_good=0.9, threshold=0.8, encourage=1.0):
        """搜索空闲瓦片的中心位置。
        注意: 这是主要方法。
        `len(res[res > 0.8])` 比 `np.sum(res > 0.8)` 快 3 倍。

        Args:
            image (np.ndarray): 灰度图像。
            threshold_good (float): 良好匹配阈值。
            threshold (float): 匹配阈值。
            encourage (int, float): 拟合鼓励值。

        Returns:
            bool: 是否搜索成功。
        """
        threshold_good = lower_template_match_similarity(threshold_good)
        threshold = lower_template_match_similarity(threshold)
        hits = None
        if self.config.Scheduler_Command.startswith('Opsi'):
            hits = self._os_tile_center(image, ASSETS.tile_center_image, threshold, threshold_good)
        if hits is None:
            result = cv2.matchTemplate(image, ASSETS.tile_center_image, cv2.TM_CCOEFF_NORMED)
            _, similarity, _, loca = cv2.minMaxLoc(result)
        else:
            location, scores = hits
            if not len(scores):
                self._log_tile('瓦片中心', f'<{float2str(threshold)} (bad match)')
                return False
            best = scores.argmax()
            similarity, loca = float(scores[best]), tuple(map(int, location[best]))
        if similarity > threshold_good:
            self.homo_loca = np.array(loca) - self.config.HOMO_CENTER_OFFSET
            self.map_inner = np.array(loca)
            message = 'good match'
        elif similarity > threshold:
            if hits is None:
                location = np.argwhere(result > threshold)[:, ::-1]
            self.homo_loca = fit_points(
                location, mod=self.config.HOMO_TILE, encourage=encourage) - self.config.HOMO_CENTER_OFFSET
            self.map_inner = get_map_inner(location)
            message = f'{len(location)} matches'
        else:
            message = 'bad match'

        # print(self.homo_loca % self.config.HOMO_TILE)
        self._log_tile('瓦片中心', f'{float2str(similarity)} ({message})')
        return message != 'bad match'

    def search_tile_corner(self, image, threshold=0.8, encourage=1.0):
        """搜索空闲瓦片的角点位置。
        这是备用方法，几乎不需要使用。
        注意: 此方法有 0.5 ~ 1.0 像素的误差。

        Args:
            image (np.ndarray): 灰度图像。
            threshold (float): 匹配阈值。
            encourage (int, float): 拟合鼓励值。

        Returns:
            bool: 是否搜索成功。
        """
        threshold = lower_template_match_similarity(threshold)
        hits = None
        if self.config.Scheduler_Command.startswith('Opsi'):
            hits = self._os_tile_corners(image, threshold)
        if hits is not None:
            similarity, location = hits
            if not len(location):
                self._log_tile('瓦片角点', f'<{float2str(threshold)} (bad match)')
                return False
        else:
            similarity = 0
            location = np.array([])
            for index in range(4):
                template = ASSETS.tile_corner_image_list[index]
                result = cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED)
                similarity = max(similarity, np.max(result))
                loca = np.argwhere(result > threshold)[:, ::-1] - self.config.HOMO_CORNER_OFFSET_LIST[index]
                location = np.append(location, loca, axis=0) if len(location) else loca

        if similarity > threshold:
            self.homo_loca = fit_points(
                location, mod=self.config.HOMO_TILE, encourage=encourage) - self.config.HOMO_CENTER_OFFSET
            self.map_inner = get_map_inner(location)
            message = f'{len(location)} matches'
        else:
            message = 'bad match'

        # print(self.homo_loca % self.config.HOMO_TILE)
        self._log_tile('瓦片角点', f'{float2str(similarity)} ({message})')
        return message != 'bad match'

    def search_tile_rectangle(self, image, threshold=10, encourage=5.1, close_kernel=(5, 10, 15, 20, 25)):
        """搜索空闲瓦片的矩形位置。
        这是备用方法的备用方法，几乎完全不需要使用。
        注意: 此方法可能有约 2 像素的误差。

        Args:
            image (np.ndarray): 灰度图像。
            threshold (int): 矩形数量阈值。
            encourage (int, float): 拟合鼓励值。
            close_kernel (tuple[int]): 形态学闭运算使用的核大小。

        Returns:
            bool: 是否搜索成功。
        """
        location = np.array([])
        for kernel in close_kernel:
            # 重新创建闭运算图像
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel, kernel))
            image_closed = cv2.morphologyEx(image, cv2.MORPH_CLOSE, kernel)
            # 查找矩形
            contours, _ = cv2.findContours(image_closed, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
            rectangle = np.array([cv2.boundingRect(cv2.convexHull(cont).astype(np.float32)) for cont in contours])

            try:
                # 筛选出正确的矩形
                rectangle = rectangle[(rectangle[:, 2] > 100) & (rectangle[:, 3] > 100)]
                shape = rectangle[:, 2:]
                diff = np.abs(shape - np.round(shape / self.config.HOMO_TILE) * self.config.HOMO_TILE)
                rectangle = rectangle[np.all(diff < encourage, axis=1)]
                location = np.append(location, rectangle[:, :2], axis=0) if len(location) else rectangle[:, :2]
            except IndexError:
                location = []

        if len(location) > threshold:
            self.homo_loca = fit_points(location, mod=self.config.HOMO_TILE, encourage=encourage)
            self.map_inner = get_map_inner(location)
            message = 'good match'
        else:
            message = 'bad match'

        # print(self.homo_loca % self.config.HOMO_TILE)
        self._log_tile('瓦片矩形', f'{len(location)} 个矩形 ({message})')
        return message != 'bad match'

    def detect_edges(self, image, hough_th=120, theta_th=0.005, edge_th=9):
        """检测地图边缘。

        Args:
            image (np.ndarray): 灰度图像。
            hough_th (int): cv2.HoughLines 阈值。
            theta_th (float): 线段角度阈值，单位为度。
            edge_th (int): 边缘阈值，单位为像素。
        """
        if self.config.Scheduler_Command.startswith('Opsi') and 0 < theta_th < 1:
            # 两个方向共享稀疏边缘点。保留相邻角度用于霍夫累加器的局部极大值判断。
            points = cv2.findNonZero(image)
            groups = []
            if points is not None and len(points) > hough_th:
                points = points.reshape(-1, 1, 2)
                radius = sum(image.shape)
                for start, stop in ((0, 2), (89, 92)):
                    found = cv2.HoughLinesPointSet(
                        points, 6 * radius, hough_th, -radius, radius, 1,
                        np.deg2rad(start), np.deg2rad(stop), np.pi / 180)
                    if found is not None:
                        # PointSet 每项为 votes, rho, theta。
                        groups.append(found.reshape(-1, 3)[:, 1:].astype(np.float32).reshape(-1, 1, 2))
            lines = np.concatenate(groups) if groups else None
        else:
            lines = cv2.HoughLines(image, 1, np.pi / 180, hough_th)
        if lines is None:
            self.lower_edge, self.upper_edge = separate_edges([], inner=self.map_inner[1])
            self.left_edge, self.right_edge = separate_edges([], inner=self.map_inner[0])
            self._map_edge_count = (0, 0)
            return None

        lines = lines[:, 0, :]
        rho, theta = lines[:, 0], lines[:, 1]
        area = self.config.DETECTING_AREA
        area = area2corner([0, 0, *np.subtract(area[2:], area[:2])])
        area = np.mean(area.reshape((2, 2, 2)), axis=0)
        area = perspective_transform(area, self.homo_data)
        mid_left, _, mid_right, _ = area.flatten()

        hori = lines[(np.deg2rad(90 - theta_th) < theta) & (theta < np.deg2rad(90 + theta_th))]
        hori = Lines(hori, is_horizontal=True).group()
        vert = lines[(theta < np.deg2rad(theta_th)) | (np.deg2rad(180 - theta_th) < theta)]
        vert = [[-rho, theta - np.pi] if rho < 0 else [rho, theta] for rho, theta in vert]
        vert = [[rho, theta] for rho, theta in vert if mid_left < rho < mid_right]
        vert = Lines(vert, is_horizontal=False).group()

        self._map_edge_count = (len(vert), len(hori))

        if hori:
            hori = hori.rho
            diff = (hori - self.homo_loca[1]) % self.config.HOMO_TILE[1]
            hori = hori[(diff < edge_th) | (diff > self.config.HOMO_TILE[1] - edge_th)]
        if vert:
            vert = vert.rho
            diff = (vert - self.homo_loca[0]) % self.config.HOMO_TILE[0]
            vert = vert[(diff < edge_th) | (diff > self.config.HOMO_TILE[0] - edge_th)]

        self.lower_edge, self.upper_edge = separate_edges(hori, inner=self.map_inner[1])
        self.left_edge, self.right_edge = separate_edges(vert, inner=self.map_inner[0])

    def generate(self, edge_th=9):
        """生成网格坐标和对应的四角点。

        Yields:
            tuple: ((x, y), [左上, 右上, 左下, 右下])。
        """
        area = [
            self.left_edge - edge_th if self.left_edge else 0,
            self.lower_edge - edge_th if self.lower_edge else 0,
            self.right_edge + edge_th if self.right_edge else self.homo_size[0],
            self.upper_edge + edge_th if self.upper_edge else self.homo_size[1]
        ]
        x = np.arange(-25, 25) * self.config.HOMO_TILE[0] + self.homo_loca[0]
        x = x[(x > area[0]) & (x < area[2])]
        y = np.arange(-25, 25) * self.config.HOMO_TILE[1] + self.homo_loca[1]
        y = y[(y > area[1]) & (y < area[3])]

        shape = (len(x), len(y))
        points = np.array(np.meshgrid(x, y)).reshape((2, -1)).T
        points = perspective_transform(points, data=self.homo_invt) + self.config.DETECTING_AREA[:2]
        for data in points_to_area_generator(points.reshape(*shape[::-1], 2), shape=shape):
            yield data

    def to_perspective(self):
        """将单应性变换结果转换为透视线段。

        Returns:
            (Lines, Lines): 水平线段和垂直线段。
        """
        grids = {}
        for loca, points in self.generate():
            grids[loca] = points
        shape = np.max(list(grids.keys()), axis=0)

        hori = Points([640, grids[(0, 0)][1, 1]]).link(None, is_horizontal=True)
        for y in range(shape[1] + 1):
            hori = hori.add(Points([640, grids[(0, y)][3, 1]]).link(None, is_horizontal=True))
        vert = Points(grids[(0, 0)][0]).link(grids[(0, shape[1])][2])
        for x in range(shape[0] + 1):
            vert = vert.add(Points(grids[(x, 0)][1]).link(grids[(x, shape[1])][3]))
        return hori, vert

    def draw(self, lines=None, bg=None, expend=0):
        """在图像上绘制透视线段并展示。

        Args:
            lines (Lines, optional): 待绘制的线段集合。默认为 None。
            bg (np.ndarray, optional): 背景图像。默认为 None（使用 self.image）。
            expend (int, optional): 边缘扩展像素数。默认为 0。
        """
        if lines is None:
            hori, vert = self.to_perspective()
            lines = hori.add(vert)
        if bg is None:
            image = self.image.copy()
        else:
            image = bg.copy()
        image = Image.fromarray(image)
        if expend:
            image = ImageOps.expand(image, border=expend, fill=0)
        draw = ImageDraw.Draw(image)
        for rho, theta in zip(lines.rho, lines.theta):
            a = np.cos(theta)
            b = np.sin(theta)
            x0 = a * rho
            y0 = b * rho
            x1 = int(x0 + 10000 * (-b)) + expend
            y1 = int(y0 + 10000 * a) + expend
            x2 = int(x0 - 10000 * (-b)) + expend
            y2 = int(y0 - 10000 * a) + expend
            draw.line([x1, y1, x2, y2], 'white')

        image.show()
