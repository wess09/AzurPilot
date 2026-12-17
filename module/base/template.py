"""模板匹配模块。

定义 Template 类，用于对截图进行模板匹配以识别游戏 UI 元素。
支持服务器特定资源路径、GIF 动画模板和二值化匹配等高级功能。
"""

import os

from module.base.button import Button
from module.base.decorator import cached_property
from module.base.resource import Resource
from module.base.utils import *
from module.config.server import VALID_SERVER
from module.map_detection.utils import Points


class Template(Resource):
    """UI 模板资源类。

    用于对截图进行模板匹配以识别游戏 UI 元素，
    支持多服务器路径映射、GIF 动画序列、Y 通道（亮度）及二值化匹配。

    Attributes:
        raw_file: 原始文件路径配置。
        file (str): 针对当前服务器解析后的文件路径。
        name (str): 模板名称。
        is_gif (bool): 是否为 GIF 动画模板。
        size (tuple[int, int]): 模板图像尺寸 (宽, 高)。
    """

    def __init__(self, file):
        """初始化模板资源。

        Args:
            file: 模板文件路径，支持字典形式的服务器路径映射或普通字符串路径。
        """
        self.raw_file = file
        self._image = None
        self._image_binary = None
        self._image_luma = None

        self.resource_add(self.file)

    cached = ['file', 'name', 'is_gif']

    @cached_property
    def file(self):
        """获取当前服务器对应的模板文件路径。"""
        return self.parse_property(self.raw_file)

    @cached_property
    def name(self):
        """获取模板的大写名称。"""
        return os.path.splitext(os.path.basename(self.file))[0].upper()

    @cached_property
    def is_gif(self):
        """判断模板是否为 GIF 文件。"""
        return os.path.splitext(self.file)[1] == '.gif'

    @property
    def image(self):
        """获取已加载的模板图像数组（或 GIF 帧列表）。"""
        if self._image is None:
            if self.is_gif:
                import imageio

                self._image = []
                channel = 0
                for image in imageio.mimread(self.file):
                    if not channel:
                        channel = len(image.shape)
                    if channel == 3:
                        image = image[:, :, :3].copy()
                    elif len(image.shape) == 3:
                        # 与第一帧保持通道数一致，取单通道
                        image = image[:, :, 0].copy()

                    image = self.pre_process(image)
                    self._image.append(image)
            else:
                self._image = self.pre_process(load_image(self.file))

        return self._image

    @property
    def image_binary(self):
        """获取已二值化的模板图像数组（或帧列表）。"""
        if self._image_binary is None:
            if self.is_gif:
                self._image_binary = []
                for image in self.image:
                    image_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
                    _, image_binary = cv2.threshold(image_gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
                    self._image_binary.append(image_binary)
            else:
                image_gray = cv2.cvtColor(self.image, cv2.COLOR_BGR2GRAY)
                _, self._image_binary = cv2.threshold(image_gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)

        return self._image_binary

    @property
    def image_luma(self):
        """获取亮度（Y 通道）模板图像数组（或帧列表）。"""
        if self._image_luma is None:
            if self.is_gif:
                self._image_luma = []
                for image in self.image:
                    luma = rgb2luma(image)
                    self._image_luma.append(luma)
            else:
                self._image_luma = rgb2luma(self.image)

        return self._image_luma

    @staticmethod
    def _match_gif(image, templates, similarity):
        """GIF 模板匹配，对每帧同时尝试原图和水平翻转。

        Args:
            image (np.ndarray): 输入截图。
            templates (list[np.ndarray]): 模板帧列表。
            similarity (float): 相似度阈值。

        Returns:
            bool: 是否匹配成功。
        """
        for template in templates:
            res = cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED)
            _, sim, _, _ = cv2.minMaxLoc(res)
            if sim > similarity:
                return True
            res = cv2.matchTemplate(image, cv2.flip(template, 1), cv2.TM_CCOEFF_NORMED)
            _, sim, _, _ = cv2.minMaxLoc(res)
            if sim > similarity:
                return True
        return False

    @image.setter
    def image(self, value):
        self._image = value

    def resource_release(self):
        """释放模板加载的图像数据以释放内存。"""
        super().resource_release()
        self._image = None
        self._image_binary = None
        self._image_luma = None

    def pre_process(self, image):
        """对输入图像进行预处理。

        Args:
            image (np.ndarray): 输入图像。

        Returns:
            np.ndarray: 预处理后的图像。
        """
        return image

    @cached_property
    def size(self):
        """获取模板尺寸 (宽, 高)。"""
        if self.is_gif:
            return self.image[0].shape[0:2][::-1]
        else:
            return self.image.shape[0:2][::-1]

    def match(self, image, scaling=1.0, similarity=0.85, direct_match=False):
        """在截图图像上进行模板匹配。

        Args:
            image (np.ndarray): 截图图像。
            scaling (float): 缩放比例，用于缩放模板以匹配图像。
            similarity (float): 相似度阈值，范围 0 到 1。
            direct_match (bool): 若为 True，跳过 lower_template_match_similarity 的阈值限制。

        Returns:
            bool: 是否匹配成功。
        """
        if not direct_match:
            similarity = lower_template_match_similarity(similarity)
        scaling = 1 / scaling
        if scaling != 1.0:
            image = cv2.resize(image, None, fx=scaling, fy=scaling)

        if self.is_gif:
            for template in self.image:
                res = cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED)
                _, sim, _, _ = cv2.minMaxLoc(res)
                if sim > similarity:
                    return True
                res = cv2.matchTemplate(image, cv2.flip(template, 1), cv2.TM_CCOEFF_NORMED)
                _, sim, _, _ = cv2.minMaxLoc(res)
                if sim > similarity:
                    return True

            return False

        else:
            res = cv2.matchTemplate(image, self.image, cv2.TM_CCOEFF_NORMED)
            _, sim, _, _ = cv2.minMaxLoc(res)
            return sim > similarity

    def match_binary(self, image, similarity=0.85):
        """二值化后进行模板匹配。

        Args:
            image (np.ndarray): 截图图像。
            similarity (float): 相似度阈值，范围 0 到 1。

        Returns:
            bool: 是否匹配成功。
        """
        similarity = lower_template_match_similarity(similarity)
        if self.is_gif:
            # 灰度化
            image_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            # 二值化
            _, image_binary = cv2.threshold(image_gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
            return self._match_gif(image_binary, self.image_binary, similarity)

        else:
            # 灰度化
            image_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            # 二值化
            _, image_binary = cv2.threshold(image_gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
            # 模板匹配
            res = cv2.matchTemplate(self.image_binary, image_binary, cv2.TM_CCOEFF_NORMED)
            _, sim, _, _ = cv2.minMaxLoc(res)
            return sim > similarity

    def match_luma(self, image, similarity=0.85):
        """使用亮度（Y 通道）进行模板匹配。

        Args:
            image (np.ndarray): 截图图像。
            similarity (float): 相似度阈值，范围 0 到 1。

        Returns:
            bool: 是否匹配成功。
        """
        similarity = lower_template_match_similarity(similarity)
        if self.is_gif:
            image = rgb2luma(image)
            return self._match_gif(image, self.image_luma, similarity)

        else:
            res = cv2.matchTemplate(image, self.image, cv2.TM_CCOEFF_NORMED)
            _, sim, _, _ = cv2.minMaxLoc(res)
            return sim > similarity

    def _point_to_button(self, point, image=None, name=None):
        """将匹配点转换为 Button 对象。

        Args:
            point (tuple[int, int]): 匹配位置的坐标点 (x, y)。
            image (np.ndarray | None): 截图图像。若提供，则从中加载颜色和图像信息。
            name (str | None): 按钮名称。

        Returns:
            Button: 根据匹配点生成的 Button 对象。
        """
        if name is None:
            name = self.name
        area = area_offset(area=(0, 0, *self.size), offset=point)
        button = Button(area=area, color=(), button=area, name=name)
        if image is not None:
            button.load_color(image)
        return button

    def match_result(self, image, name=None):
        """模板匹配并返回相似度和匹配位置的 Button 对象。

        Args:
            image (np.ndarray): 截图图像。
            name (str | None): 按钮名称。

        Returns:
            tuple[float, Button]: (相似度, 对应的 Button 对象)。
        """
        res = cv2.matchTemplate(image, self.image, cv2.TM_CCOEFF_NORMED)
        _, sim, _, point = cv2.minMaxLoc(res)
        # print(self.file, sim)

        button = self._point_to_button(point, image=image, name=name)
        return sim, button

    def match_luma_result(self, image, name=None):
        """使用亮度（Y 通道）模板匹配并返回相似度和 Button 对象。

        Args:
            image (np.ndarray): 截图图像。
            name (str | None): 按钮名称。

        Returns:
            tuple[float, Button]: (相似度, 对应的 Button 对象)。
        """
        image = rgb2luma(image)
        res = cv2.matchTemplate(image, self.image_luma, cv2.TM_CCOEFF_NORMED)
        _, sim, _, point = cv2.minMaxLoc(res)
        # print(self.file, sim)

        button = self._point_to_button(point, image=image, name=name)
        return sim, button

    @staticmethod
    def _match_points(scores, similarity):
        """按原有行优先顺序返回 (x, y)，仅对超过阈值的少量命中点计算坐标。"""
        indices = np.flatnonzero(scores > similarity)
        if not indices.size:
            return indices.reshape(0, 2)
        y, x = np.divmod(indices, scores.shape[1])
        return np.column_stack((x, y))

    def match_multi(self, image, scaling=1.0, similarity=0.85, threshold=3, name=None):
        """模板匹配多个位置，返回所有匹配结果的 Button 列表。

        Args:
            image (np.ndarray): 截图图像。
            scaling (float): 缩放比例，用于缩放模板以匹配图像。
            similarity (float): 相似度阈值，范围 0 到 1。
            threshold (int): 聚类距离阈值，用于合并相邻的匹配结果。
            name (str | None): 按钮名称。

        Returns:
            list[Button]: 所有匹配位置的 Button 对象列表。
        """
        similarity = lower_template_match_similarity(similarity)
        scaling = 1 / scaling
        if scaling != 1.0:
            image = cv2.resize(image, None, fx=scaling, fy=scaling)

        raw = image
        if self.is_gif:
            matches = []
            for template in self.image:
                res = cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED)
                matches.append(self._match_points(res, similarity))
                res = cv2.matchTemplate(image, cv2.flip(template, 1), cv2.TM_CCOEFF_NORMED)
                matches.append(self._match_points(res, similarity))
            if not matches:
                return []
            result = np.concatenate(matches)
        else:
            res = cv2.matchTemplate(image, self.image, cv2.TM_CCOEFF_NORMED)
            result = self._match_points(res, similarity)

        # result: np.array([[x0, y0], [x1, y1], ...])  匹配位置坐标数组
        if scaling != 1.0:
            result = np.round(result / scaling).astype(int)
        result = Points(result).group(threshold=threshold)
        return [self._point_to_button(point, image=raw, name=name) for point in result]

    def split_server(self):
        """按服务器拆分为 4 个独立的 Button 对象。

        Returns:
            以服务器名称为键、Button 对象为值的字典。
        """
        out = {}
        for s in VALID_SERVER:
            out[s] = Template(
                file=self.parse_property(self.raw_file, s),
            )
        return out
