"""岛屿牧场模块。

管理岛屿牧场的自动化运营，包括农场作物（小麦、玉米、牧场）、磨坊加工与畜牧养殖。
通过仓库 OCR 检测库存数量，根据阈值配置自动补充鸡肉和猪肉等畜牧产品。
"""
from module.island_farm.assets import *
from module.island_rancher.assets import *
from module.island.island import *
from datetime import timedelta

from module.config.time_source import now as current_time
from module.handler.login import LoginHandler
from module.island.warehouse import *
from module.logger import logger


class IslandRancher(Island, WarehouseOCR, LoginHandler):
    """岛屿牧场与磨坊自动化管理器。

    继承 Island、WarehouseOCR 和 LoginHandler，管理饲料加工、鸡猪牛羊养殖及任务调度。

    Attributes:
        ranch_chicken_threshold (int): 鸡肉最低库存阈值。
        ranch_pork_threshold (int): 猪肉最低库存阈值。
        INVENTORY_CONFIG (dict): 农场、磨坊和牧场物品的 OCR 识别配置。
        posts_ranch (dict): 牧场岗位按钮映射。
        ranch_feed_map (dict): 牧场岗位对应的饲料类型映射。
        inventory_counts (dict): 各区域仓库库存数量字典。
        ranch_last_finish_time (datetime | None): 最近一次读取到的岗位完成时间。
    """
    def __init__(self, *args, **kwargs):
        Island.__init__(self, *args, **kwargs)
        WarehouseOCR.__init__(self)
        self.ranch_chicken_threshold = self.config.IslandRancher_MinChicken
        self.ranch_pork_threshold = self.config.IslandRancher_MinPork
        self.INVENTORY_CONFIG = {
            'farm': {
                'filter': 'farm',
                'items': [
                    {'name': 'wheat', 'template': TEMPLATE_WHEAT, 'var_name': 'wheat',
                     'category': 'farm'},
                    {'name': 'corn', 'template': TEMPLATE_CORN, 'var_name': 'corn',
                     'category': 'farm'},
                    {'name': 'pasture', 'template': TEMPLATE_PASTURE, 'var_name': 'pasture',
                     'category': 'farm'},
                ]
            },
            'mill': {
                'filter': 'processed',
                'items': [
                    {'name': 'chicken_feed', 'template': TEMPLATE_CHICKEN_FEED, 'var_name': 'chicken_feed',
                     'category': 'mill', 'number': 11, 'mill': MILL_CHICKEN_FEED, 'required_material': 'wheat'},
                    {'name': 'pig_feed', 'template': TEMPLATE_PIG_FEED, 'var_name': 'pig_feed',
                     'category': 'mill', 'number': 11, 'mill': MILL_PIG_FEED, 'required_material': 'corn'},
                    {'name': 'cattle_feed', 'template': TEMPLATE_CATTLE_FEED, 'var_name': 'cattle_feed',
                     'category': 'mill', 'number': 11, 'mill': MILL_CATTLE_FEED, 'required_material': 'pasture'},
                    {'name': 'sheep_feed', 'template': TEMPLATE_SHEEP_FEED, 'var_name': 'sheep_feed',
                     'category': 'mill', 'number': 11, 'mill': MILL_SHEEP_FEED, 'required_material': 'pasture'},
                    {'name': 'wheat_flour', 'template': TEMPLATE_WHEAT_FLOUR, 'var_name': 'wheat_flour',
                     'category': 'mill', 'number': 55, 'mill': MILL_WHEAT_FLOUR, 'required_material': 'wheat'},
                ]
            },
            'ranch': {
                'filter': 'ranch',
                'items': [
                    {'name': 'chicken', 'template': TEMPLATE_CHICKEN, 'var_name': 'chicken',
                     'category': 'ranch', 'threshold': self.config.IslandRancher_MinChicken},
                    {'name': 'pork', 'template': TEMPLATE_PORK, 'var_name': 'pork',
                     'category': 'ranch', 'threshold': self.config.IslandRancher_MinPork},
                ]
            }
        }

        self.posts_ranch = {
            'ISLAND_RANCH_POST1': ISLAND_RANCH_POST1,
            'ISLAND_RANCH_POST2': ISLAND_RANCH_POST2,
            'ISLAND_RANCH_POST3': ISLAND_RANCH_POST3,
            'ISLAND_RANCH_POST4': ISLAND_RANCH_POST4,
        }

        self.ranch_feed_map = {
            'ISLAND_RANCH_POST1': 'chicken_feed',
            'ISLAND_RANCH_POST2': 'pig_feed',
            'ISLAND_RANCH_POST3': 'cattle_feed',
            'ISLAND_RANCH_POST4': 'sheep_feed',
        }

        self.name_to_config = {}
        for category in self.INVENTORY_CONFIG.values():
            for item in category.get('items', []):
                self.name_to_config[item['name']] = item
        self.inventory_counts = {
            'mill': {},
            'ranch': {},
            'farm': {}
        }
        self.ranch_last_finish_time = None

    def process_mill_item(self, mill_item, quantity=None):
        """在磨坊界面加工指定物品。

        Args:
            mill_item (str): 磨坊加工品名称（如 'chicken_feed'、'wheat_flour'）。
            quantity (int, optional): 加工数量，默认为 None 使用配置数量。

        Returns:
            bool: 是否加工成功。
        """
        mill_config = self.name_to_config[mill_item]
        mill_button = mill_config['mill']
        target = mill_config['number'] if quantity is None else max(1, int(quantity))

        logger.info(f"[岛屿-牧场] 加工 {self._item_cn(mill_item)} x{target}")
        for _ in self.loop(timeout=10, skip_first=False):
            if self.appear(ISLAND_SHOPPING_CHECK, offset=(1, 1)):
                break
            # 上一项加工确认后，"获得物品"弹窗会比磨坊界面晚一点弹出，
            # 上一项已按磨坊界面判定完成退出，弹窗留到这里盖住加工按钮，需先关掉
            if self.appear(ISLAND_SHOP_GET, offset=(1, 1)):
                if self.appear(ISLAND_SHOP_GET, offset=(1, 1), interval=1):
                    self.device.click(ISLAND_SHOP_CONFIRM)
                continue
            if self.appear_then_click(mill_button, interval=0.3):
                continue
        else:
            logger.warning(f"[岛屿-牧场] 打开磨坊加工弹窗超时: {self._item_cn(mill_item)}")
            return False

        if self.appear(ISLAND_SHOPPING_CHECK, offset=(1, 1)):
            self.set_buy_number(target)

        for _ in self.loop(timeout=15, skip_first=False):
            if self.appear(ISLAND_MILL_CHECK, offset=1):
                break
            if self.appear_then_click(ISLAND_SHOP_CONFIRM, interval=2):
                # 只在检测到确认按钮且距上次点击 ≥2s 时补点，点击后由下一轮重新
                # 截图复检，避免旧的“睡 0.5s 再盲点一次”落到已经切换过去的页面上
                continue
            if self.appear(ISLAND_SHOP_GET, offset=(1, 1)):
                self.device.click(ISLAND_SHOP_CONFIRM)
                continue
        else:
            logger.warning(f"[岛屿-牧场] 确认磨坊加工超时: {self._item_cn(mill_item)}")
            return False

        if self.appear(ISLAND_SHOP_GET, offset=(1, 1)):
            self.device.click(ISLAND_SHOP_CONFIRM)
        return True

    def check_feed_needs(self, target_quantity=50):
        """检查牧场饲料库存缺口。

        Args:
            target_quantity (int): 目标安全饲料库存，默认为 50。

        Returns:
            list[tuple[str, str]]: 需补充饲料的岗位与饲料名称元组列表。
        """
        feed_needs = []
        for post_id, feed_item in self.ranch_feed_map.items():
            current_quantity = self.inventory_counts['mill'].get(feed_item, 0)
            if current_quantity < target_quantity:
                logger.info(f"[岛屿-牧场] {self._item_cn(feed_item)}库存不足: {current_quantity}/{target_quantity}")
                feed_needs.append((post_id, feed_item))
        return feed_needs

    @staticmethod
    def mill_material_needed(mill_item, quantity):
        """计算磨坊加工指定数量所需的前置农作物原料数量。

        Args:
            mill_item (str): 加工品内部名称。
            quantity (int): 加工批次或数量。

        Returns:
            int: 消耗的原材料数量。
        """
        if mill_item == 'wheat_flour':
            return quantity * 6
        return quantity * 30

    @staticmethod
    def mill_output_quantity(mill_item, quantity):
        """计算磨坊加工实际产出数量。

        Args:
            mill_item (str): 加工品内部名称。
            quantity (int): 加工批次数。

        Returns:
            int: 实际产出成品数量。
        """
        if mill_item == 'wheat_flour':
            return quantity
        return quantity * 10

    def check_mill_supplement_needs(self, feed_target_quantity=50):
        """检查磨坊需要补充加工的所有项目（面粉及各类饲料）。

        Args:
            feed_target_quantity (int): 饲料安全库存阈值，默认为 50。

        Returns:
            list[tuple[str, int]]: 待加工的项目名称与目标加工数量元组列表。
        """
        mill_needs = []

        wheat_flour_count = self.inventory_counts['mill'].get('wheat_flour', 0)
        if wheat_flour_count < 150:
            target = 200 - wheat_flour_count
            mill_needs.append(('wheat_flour', target))
            logger.info(f"[岛屿-牧场] {self._item_cn('wheat_flour')}库存不足: {wheat_flour_count}/150，需加工 {target} 个补到 200")

        for post_id, feed_item in self.ranch_feed_map.items():
            # 岗位已在配置中关闭时不再为其补充饲料，避免浪费牧场原料
            if not self.is_ranch_post_enabled(post_id):
                logger.info(f"[岛屿-牧场] {self._item_cn(feed_item)}对应岗位已关闭，跳过饲料补充")
                continue
            current_quantity = self.inventory_counts['mill'].get(feed_item, 0)
            if current_quantity < feed_target_quantity:
                target = self.name_to_config[feed_item]['number']
                mill_needs.append((feed_item, target))
                logger.info(f"[岛屿-牧场] {self._item_cn(feed_item)}库存不足: {current_quantity}/{feed_target_quantity}，固定加工 {target} 组")

        return mill_needs

    def process_mill_supplements(self, feed_target_quantity=50):
        """执行磨坊饲料和面粉加工补充流程。

        Args:
            feed_target_quantity (int): 饲料安全库存阈值，默认为 50。

        Returns:
            list[str]: 实际成功加工的项目名称列表。
        """
        mill_needs = self.check_mill_supplement_needs(feed_target_quantity=feed_target_quantity)
        if not mill_needs:
            logger.info("[岛屿-牧场] 牧场饲料和面粉库存充足")
            return []

        if self.direct_production:
            self._scan_ranch_stock('farm', 'farm')
        logger.info(f"[岛屿-牧场] 需要补充的磨坊项目: {[(self._item_cn(name), target) for name, target in mill_needs]}")
        self.goto_postmanage()
        self.post_manage_mode(POST_MANAGE_PRODUCTION)
        self.post_close()
        self.post_manage_swipe(0)

        if not self.goto_mill_from_any_ranch_post():
            logger.warning("[岛屿-牧场] 四个牧场岗位均无法进入磨坊，本次跳过饲料和面粉补充")
            return []

        processed_items = []
        for mill_item, quantity in mill_needs:
            fallback = self.feed_groups_to_target(mill_item, quantity, feed_target_quantity)
            if self.process_mill_item_with_inventory(mill_item, quantity, fallback_quantity=fallback):
                processed_items.append(mill_item)
                continue
            logger.warning(f"[岛屿-牧场] {self._item_cn(mill_item)}补充失败，跳过")

        if not self.back_to_postmanage_after_mill_purchase():
            logger.warning("[岛屿-牧场] 磨坊补充后返回岗位管理页失败")

        return processed_items

    def feed_groups_to_target(self, mill_item, quantity, feed_target_quantity):
        """原料不够加工整批饲料时，补到派遣门槛所需的最少组数。

        牧场岗位要求饲料库存达到门槛（默认 50）才派遣。原料不够固定组数时
        原逻辑整批放弃，饲料停在门槛以下，岗位一直空闲；改为只补到门槛。
        面粉不适用：面粉与鸡饲料共用小麦，部分加工面粉会吃掉鸡饲料所需的小麦。

        Args:
            mill_item (str): 加工品内部名称。
            quantity (int): 原计划加工组数。
            feed_target_quantity (int): 饲料派遣门槛。

        Returns:
            int | None: 补到门槛所需组数；不适用或无需减少时返回 None。
        """
        if mill_item not in self.ranch_feed_map.values():
            return None
        current = self.inventory_counts['mill'].get(mill_item, 0)
        per_group = self.mill_output_quantity(mill_item, 1)
        groups = -(-(feed_target_quantity - current) // per_group)
        if 0 < groups < quantity:
            return groups
        return None

    def process_mill_item_with_inventory(self, mill_item, quantity, fallback_quantity=None):
        """结合当前原料库存检查并执行磨坊加工。

        Args:
            mill_item (str): 加工品内部名称。
            quantity (int): 加工数量。
            fallback_quantity (int, optional): 原料不够 quantity 时改为加工的数量，
                原料也不够时仍然放弃。

        Returns:
            bool: 是否成功完成加工并更新库存。
        """
        mill_config = self.name_to_config[mill_item]
        required_material = mill_config['required_material']
        material_needed = self.mill_material_needed(mill_item, quantity)
        current_material = self.inventory_counts['farm'].get(required_material)

        if current_material is not None and current_material < material_needed:
            fallback_needed = (
                self.mill_material_needed(mill_item, fallback_quantity) if fallback_quantity else None
            )
            if fallback_needed is None or current_material < fallback_needed:
                logger.info(
                    f"{self._item_cn(required_material)}不足，无法加工{self._item_cn(mill_item)}: {current_material}/{material_needed}"
                )
                return False
            logger.info(
                f"{self._item_cn(required_material)}不够加工 {quantity} 组{self._item_cn(mill_item)}"
                f"（{current_material}/{material_needed}），改为加工 {fallback_quantity} 组补到派遣门槛"
            )
            quantity = fallback_quantity
            material_needed = fallback_needed

        if not self.process_mill_item(mill_item, quantity=quantity):
            return False
        if required_material in self.inventory_counts['farm']:
            self.inventory_counts['farm'][required_material] = max(
                0,
                self.inventory_counts['farm'][required_material] - material_needed,
            )
            logger.info(f"[岛屿-牧场] 扣除原材料{self._item_cn(required_material)} {material_needed}单位")

        self.inventory_counts['mill'][mill_item] = (
            self.inventory_counts['mill'].get(mill_item, 0) + self.mill_output_quantity(mill_item, quantity)
        )
        logger.info(f"[岛屿-牧场] 加工完成：{self._item_cn(mill_item)} +{self.mill_output_quantity(mill_item, quantity)}")
        return True

    def back_to_postmanage_after_mill_purchase(self):
        """从派遣详情页进入磨坊加工后，逐层返回岗位管理页。

        Returns:
            bool: 是否成功返回岗位管理主界面。
        """
        self.interval_clear([ISLAND_MILL_BACK, SELECT_UI_BACK, POST_CLOSE])
        for _ in self.loop(timeout=20, skip_first=False):
            if (
                    self.ui_page_appear(page_island_postmanage)
                    and not self.appear(ISLAND_SELECT_PRODUCT_CHECK, offset=1)
                    and not self.appear(ISLAND_SELECT_CHARACTER_CHECK, offset=1)
                    and not self.is_post_detail_visible()
            ):
                return True
            if self.appear(ISLAND_MILL_CHECK, offset=1):
                self.device.click(ISLAND_MILL_BACK)
                continue
            if self.appear(ISLAND_CHECK, offset=(20, 20)) or self.appear(ISLAND_MANAGEMENT_CHECK, offset=1):
                self.goto_postmanage()
                continue
            if self.appear(ISLAND_SELECT_PRODUCT_CHECK, offset=1):
                self.device.click(SELECT_UI_BACK)
                continue
            if self.appear(ISLAND_SELECT_CHARACTER_CHECK, offset=1):
                self.device.click(SELECT_UI_BACK)
                continue
            if self.appear(ISLAND_POST_CHECK, offset=1) or self.appear(ISLAND_POST_VACANT_CHECK, offset=1):
                self.device.click(POST_CLOSE)
                continue
            if self.appear(ISLAND_SHOP_GET, offset=(1, 1)):
                self.device.click(ISLAND_SHOP_CONFIRM)
                continue

        logger.warning("[岛屿-牧场] 磨坊加工后返回岗位管理页超时")
        return False

    def back_to_postmanage_after_feed_purchase(self):
        """购买饲料后返回岗位管理页面。

        Returns:
            bool: 是否成功返回岗位管理主界面。
        """
        return self.back_to_postmanage_after_mill_purchase()

    def goto_mill_from_any_ranch_post(self):
        """尝试通过任意一个牧场岗位详情进入磨坊界面。

        Returns:
            bool: 是否成功进入磨坊。
        """
        for post_id in self.posts_ranch:
            logger.info(f"[岛屿-牧场] 尝试通过牧场岗位{post_id}进入磨坊")
            if self.goto_mill_from_ranch_post(post_id):
                logger.info(f"[岛屿-牧场] 已通过牧场岗位{post_id}进入磨坊")
                return True
            self.back_to_postmanage_after_mill_purchase()
        return False

    def goto_mill_from_ranch_post(self, post_id):
        """通过指定牧场岗位的材料快捷入口进入磨坊界面。

        Args:
            post_id (str): 牧场岗位标识。

        Returns:
            bool: 是否成功进入磨坊。
        """
        post_button = self.posts_ranch.get(post_id)
        if post_button is None:
            logger.warning(f"[岛屿-牧场] 未知的牧场岗位: {post_id}")
            return False

        self.post_close()
        if not self.post_open(post_button):
            logger.info(f"[岛屿-牧场] 牧场岗位{post_id}未开放，无法通过派遣详情进入磨坊")
            return False
        add_opened = False
        clicked_get = False
        settle_timer = Timer(1.5)
        banner_click_timer = Timer(2)
        get_click_timer = Timer(2)
        for _ in self.loop(timeout=30, skip_first=False):
            if self.appear(ERROR1, offset=30):
                self.device.click(POST_CLOSE)
                self.island_error = True
                return False
            if self.dismiss_item_get_banner(banner_click_timer, offset=1):
                settle_timer.reset()
                continue
            if self.appear(POST_GET, offset=(50, 0)):
                settle_timer.reset()
                if get_click_timer.reached():
                    self.device.click(POST_GET)
                    clicked_get = True
                    get_click_timer.reset()
                continue
            if clicked_get and not settle_timer.reached():
                continue
            if self.appear(ISLAND_WORKING):
                logger.info(f"[岛屿-牧场] 牧场岗位{post_id}正在工作，无法通过派遣详情进入磨坊")
                self.device.click(POST_CLOSE)
                return False
            if self.appear_then_click(POST_ADD):
                add_opened = True
                continue
            in_vacant_post = self.appear(ISLAND_POST_VACANT_CHECK, offset=1)
            if self.appear_then_click(ISLAND_POST_SELECT, offset=1):
                add_opened = True
                logger.info(f"[岛屿-牧场] 牧场岗位{post_id}进入派遣选择")
                self.device.sleep(0.5)
                continue
            if (
                    self.appear(ISLAND_POST_CHECK, offset=1)
                    and not self.appear(POST_GET, offset=(50, 0))
                    and not self.appear(POST_ADD)
                    and not add_opened
            ):
                logger.info(f"[岛屿-牧场] 牧场岗位{post_id}没有可追加位置，无法通过派遣详情进入磨坊")
                self.device.click(POST_CLOSE)
                return False
            if self.appear(ISLAND_SELECT_CHARACTER_CHECK, offset=1):
                if not self.select_character('WorkerJuu'):
                    logger.warning(f"[岛屿-牧场] 牧场岗位{post_id}无法选择补饲料用角色")
                    self.device.click(SELECT_UI_BACK)
                    return False
                if not self.confirm_selected_character(f"牧场岗位{post_id}补饲料派遣"):
                    self.back_to_postmanage_from_dispatch()
                    return False
                continue
            if self.appear(ISLAND_SELECT_PRODUCT_CHECK, offset=1):
                return self.goto_shop_from_select_product(shop_check=ISLAND_MILL_CHECK)
        logger.warning(f"[岛屿-牧场] 通过牧场岗位{post_id}进入磨坊超时")
        return False

    def ranch_post_get_and_add(self, post_id, character='WorkerJuu'):
        """在牧场岗位中收取产物并追加派遣角色。

        Args:
            post_id (str): 岗位标识。
            character (str): 派遣角色名称或筛选，默认为 'WorkerJuu'。

        Returns:
            bool: 操作是否成功。
        """
        add_opened = False
        clicked_get = False
        settle_timer = Timer(1.5)
        banner_click_timer = Timer(2)
        get_click_timer = Timer(2)
        self.ranch_dispatch_confirmed = False
        self.ranch_last_finish_time = None
        for _ in self.loop(timeout=40, skip_first=False):
            if self.appear(ERROR1, offset=30):
                self.device.click(POST_CLOSE)
                self.island_error = True
                return False
            if self.dismiss_item_get_banner(banner_click_timer, offset=1):
                settle_timer.reset()
                continue
            if self.appear(POST_GET, offset=(50, 0)):
                settle_timer.reset()
                if get_click_timer.reached():
                    self.device.click(POST_GET)
                    clicked_get = True
                    get_click_timer.reset()
                continue
            if clicked_get and not settle_timer.reached():
                continue
            can_add = not self.direct_production or self.appear(ISLAND_WORK_COMPLETE, offset=1)
            if can_add and self.appear_then_click(POST_ADD):
                add_opened = True
                continue
            in_vacant_post = self.appear(ISLAND_POST_VACANT_CHECK, offset=1)
            can_select_post = add_opened or in_vacant_post or not self.appear(ISLAND_WORKING)
            if self.direct_production:
                can_select_post = add_opened or self.direct_post_is_idle()
            if can_select_post and self.appear_then_click(ISLAND_POST_SELECT, offset=1):
                if in_vacant_post and not add_opened:
                    logger.info(f"[岛屿-牧场] 牧场岗位{post_id}为空闲岗位，直接进入派遣")
                elif not add_opened:
                    logger.info(f"[岛屿-牧场] 牧场岗位{post_id}通过再次委派进入派遣")
                add_opened = True
                self.device.sleep(0.5)
                continue
            if self.appear(ISLAND_SELECT_CHARACTER_CHECK, offset=1):
                if self.select_character(character):
                    if not self.confirm_selected_character(f"牧场岗位{post_id}派遣"):
                        self.back_to_postmanage_from_dispatch()
                        return False
                else:
                    logger.warning(f"[岛屿-牧场] 牧场岗位{post_id}派遣无可用角色: {character}")
                    self.back_to_postmanage_from_dispatch()
                    return False
                continue
            if self.appear(ISLAND_SELECT_PRODUCT_CHECK, offset=1):
                feed_item = self.ranch_feed_map.get(post_id)
                if feed_item and self.inventory_counts['mill'].get(feed_item, 0) < 50:
                    logger.info(f"[岛屿-牧场] {self._item_cn(feed_item)}仓库库存仍不足 50，跳过牧场岗位{post_id}")
                    if self.direct_production:
                        self.recover_production_dispatch(post_id)
                        return False
                    self.back_to_postmanage_after_feed_purchase()
                    return True
                if self.direct_production:
                    self.appear_then_click(POST_MAX)
                    self.ranch_dispatch_confirmed = self.confirm_production_dispatch(post_id)
                    if not self.ranch_dispatch_confirmed:
                        self.recover_production_dispatch(post_id)
                    return self.ranch_dispatch_confirmed
                self.device.sleep(0.3)
                if not self.confirm_post_add_order(f"牧场岗位{post_id}派遣"):
                    self.back_to_postmanage_from_dispatch()
                    return True
                continue
            if (
                    self.appear(ISLAND_POST_CHECK, offset=1)
                    and not self.appear(POST_GET, offset=(50, 0))
                    and not self.appear(POST_ADD)
                    and not self.appear(ISLAND_POST_SELECT, offset=1)
            ):
                logger.info(f"[岛屿-牧场] 牧场岗位{post_id}没有可追加位置，按已满岗位处理")
                self.ranch_last_finish_time = self.ranch_ocr_finish_time(post_id)
                self.device.click(POST_CLOSE)
                return True
            if (
                    self.appear(ISLAND_POST_CHECK, offset=1)
                    and not self.appear(POST_GET, offset=(50, 0))
                    and not self.appear(POST_ADD)
                    and self.appear(ISLAND_POST_SELECT, offset=1)
                    and not add_opened
            ):
                logger.info(f"[岛屿-牧场] 牧场岗位{post_id}没有可追加位置，跳过现有岗位槽位")
                self.ranch_last_finish_time = self.ranch_ocr_finish_time(post_id)
                self.device.click(POST_CLOSE)
                return True
            if (
                    self.appear(ISLAND_POSTMANAGE_CHECK, offset=1)
                    and not self.is_post_detail_visible()
            ):
                return True
        logger.warning(f"[岛屿-牧场] 牧场岗位{post_id}收取并追加派遣超时")
        return False

    def ranch_ocr_finish_time(self, post_id):
        """读取当前牧场岗位详情页的剩余时间并换算为完成时间。

        Args:
            post_id (str): 岗位标识。

        Returns:
            datetime | None: 换算出的完成时间，未在工作或识别失败返回 None。
        """
        if (
                self.appear(ISLAND_POST_VACANT_CHECK, offset=1)
                or self.appear(ISLAND_WORK_COMPLETE, offset=1)
                or self.appear(POST_GET, offset=(50, 0))
        ):
            logger.info(f"[岛屿-牧场] 牧场岗位{post_id}当前为空闲或可收取状态，不记录完成时间")
            return None

        if not self.appear(ISLAND_WORKING):
            logger.info(f"[岛屿-牧场] 牧场岗位{post_id}当前未确认处于工作状态，不记录完成时间")
            return None

        time_work = Duration(ISLAND_WORKING_TIME)
        for retry in range(2):
            if retry:
                self.device.screenshot()
            if (
                    self.appear(ISLAND_POST_VACANT_CHECK, offset=1)
                    or self.appear(ISLAND_WORK_COMPLETE, offset=1)
                    or self.appear(POST_GET, offset=(50, 0))
            ):
                logger.info(f"[岛屿-牧场] 牧场岗位{post_id}复检为空闲或可收取状态，不记录完成时间")
                return None
            if not self.appear(ISLAND_WORKING):
                logger.info(f"[岛屿-牧场] 牧场岗位{post_id}复检后未处于工作状态，不记录完成时间")
                return None
            time_value = time_work.ocr(self.device.image)
            if time_value.total_seconds() > 0:
                finish_time = current_time() + time_value
                logger.info(f"[岛屿-牧场] 牧场岗位{post_id}当前队列最早剩余时间: {time_value}")
                return finish_time

        logger.warning(f"[岛屿-牧场] 牧场岗位{post_id}疑似工作中，但未识别到有效剩余时间")
        return None

    def post_mode_check(self, post_id):
        """检查岗位是否使用特定角色配置。

        Args:
            post_id (str): 岗位标识。

        Returns:
            bool: 配置是否使用了非 WorkerJuu 的指定角色。
        """
        if post_id == 'ISLAND_RANCH_POST1':
            config_str = self.config.IslandRancher_ChickenFilter
        elif post_id == 'ISLAND_RANCH_POST2':
            config_str = self.config.IslandRancher_PigFilter
        elif post_id == 'ISLAND_RANCH_POST3':
            config_str = self.config.IslandRancher_RancherFilter
        elif post_id == 'ISLAND_RANCH_POST4':
            config_str = self.config.IslandRancher_WoolWorkerFilter
        else:
            return False
        return not config_str.strip() == 'WorkerJuu'

    def ranch_post(self, post_id, time_var_name):
        """执行牧场岗位任务。

        Args:
            post_id (str): 岗位标识。
            time_var_name (str): 存储完成时间的实例属性名。

        Returns:
            bool: 执行是否成功。
        """
        if post_id not in self.posts_ranch:
            logger.error(f"[岛屿-牧场] 未知的岗位ID: {post_id}")
            return

        post_button = self.posts_ranch[post_id]

        if post_id == 'ISLAND_RANCH_POST1':
            config_str = self.config.IslandRancher_ChickenFilter
        elif post_id == 'ISLAND_RANCH_POST2':
            config_str = self.config.IslandRancher_PigFilter
        elif post_id == 'ISLAND_RANCH_POST3':
            config_str = self.config.IslandRancher_RancherFilter
        elif post_id == 'ISLAND_RANCH_POST4':
            config_str = self.config.IslandRancher_WoolWorkerFilter
        else:
            config_str = 'WorkerJuu'

        self.post_close()
        if not self.post_open(post_button):
            return False
        self.device.sleep(0.5)
        self.device.screenshot()
        if self.appear(ISLAND_WORKING) and (self.direct_production or self.post_mode_check(post_id)):
            finish_time = self.ranch_ocr_finish_time(post_id)
            if finish_time is not None:
                setattr(self, time_var_name, finish_time)
                self.post_close()
                return True

            if self.direct_production:
                self.post_close()
                return False
            logger.warning(f"[岛屿-牧场] 牧场岗位{post_id}工作状态疑似误判，继续尝试收取或追加派遣")

        self.ranch_last_finish_time = None
        if not self.ranch_post_get_and_add(post_id, config_str):
            if self.direct_production:
                self.recover_production_dispatch(post_id)
            else:
                self.post_close()
            return False
        if self.ranch_last_finish_time is not None:
            setattr(self, time_var_name, self.ranch_last_finish_time)
            return True

        if self.direct_production:
            if not self.ranch_dispatch_confirmed:
                return False
            self.open_confirmed_working_post(post_button, post_id)
        else:
            self.post_open(post_button)
            self.device.sleep(0.5)
            self.device.screenshot()
        finish_time = self.ranch_ocr_finish_time(post_id)
        if finish_time is None:
            self.post_close()
            logger.warning(f"[岛屿-牧场] 牧场岗位{post_id}未取得有效完成时间，本次不写入岗位计时器")
            return False
        setattr(self, time_var_name, finish_time)
        self.post_close()
        return True

    def warehouse_mill_ranch(self):
        """通过仓库 OCR 识别农场、磨坊和牧场的所有相关物品库存。"""
        self._scan_ranch_stock('mill', 'processed')
        self._scan_ranch_stock('ranch', 'ranch')
        self._scan_ranch_stock('farm', 'farm')

    def _scan_ranch_stock(self, category, warehouse_filter):
        self.warehouse_filter(warehouse_filter)
        image = self.device.screenshot()
        self.inventory_counts[category] = {}
        for item_config in self.INVENTORY_CONFIG[category]['items']:
            count = self.ocr_item_quantity(image, item_config['template'])
            self.inventory_counts[category][item_config['name']] = count
            logger.info(f"{self._item_cn(item_config['name'])}: {count}")

    def check_ranch_needs(self):
        """根据库存阈值与岗位开关确定需要执行的牧场岗位。

        养鸡（POST1）/养猪（POST2）按库存阈值触发；养牛（POST3）/养羊（POST4）
        分别由 IslandRancher_Milk / IslandRancher_Wool 开关控制，关闭时不排产。

        Returns:
            list[str]: 需要执行的牧场岗位 ID 列表。
        """
        ranch_needs = []

        chicken_count = self.inventory_counts['ranch'].get('chicken', 0)
        if chicken_count < self.ranch_chicken_threshold:
            ranch_needs.append('ISLAND_RANCH_POST1')
            logger.info("[岛屿-牧场] 需要执行养鸡任务")

        pork_count = self.inventory_counts['ranch'].get('pork', 0)
        if pork_count < self.ranch_pork_threshold:
            ranch_needs.append('ISLAND_RANCH_POST2')
            logger.info("[岛屿-牧场] 需要执行养猪任务")

        if self.is_ranch_post_enabled('ISLAND_RANCH_POST3'):
            ranch_needs.append('ISLAND_RANCH_POST3')
            logger.info("[岛屿-牧场] 需要执行养牛任务")
        else:
            logger.info("[岛屿-牧场] 养牛已在配置中关闭，跳过")

        if self.is_ranch_post_enabled('ISLAND_RANCH_POST4'):
            ranch_needs.append('ISLAND_RANCH_POST4')
            logger.info("[岛屿-牧场] 需要执行养羊任务")
        else:
            logger.info("[岛屿-牧场] 养羊已在配置中关闭，跳过")
        return ranch_needs

    def is_ranch_post_enabled(self, post_id):
        """判断牧场岗位是否在配置中启用。

        养鸡/养猪由库存阈值控制，始终参与检查；养牛/养羊分别对应
        IslandRancher_Milk / IslandRancher_Wool 开关，关闭时不再排产，
        也不为其补充对应饲料。

        Args:
            post_id (str): 牧场岗位标识。

        Returns:
            bool: 岗位是否启用。
        """
        if post_id == 'ISLAND_RANCH_POST3':
            return bool(self.config.IslandRancher_Milk)
        if post_id == 'ISLAND_RANCH_POST4':
            return bool(self.config.IslandRancher_Wool)
        if self.direct_production:
            if post_id == 'ISLAND_RANCH_POST1':
                return self.ranch_chicken_threshold > 0
            if post_id == 'ISLAND_RANCH_POST2':
                return self.ranch_pork_threshold > 0
        return True

    def run(self):
        """运行牧场与磨坊自动化管理主流程。

        巡检库存、补充饲料与面粉、排产牧场岗位，并将完成时间转交渔场模块合并调度。

        Raises:
            GameBugError: 遇到游戏内部错误需要重启时抛出。
        """
        self.island_error = False
        self.ui_ensure(page_island)
        time_vars = ['time_ranch1', 'time_ranch2', 'time_ranch3', 'time_ranch4']
        all_configs = [
            ('ISLAND_RANCH_POST1', 'time_ranch1'),
            ('ISLAND_RANCH_POST2', 'time_ranch2'),
            ('ISLAND_RANCH_POST3', 'time_ranch3'),
            ('ISLAND_RANCH_POST4', 'time_ranch4'),
        ]
        for var in time_vars:
            setattr(self, var, None)
        if self.direct_production:
            logger.info("[岛屿-牧场] 直产模式：跳过牧场成品库存扫描，按需检查饲料与磨坊原料")
            self._scan_ranch_stock('mill', 'processed')
        else:
            self.warehouse_mill_ranch()
            logger.info(f"[岛屿-牧场] 农场库存: {self._inv_cn(self.inventory_counts['farm'])}")
            logger.info(f"[岛屿-牧场] 磨坊库存: {self._inv_cn(self.inventory_counts['mill'])}")
            logger.info(f"[岛屿-牧场] 牧场库存: {self._inv_cn(self.inventory_counts['ranch'])}")

        logger.info("[岛屿-牧场] \n[3/5] 检查并补充牧场饲料和面粉...")
        processed_mill_items = self.process_mill_supplements(feed_target_quantity=50)
        self.raise_if_island_error()
        if processed_mill_items:
            logger.info(f"[岛屿-牧场] 本次运行补充了 {len(processed_mill_items)} 个磨坊项目: {[self._item_cn(item) for item in processed_mill_items]}")
        else:
            logger.info("[岛屿-牧场] 本次运行未补充磨坊项目")

        if self.direct_production:
            ranch_needs = [post_id for post_id, _ in all_configs if self.is_ranch_post_enabled(post_id)]
        else:
            ranch_needs = self.check_ranch_needs()
        self.goto_postmanage()
        self.post_manage_mode(POST_MANAGE_PRODUCTION)
        self.post_close()
        self.post_manage_swipe(0)

        all_needs = []

        # 添加牧场需求
        for post_id in ranch_needs:
            if post_id not in all_needs:
                all_needs.append(post_id)

        # 执行牧场岗位
        if all_needs:
            logger.info(f"[岛屿-牧场] 需要执行的牧场岗位: {all_needs}")
            for post_id in all_needs:
                # 找到对应的时间变量名
                time_var_name = None
                for config_post, var_name in all_configs:
                    if config_post == post_id:
                        time_var_name = var_name
                        break

                if time_var_name:
                    success = self.ranch_post(post_id, time_var_name)
                    self.raise_if_island_error()
                    if not success:
                        logger.warning(f"[岛屿-牧场] 牧场岗位 {post_id} 执行失败，跳过")
                else:
                    logger.warning(f"[岛屿-牧场] 未找到岗位 {post_id} 对应的时间变量名")
        else:
            logger.info("[岛屿-牧场] 没有需要执行的牧场岗位")

        finish_times = [getattr(self, var) for var in time_vars if getattr(self, var) is not None]
        six_hours_later = current_time() + timedelta(hours=6)
        finish_times.append(six_hours_later)
        finish_times.sort()
        logger.info(f'[岛屿-牧场] 牧场任务完成，暂存 {len(finish_times)} 个计时器，最早结束时间: {finish_times[0]}')
        # 不立即写入 task_delay，而是将牧场结束时间传给渔场，
        # 等渔场任务执行完后合并比较，写入最早的时间

        # 牧场任务执行完毕，继续执行渔场任务
        from module.island.island_fishery import IslandFishery
        try:
            IslandFishery(config=self.config, device=self.device).run(ranch_finish_times=finish_times)
        except Exception as e:
            logger.error(f"[岛屿-牧场] 渔场任务执行失败: {e}")
            raise

        self.raise_if_island_error()

if __name__ == "__main__":
    az = IslandRancher('alas', task='Alas')
    az.device.screenshot()
    az.run()
