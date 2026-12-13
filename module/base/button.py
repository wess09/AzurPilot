"""按钮与网格组件模块。

定义视觉交互系统的核心基类 Button 及 ButtonGrid，是所有 UI 交互的基本单位。
包含坐标偏移、颜色/模板识别逻辑以及模拟点击的具体实现方案。
"""

# 此文件定义了 Alas 视觉交互系统的核心基类：Button（按钮）及相关网格。
# 它是所有 UI 交互的基本单位，包含了坐标偏移、颜色/模板识别逻辑以及模拟点击的具体实现方案。
import typing as t
import os
import traceback
from hashlib import sha256

from PIL import ImageDraw

from module.base.decorator import cached_property
from module.base.resource import Resource
from module.base.utils import *
from module.base.utils import _ANDROID_RUNTIME
from module.config.server import VALID_SERVER
from module.logger import logger


class Button(Resource):
    def __init__(self, area, color, button, file=None, name=None):
        """初始化 Button 实例。

        Args:
            area (dict[tuple], tuple): 按钮在截图中出现的区域。
                (左上角 x, 左上角 y, 右下角 x, 右下角 y)
            color (dict[tuple], tuple): 期望该区域呈现的颜色。
                (r, g, b)
            button (dict[tuple], tuple): 按钮出现时的可点击区域。
                (左上角 x, 左上角 y, 右下角 x, 右下角 y)
                若传入空元组，则此对象仅作为检测器使用。

        Examples:
            BATTLE_PREPARATION = Button(
                area=(1562, 908, 1864, 1003),
                color=(231, 181, 90),
                button=(1562, 908, 1864, 1003)
            )
        """
        self.raw_area = area
        self.raw_color = color
        self.raw_button = button
        self.raw_file = file
        self.raw_name = name

        self._button_offset = None
        self._last_match = None
        self._page_channel = None
        self._match_init = False
        self._match_binary_init = False
        self._match_luma_init = False
        self.image = None
        self.image_binary = None
        self.image_luma = None

        if self.file:
            self.resource_add(key=self.file)

    cached = ['area', 'color', '_button', 'file', 'name', 'is_gif']

    @cached_property
    def area(self):
        return self.parse_property(self.raw_area)

    @cached_property
    def color(self):
        return self.parse_property(self.raw_color)

    @cached_property
    def _button(self):
        return self.parse_property(self.raw_button)

    @cached_property
    def file(self):
        return self.parse_property(self.raw_file)

    @cached_property
    def name(self):
        if self.raw_name:
            return self.raw_name
        elif self.file:
            return os.path.splitext(os.path.split(self.file)[1])[0]
        else:
            return 'BUTTON'

    @cached_property
    def is_gif(self):
        if self.file:
            return os.path.splitext(self.file)[1] == '.gif'
        else:
            return False

    def __str__(self):
        return self.name

    __repr__ = __str__

    def __eq__(self, other):
        return str(self) == str(other)

    def __hash__(self):
        return hash(self.name)

    def __bool__(self):
        return True

    @property
    def button(self):
        if self._button_offset is None:
            return self._button
        else:
            return self._button_offset

    def appear_on(self, image, threshold=10):
        """检测按钮是否出现在截图上。

        Args:
            image (np.ndarray): 截图。
            threshold (int): 颜色相似度阈值，默认为 10。

        Returns:
            bool: 若按钮出现在截图上则返回 True。
        """
        return color_similar(
            color1=get_color(image, self.area),
            color2=self.color,
            threshold=threshold
        )

    def load_color(self, image):
        """从指定截图的对应区域加载颜色。此方法不可逆，仅在特殊场景下使用。

        Args:
            image: 截图。

        Returns:
            tuple: 颜色值 (r, g, b)。
        """
        self.__dict__['color'] = get_color(image, self.area)
        self.image = crop(image, self.area)
        self.__dict__['is_gif'] = False
        return self.color

    def load_offset(self, button):
        """从另一个按钮加载偏移量。

        Args:
            button (Button): 参考按钮。
        """
        offset = np.subtract(button.button, button._button)[:2]
        self._button_offset = area_offset(self._button, offset=offset)

    def clear_offset(self):
        """清除已设置的按钮偏移量。"""
        self._button_offset = None

    def ensure_template(self):
        """加载资源图像。若需调用 self.match，应先调用此方法。"""
        if not self._match_init:
            if self.is_gif:
                self.image = []
                import imageio
                for image in imageio.mimread(self.file):
                    image = image[:, :, :3].copy() if len(image.shape) == 3 else image
                    image = crop(image, self.area)
                    self.image.append(image)
            else:
                self.image = load_image(self.file, self.area)
            self._match_init = True

    def ensure_binary_template(self):
        """加载二值化资源图像。若需调用 self.match_binary，应先调用此方法。"""
        if not self._match_binary_init:
            if self.is_gif:
                self.image_binary = []
                for image in self.image:
                    image_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
                    _, image_binary = cv2.threshold(image_gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
                    self.image_binary.append(image_binary)
            else:
                image_gray = cv2.cvtColor(self.image, cv2.COLOR_BGR2GRAY)
                _, self.image_binary = cv2.threshold(image_gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
            self._match_binary_init = True

    def ensure_luma_template(self):
        """加载灰度（亮度）资源图像。若需调用 self.match_luma，应先调用此方法。"""
        if not self._match_luma_init:
            if self.is_gif:
                self.image_luma = []
                for image in self.image:
                    luma = rgb2luma(image)
                    self.image_luma.append(luma)
            else:
                self.image_luma = rgb2luma(self.image)
            self._match_luma_init = True

    def resource_release(self):
        """释放缓存的模板图像资源以节省内存。"""
        super().resource_release()
        self._last_match = None
        self._page_channel = None
        self.image = None
        self.image_binary = None
        self.image_luma = None
        self._match_init = False
        self._match_binary_init = False
        self._match_luma_init = False

    def _match_region(self, image, offset):
        """裁剪搜索区域并返回相对模板的起点，避免为每次坐标运算分配 NumPy 数组。"""
        if not isinstance(offset, tuple):
            left, top, right, bottom = -3, -offset, 3, offset
        elif len(offset) == 2:
            right, bottom = offset
            left, top = -right, -bottom
        else:
            left, top, right, bottom = offset
        x1, y1, x2, y2 = self.area
        region = crop(image, (x1 + left, y1 + top, x2 + right, y2 + bottom), copy=False)
        return region, (left, top)

    def _match_region_templates(self, templates, image, origin, similarity, page_check=False):
        """沿用 GIF 帧顺序，未命中时也保留最后一次匹配的偏移。"""
        if not self.is_gif:
            sim, point = self._match_static(templates, image, similarity if page_check else None)
            if point is None:
                self.clear_offset()
                return False
        else:
            if not templates:
                return False
            for template in templates:
                res = cv2.matchTemplate(template, image, cv2.TM_CCOEFF_NORMED)
                _, sim, _, point = cv2.minMaxLoc(res)
                if sim > similarity:
                    break
        self._button_offset = area_offset(self._button, (origin[0] + point[0], origin[1] + point[1]))
        return sim > similarity

    @staticmethod
    def _rgb_sum(image):
        """保留 RGB 和的全部精度，避免转成 8 位灰度图时的舍入和饱和。"""
        r, g, b = cv2.split(image)
        plane = cv2.add(r, g, dtype=cv2.CV_32F)
        cv2.add(plane, b, dst=plane, dtype=cv2.CV_32F)
        return plane

    def _page_match_impossible(self, template, image, digest, threshold):
        """只排除相关系数上界低于阈值的页面，候选仍由原 RGB 匹配定位。"""
        h, w = template.shape[:2]
        # 大模板只投影左半区域，搜索图同步裁去右侧，保留全部候选位置。
        trim = w // 2 if h * w >= 65536 else 0
        cached = self._page_channel
        if cached is None or cached[0] != (digest, h, w):
            plane = self._rgb_sum(template[:, :w - trim])
            mean, std = cv2.meanStdDev(plane)
            rgb_std = cv2.meanStdDev(template)[1]
            # RGB 和对应单位方向 (1,1,1)/sqrt(3)，template.size 包含三个通道。
            weight = 0.0
            if rgb_std.max() >= 16:
                weight = std[0, 0] ** 2 * plane.size / ((rgb_std ** 2).sum() * template.size)
            plane -= np.float32(mean[0, 0])
            cached = self._page_channel = (digest, h, w), weight, plane
        _, weight, plane = cached
        # weight 是去均值后保留的模板能量比例。由柯西不等式，即便正交部分
        # 完全相关，RGB 相关系数也不超过 sqrt(1-weight+weight*peak²)。
        # 给浮点误差留出余量，低对比度模板或接近阈值的情况交给完整匹配。
        limit = (threshold - 0.03) ** 2
        if 1 - weight >= limit:
            return False
        region = self._rgb_sum(image[:, :image.shape[1] - trim])
        scores = cv2.matchTemplate(region, plane, cv2.TM_CCOEFF_NORMED)
        peak = max(0.0, cv2.minMaxLoc(scores)[1])
        return 1 - weight + weight * peak ** 2 < limit

    def _match_static(self, template, image, page_threshold=None):
        """只复用像素完全相同的上次匹配分数和位置，阈值和点击偏移仍由本次调用决定。"""
        key = None
        if _ANDROID_RUNTIME and image.dtype == template.dtype == np.uint8:
            # 截图缓冲区和模板都可能原地变化。只保留摘要，不持有截图或区域视图。
            digest = sha256(np.ascontiguousarray(template)).digest()
            key = (image.shape, template.shape, sha256(np.ascontiguousarray(image)).digest(),
                   digest, page_threshold)
            previous = self._last_match
            if previous is not None and previous[0] == key:
                return previous[1], previous[2]
            if (page_threshold is not None and 0.8 <= page_threshold <= 1
                    and template.ndim == 3 and template.shape[2] == 3
                    and image.shape[0] >= template.shape[0] and image.shape[1] >= template.shape[1]
                    and self._page_match_impossible(template, image, digest, page_threshold)):
                self._last_match = key, 0., None
                return 0., None
        res = cv2.matchTemplate(template, image, cv2.TM_CCOEFF_NORMED)
        _, sim, _, point = cv2.minMaxLoc(res)
        if key is not None:
            self._last_match = key, sim, point
        return sim, point

    def match(self, image, offset=30, similarity=0.85, *, page_check=False):
        """通过模板匹配检测按钮。部分按钮的位置可能不固定。

        Args:
            image: 截图。
            offset (int, tuple): 检测区域偏移量。
            similarity (float): 相似度阈值，范围 0-1。
            page_check (bool): 导航只在命中时需要位置，允许提前排除不匹配的页面。

        Returns:
            bool: 匹配成功返回 True。
        """
        similarity = lower_template_match_similarity(similarity)
        self.ensure_template()

        image, origin = self._match_region(image, offset)
        return self._match_region_templates(self.image, image, origin, similarity, page_check)

    def match_binary(self, image, offset=30, similarity=0.85):
        """通过二值化模板匹配检测按钮。部分按钮的位置可能不固定。

        Args:
            image: 截图。
            offset (int, tuple): 检测区域偏移量。
            similarity (float): 相似度阈值，范围 0-1。

        Returns:
            bool: 匹配成功返回 True。
        """
        similarity = lower_template_match_similarity(similarity)
        self.ensure_template()
        self.ensure_binary_template()

        image, origin = self._match_region(image, offset)
        image_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        _, image_binary = cv2.threshold(image_gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        return self._match_region_templates(self.image_binary, image_binary, origin, similarity)

    def match_luma(self, image, offset=30, similarity=0.85):
        """通过 Y 通道（亮度）模板匹配检测按钮。

        Args:
            image: 截图。
            offset (int, tuple): 检测区域偏移量。
            similarity (float): 相似度阈值，范围 0-1。

        Returns:
            bool: 匹配成功返回 True。
        """
        similarity = lower_template_match_similarity(similarity)
        self.ensure_template()
        self.ensure_luma_template()

        image, origin = self._match_region(image, offset)
        matched = self._match_region_templates(self.image_luma, rgb2luma(image), origin, similarity)
        # 保留 GIF 亮度匹配未命中时原有的 None 返回值。
        return None if self.is_gif and not matched else matched

    def match_template_color(self, image, offset=(20, 20), similarity=0.85, threshold=30):
        """先进行模板匹配，再进行颜色匹配。

        Args:
            image: 截图。
            offset (int, tuple): 检测区域偏移量。
            similarity (float): 模板匹配相似度阈值，范围 0-1。
            threshold (int): 颜色相似度阈值，默认为 30。

        Returns:
            bool: 匹配成功返回 True。
        """
        if self.match_luma(image, offset=offset, similarity=similarity):
            diff = np.subtract(self.button, self._button)[:2]
            area = area_offset(self.area, offset=diff)
            color = get_color(image, area)
            return color_similar(color1=color, color2=self.color, threshold=threshold)
        else:
            return False

    def crop(self, area, image=None, name=None):
        """根据相对坐标获取新的按钮。

        Args:
            area (tuple): 相对于当前按钮的裁剪区域。
            image (np.ndarray): 截图。若提供，则从中加载颜色和图像。
            name (str): 新按钮的名称。

        Returns:
            Button: 裁剪后的新按钮。
        """
        if name is None:
            name = self.name
        new_area = area_offset(area, offset=self.area[:2])
        new_button = area_offset(area, offset=self.button[:2])
        button = Button(area=new_area, color=self.color, button=new_button, file=self.file, name=name)
        if image is not None:
            button.load_color(image)
        return button

    def move(self, vector, image=None, name=None):
        """移动按钮位置。

        Args:
            vector (tuple): 移动向量。
            image (np.ndarray): 截图。若提供，则从中加载颜色和图像。
            name (str): 新按钮的名称。

        Returns:
            Button: 移动后的新按钮。
        """
        if name is None:
            name = self.name
        new_area = area_offset(self.area, offset=vector)
        new_button = area_offset(self.button, offset=vector)
        button = Button(area=new_area, color=self.color, button=new_button, file=self.file, name=name)
        if image is not None:
            button.load_color(image)
        return button

    def split_server(self):
        """拆分为 4 个服务器专用按钮。

        Returns:
            dict[str, Button]: 以服务器名称为键、对应按钮为值的字典。
        """
        out = {}
        for s in VALID_SERVER:
            out[s] = Button(
                area=self.parse_property(self.raw_area, s),
                color=self.parse_property(self.raw_color, s),
                button=self.parse_property(self.raw_button, s),
                file=self.parse_property(self.raw_file, s),
                name=self.name
            )
        return out


class ButtonGrid:
    """网格按钮生成器。

    根据原点、间距、按钮尺寸与网格维度，批量生成规则排列的 Button 实例。
    """

    def __init__(self, origin, delta, button_shape, grid_shape, name=None):
        """初始化按钮网格。

        Args:
            origin (tuple[int, int] | np.ndarray): 网格左上角起始坐标 (x, y)。
            delta (tuple[int, int] | np.ndarray): 相邻按钮在 x 和 y 方向的间距 (dx, dy)。
            button_shape (tuple[int, int] | np.ndarray): 单个按钮的尺寸 (w, h)。
            grid_shape (tuple[int, int] | np.ndarray): 网格维度 (列数, 行数)。
            name (str | None): 网格名称。
        """
        self.origin = np.array(origin)
        self.delta = np.array(delta)
        self.button_shape = np.array(button_shape)
        self.grid_shape = np.array(grid_shape)
        if name:
            self._name = name
        else:
            (filename, line_number, function_name, text) = traceback.extract_stack()[-2]
            self._name = text[:text.find('=')].strip()

    def __getitem__(self, item):
        base = np.round(np.array(item) * self.delta + self.origin).astype(int)
        area = tuple(np.append(base, base + self.button_shape))
        return Button(area=area, color=(), button=area, name='%s_%s_%s' % (self._name, item[0], item[1]))

    def generate(self):
        """生成网格中的所有按钮坐标与 Button 实例。

        Yields:
            tuple[int, int, Button]: (列索引 x, 行索引 y, 对应的 Button 实例)。
        """
        for y in range(self.grid_shape[1]):
            for x in range(self.grid_shape[0]):
                yield x, y, self[x, y]

    @cached_property
    def buttons(self):
        return list([button for _, _, button in self.generate()])

    def crop(self, area, name=None):
        """根据相对坐标裁剪 ButtonGrid。

        Args:
            area (tuple): 相对于 self.origin 的裁剪区域。
            name (str): 新 ButtonGrid 实例的名称。

        Returns:
            ButtonGrid: 裁剪后的新 ButtonGrid 实例。
        """
        if name is None:
            name = self._name
        origin = self.origin + area[:2]
        button_shape = np.subtract(area[2:], area[:2])
        return ButtonGrid(
            origin=origin, delta=self.delta, button_shape=button_shape, grid_shape=self.grid_shape, name=name)

    def move(self, vector, name=None):
        """移动 ButtonGrid 位置。

        Args:
            vector (tuple): 移动向量。
            name (str): 新 ButtonGrid 实例的名称。

        Returns:
            ButtonGrid: 移动后的新 ButtonGrid 实例。
        """
        if name is None:
            name = self._name
        origin = self.origin + vector
        return ButtonGrid(
            origin=origin, delta=self.delta, button_shape=self.button_shape, grid_shape=self.grid_shape, name=name)

    def gen_mask(self):
        """生成遮罩图像，用于调试显示此 ButtonGrid 对象。

        Returns:
            PIL.Image.Image: 区域为白色、背景为黑色的遮罩图像。
        """
        image = Image.new("RGB", (1280, 720), (0, 0, 0))
        draw = ImageDraw.Draw(image)
        for button in self.buttons:
            draw.rectangle((button.area[:2], button.button[2:]), fill=(255, 255, 255), outline=None)
        return image

    def show_mask(self):
        """弹出显示当前网格的遮罩图像窗口。"""
        self.gen_mask().show()

    def save_mask(self):
        """将遮罩图像保存为 {name}.png。"""
        self.gen_mask().save(f'{self._name}.png')
