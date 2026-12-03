"""大世界港口商店模块。

管理大世界（Operation Siren）港口（Port）商店的物品浏览和购买。
提供货币图标模板加载、商品网格定位、物品查找以及全量扫描功能，
支持在港口商店中自动购买指定商品。
"""
from typing import List

from module.base.button import ButtonGrid
from module.base.decorator import cached_property
from module.base.template import Template
from module.logger import logger
from module.map_detection.utils import Points
from module.os_handler.map_event import MapEventHandler
from module.os_handler.os_status import OSStatus
from module.os_shop.item import OSShopItem as Item, PortShopItemGrid as ItemGrid
from module.os_shop.selector import Selector
from module.os_shop.ui import OSShopUI, OS_SHOP_SCROLL
from module.statistics.utils import load_folder


class PortShop(OSStatus, OSShopUI, Selector, MapEventHandler):
    """港口商店操作类。

    提供港口商店的物品识别、网格定位、物品查找和全量扫描功能。
    """

    @cached_property
    def TEMPLATES(self) -> List[Template]:
        """加载货币图标模板。

        加载正常货币和售罄货币的模板图像，用于匹配识别。

        Returns:
            list[Template]: 货币模板列表。
        """
        TEMPLATES = []
        coins = load_folder('./assets/shop/os_cost')
        coins_sold_out = load_folder('./assets/shop/os_cost_sold_out')
        for c in coins.values():
            TEMPLATES.append(Template(c))
        for c in coins_sold_out.values():
            TEMPLATES.append(Template(c))
        return TEMPLATES

    def _get_os_shop_cost(self) -> list:
        """获取每个货币图标的左上角坐标。

        通过模板匹配识别屏幕上所有货币图标的位置。

        Returns:
            list: 按 Y 坐标分组的货币图标位置列表。
        """
        image = self.image_crop((360, 320, 410, 700))
        result = sum([template.match_multi(image) for template in self.TEMPLATES], [])
        logger.attr('货币图标位置', f'{result}')
        return Points([(0., m.area[1]) for m in result]).group(threshold=5)

    @cached_property
    def os_shop_items(self) -> ItemGrid:
        """获取商店物品网格配置。

        Returns:
            ItemGrid: 商店物品网格配置实例。
        """
        os_shop_items = ItemGrid(
            grids=None, templates={}, amount_area=(77, 77, 96, 96),
            counter_area=(70, 167, 134, 186), price_area=(52, 132, 130, 165)
        )
        os_shop_items.load_template_folder('./assets/shop/os')
        os_shop_items.load_cost_template_folder('./assets/shop/os_cost')
        return os_shop_items

    def _get_os_shop_grid(self) -> ButtonGrid:
        """根据货币图标位置计算商店网格。

        根据识别到的货币图标行数和位置，动态生成物品网格。

        Returns:
            ButtonGrid: 商店物品网格配置。
        """
        costs = self._get_os_shop_cost()
        row = len(costs)
        y = 0
        delta_y = 0

        if row == 1:
            y = 320 + costs[0][1] - 130
        elif row == 2:
            y = 320 + min(costs[0][1], costs[1][1]) - 130
            delta_y = abs(costs[0][1] - costs[1][1])

        return ButtonGrid(
            origin=(356, y), delta=(160, delta_y), button_shape=(98, 98), grid_shape=(5, row), name='OS_SHOP_GRID')

    def os_shop_get_items(self, shop_index=False, scroll_pos=False) -> List[Item]:
        """获取当前屏幕上的商店物品。

        识别物品的名称、数量、成本、价格和计数器信息。

        Args:
            shop_index: 商店索引，用于记录物品所在商店。
            scroll_pos: 滚动位置，用于记录物品在滚动条中的位置。

        Returns:
            list[Item]: 识别到的物品列表，无物品时返回空列表。
        """
        self.os_shop_items.grids = self._get_os_shop_grid()
        if self.config.SHOP_EXTRACT_TEMPLATE:
            self.os_shop_items.extract_template(self.device.image, './assets/shop/os')
        self.os_shop_items.predict(self.device.image, counter=True, shop_index=shop_index, scroll_pos=scroll_pos)
        shop_items = self.os_shop_items.items

        if len(shop_items):
            min_row = self.os_shop_items.grids[0, 0].area[1]
            row = [str(item) for item in shop_items if item.button[1] == min_row]
            logger.info(f'[大世界商店-港口] 大世界商店+第 1 行: {row}')
            row = [str(item) for item in shop_items if item.button[1] != min_row]
            logger.info(f'[大世界商店-港口] 大世界商店+第 2 行: {row}')
            return shop_items
        else:
            logger.info('[大世界商店-港口] 未找到大世界商店+物品')

        return []

    def os_shop_get_items_to_buy(self, name, price) -> Item:
        """根据名称和价格查找待购买的物品。

        处理商店加载延迟的情况，重试确认物品信息。

        Args:
            name: 物品名称。
            price: 物品价格。

        Returns:
            Item: 匹配的物品，未找到返回 None。
        """
        items = self.os_shop_get_items()
        for _ in range(2):
            if not len(items) or any(not item.is_known_item() for item in items):
                logger.warning('[大世界商店-港口] 大世界商店+为空或物品为空，正在确认')
                self.device.sleep((0.3, 0.5))
                self.device.screenshot()
                items = self.os_shop_get_items()
                continue
            else:
                _items = [item for item in items if item.name == name and item.price == price]
                if len(_items):
                    return _items.pop()

        return None

    def scan_all(self) -> List[Item]:
        """扫描所有商店页面的物品。

        遍历 4 个商店页面，滚动扫描每页的所有物品，
        使用集合去重避免重复扫描。

        Returns:
            list[Item]: 扫描到的所有物品列表。
        """
        items = []
        self.device.click_record.clear()

        for i in range(4):
            logger.hr(f'OpsiShop scan {i}')
            self.os_shop_side_navbar_ensure(upper=i + 1)
            pre_pos, cur_pos = self.init_slider()

            while True:
                pre_pos = self.pre_scroll(pre_pos, cur_pos)

                _items = []
                for _ in range(3):
                    _items = self.os_shop_get_items(i, cur_pos)
                    if not len(_items) or any(not item.is_known_item() for item in _items):
                        logger.warning('Empty OS shop or empty items, confirming')
                        self.device.sleep((0.3, 0.5))
                        self.device.screenshot()
                        continue
                    else:
                        logger.info(f'Found {len(_items)} items in shop {i + 1} at pos {cur_pos:.2f}')
                        break
                # always add items, even if last item list contains unknown items
                # so any known items can be scanned
                items += _items

                if OS_SHOP_SCROLL.at_bottom(main=self):
                    logger.info('OS shop reach bottom, stop')
                    break
                else:
                    OS_SHOP_SCROLL.next_page(main=self, page=0.5, skip_first_screenshot=False)
                    cur_pos = OS_SHOP_SCROLL.cal_position(main=self)
                    continue
            self.device.click_record.clear()

        return items
