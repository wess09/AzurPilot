"""岛屿渔业模块。

管理岛屿渔业系统的自动化操作，包括鱼苗商店的分类浏览（淡水/海水/其他）与采购。
支持渔场库存检测、鱼苗购买与鱼获处理，与仓库 OCR 联动获取物品数量。
"""
from module.island_fishery.assets import *
from module.island_rancher.assets import *
from module.island.island import *
from module.island.island_fish_meat import FISH_MEAT_SOURCES, FRESHWATER_FISH_MEAT, SALTWATER_FISH_MEAT, IslandFishMeatExchange
from module.base.button import Button

def _click_area(device, area):
    """从区域坐标创建临时按钮并点击。

    避免多服务器 Button 实例的定义兼容性差异。

    Args:
        device: 设备交互实例。
        area (dict | tuple): 点击区域或包含服务器键名坐标的字典。
    """
    a = area.get('cn', area) if isinstance(area, dict) else area
    btn = Button(area=a, color=(0,0,0), button=a, file='')
    device.click(btn)
# 重新导入鱼苗商店专用按钮（覆盖 island.assets 中的同名旧定义）
from module.island_fishery.assets import (
    ISLAND_FISH_FRY_SHOP_FRESHWATER,
    ISLAND_FISH_FRY_SHOP_FRESHWATER_CHECK,
    ISLAND_FISH_FRY_SHOP_OTHER,
    ISLAND_FISH_FRY_SHOP_OTHER_CHECK,
    ISLAND_FISH_FRY_SHOP_SEAWATER,
    ISLAND_FISH_FRY_SHOP_SEAWATER_CHECK,
    ISLAND_FRY_SHOP_CHECK,
    SHOP_FRY_BASS,
    SHOP_FRY_YELLOWFIN_TUNA,
    SHOP_FRY_SHELL,
    SHOP_FRY_SHRIMP,
    SHOP_FRY_CRAB,
    SHOP_FRY_SQUID,
    SHOP_FRY_SEA_CUCUMBER,
)
from module.island.warehouse import *
from datetime import timedelta

from module.config.time_source import now as current_time
from module.handler.login import LoginHandler
from module.logger import logger


# 渔场岗位生产派遣的最低角色体力（低于该值不派遣，避免高体力消耗养殖确认失败）
DISPATCH_STAMINA_MIN = 98


# 可兑换鱼肉的鱼：渔场产品名 -> 物品 ID（兑换时按对应的养殖底线保留）
FISH_MEAT_FISH_IDS = {
    'catfish': 5002,
    'koi_carp': 5003,
    'common_carp': 5004,
    'bass': 5007,
    'mackerel': 5102,
    'tuna': 5103,
    'salmon': 5104,
    'red_sea_bream': 5105,
    'black_porgy': 5106,
    'yellowfin_tuna': 5107,
}


class IslandFishery(Island, WarehouseOCR, LoginHandler, IslandFishMeatExchange):
    """岛屿渔场自动化管理器。

    继承 Island（岛屿基础操作）、WarehouseOCR（仓库 OCR 识别）和
    LoginHandler（登录处理），实现渔场岗位巡检、鱼获收获、鱼苗补购与养殖派遣。

    Attributes:
        dispatch_stamina_min (int): 角色派遣最低体力阈值。
        fishery_positions (int): 渔场岗位配置数量。
        fishery_threshold (dict): 各鱼获库存最低阈值配置。
        plant_yellowfin_tuna (int): 默认产品的目标岗位数（配置名沿用 PlantYellowfinTuna）。
        default_fish (str): 所有底线达标后，空闲岗位养殖的默认产品。
        rancher_filter (str): 渔场角色筛选配置。
        FISHERY_ITEMS (list): 渔场产品及其对应商店、产量与页签配置。
        name_to_config (dict): 产品内部名称到配置的映射。
        posts (dict): 岗位按钮、当前养殖品与状态字典。
        to_plant_list (list): 待补养殖的产品需求队列。
        inventory_counts (dict): 仓库库存统计。
        fishery_times (list): 各岗位预计完成时间列表。
    """
    def __init__(self, *args, **kwargs):
        Island.__init__(self, *args, **kwargs)
        WarehouseOCR.__init__(self)
        self.dispatch_stamina_min = DISPATCH_STAMINA_MIN
        self.fishery_positions = self.config.IslandFishery_Positions
        # 顺序与游戏内渔场产品列表一致
        self.fishery_threshold = {
            'shell': self.config.IslandFishery_MinShell,
            'catfish': self.config.IslandFishery_MinCatfish,
            'koi_carp': self.config.IslandFishery_MinKoiCarp,
            'common_carp': self.config.IslandFishery_MinCommonCarp,
            'shrimp': self.config.IslandFishery_MinShrimp,
            'crayfish': self.config.IslandFishery_MinCrayfish,
            'bass': self.config.IslandFishery_MinBass,
            'crab': self.config.IslandFishery_MinCrab,
            'squid': self.config.IslandFishery_MinSquid,
            'mackerel': self.config.IslandFishery_MinMackerel,
            'tuna': self.config.IslandFishery_MinTuna,
            'salmon': self.config.IslandFishery_MinSalmon,
            'red_sea_bream': self.config.IslandFishery_MinRedSeaBream,
            'black_porgy': self.config.IslandFishery_MinBlackPorgy,
            'yellowfin_tuna': self.config.IslandFishery_MinYellowfinTuna,
            'sea_cucumber': self.config.IslandFishery_MinSeaCucumber,
        }
        self.plant_yellowfin_tuna = self.config.IslandFishery_PlantYellowfinTuna
        self.default_fish = self.config.IslandFishery_DefaultFish
        self.rancher_filter = self.config.IslandFishery_RancherFilter

        # 产品配置
        # 顺序与游戏内渔场产品列表一致。鲶鱼、鲫鱼、鲤鱼、马鲛鱼、金枪鱼、三文鱼、红鲷鱼的识别图取自国际服截图
        # （国服同名图为同一截图，供 button_extract 识别）。岗位“生产中”图目前只有鲤鱼（POST_KOI_CARP），
        # 其余鱼种尚无该图，工作中的岗位按未知产品处理。
        # 黑鲷鱼该账号未解锁、没有截图，暂不支持
        self.FISHERY_ITEMS = [
            {'cn_name': '贝壳', 'name': 'shell', 'template': TEMPLATE_SHELL, 'var_name': 'shell',
             'selection': SELECT_SHELL, 'selection_check': SELECT_SHELL_CHECK,
             'post_action': POST_SHELL, 'category': 'fishery',
             'shop': SHOP_FRY_SHELL, 'tab': 'other', 'yield': 10, 'buy_max': 4},
            {'cn_name': '鲶鱼', 'name': 'catfish', 'template': TEMPLATE_CATFISH, 'var_name': 'catfish',
             'selection': SELECT_CATFISH, 'selection_check': SELECT_CATFISH_CHECK,
             'post_action': None, 'category': 'fishery',
             'shop': SHOP_FRY_CATFISH, 'tab': 'freshwater', 'yield': 2, 'buy_max': 4},
            {'cn_name': '鲤鱼', 'name': 'koi_carp', 'template': TEMPLATE_KOI_CARP, 'var_name': 'koi_carp',
             'selection': SELECT_KOI_CARP, 'selection_check': SELECT_KOI_CARP_CHECK,
             'post_action': POST_KOI_CARP, 'category': 'fishery',
             'shop': SHOP_FRY_KOI_CARP, 'tab': 'freshwater', 'yield': 4, 'buy_max': 4},
            {'cn_name': '鲫鱼', 'name': 'common_carp', 'template': TEMPLATE_COMMON_CARP, 'var_name': 'common_carp',
             'selection': SELECT_COMMON_CARP, 'selection_check': SELECT_COMMON_CARP_CHECK,
             'post_action': None, 'category': 'fishery',
             'shop': SHOP_FRY_COMMON_CARP, 'tab': 'freshwater', 'yield': 6, 'buy_max': 4},
            {'cn_name': '小河虾', 'name': 'shrimp', 'template': TEMPLATE_SHRIMP, 'var_name': 'shrimp',
             'selection': SELECT_SHRIMP, 'selection_check': SELECT_SHRIMP_CHECK,
             'post_action': POST_SHRIMP, 'category': 'fishery',
             'shop': SHOP_FRY_SHRIMP, 'tab': 'other', 'yield': 12, 'buy_max': 7},
            {'cn_name': '小龙虾', 'name': 'crayfish', 'template': TEMPLATE_CRAYFISH, 'var_name': 'crayfish',
             'selection': SELECT_CRAYFISH, 'selection_check': SELECT_CRAYFISH_CHECK,
             'post_action': POST_CRAYFISH, 'category': 'fishery',
             'shop': SHOP_FRY_CRAYFISH, 'tab': 'other', 'yield': 8, 'buy_max': 4},
            {'cn_name': '鲈鱼', 'name': 'bass', 'template': TEMPLATE_BASS, 'var_name': 'bass',
             'selection': SELECT_BASS, 'selection_check': SELECT_BASS_CHECK,
             'post_action': POST_BASS, 'category': 'fishery',
             'shop': SHOP_FRY_BASS, 'tab': 'freshwater', 'yield': 6, 'buy_max': 4},
            {'cn_name': '螃蟹', 'name': 'crab', 'template': TEMPLATE_CRAB, 'var_name': 'crab',
             'selection': SELECT_CRAB, 'selection_check': SELECT_CRAB_CHECK,
             'post_action': POST_CRAB, 'category': 'fishery',
             'shop': SHOP_FRY_CRAB, 'tab': 'other', 'yield': 4, 'buy_max': 4},
            {'cn_name': '鱿鱼', 'name': 'squid', 'template': TEMPLATE_SQUID, 'var_name': 'squid',
             'selection': SELECT_SQUID, 'selection_check': SELECT_SQUID_CHECK,
             'post_action': POST_SQUID, 'category': 'fishery',
             'shop': SHOP_FRY_SQUID, 'tab': 'other', 'yield': 4, 'buy_max': 4},
            {'cn_name': '马鲛鱼', 'name': 'mackerel', 'template': TEMPLATE_MACKEREL, 'var_name': 'mackerel',
             'selection': SELECT_MACKEREL, 'selection_check': SELECT_MACKEREL_CHECK,
             'post_action': None, 'category': 'fishery',
             'shop': SHOP_FRY_MACKEREL, 'tab': 'seawater', 'yield': 4, 'buy_max': 4},
            {'cn_name': '金枪鱼', 'name': 'tuna', 'template': TEMPLATE_TUNA, 'var_name': 'tuna',
             'selection': SELECT_TUNA, 'selection_check': SELECT_TUNA_CHECK,
             'post_action': None, 'category': 'fishery',
             'shop': SHOP_FRY_TUNA, 'tab': 'seawater', 'yield': 2, 'buy_max': 4},
            {'cn_name': '三文鱼', 'name': 'salmon', 'template': TEMPLATE_SALMON, 'var_name': 'salmon',
             'selection': SELECT_SALMON, 'selection_check': SELECT_SALMON_CHECK,
             'post_action': None, 'category': 'fishery',
             'shop': SHOP_FRY_SALMON, 'tab': 'seawater', 'yield': 4, 'buy_max': 4},
            {'cn_name': '红鲷鱼', 'name': 'red_sea_bream', 'template': TEMPLATE_RED_SEA_BREAM, 'var_name': 'red_sea_bream',
             'selection': SELECT_RED_SEA_BREAM, 'selection_check': SELECT_RED_SEA_BREAM_CHECK,
             'post_action': None, 'category': 'fishery',
             'shop': SHOP_FRY_RED_SEA_BREAM, 'tab': 'seawater', 'yield': 4, 'buy_max': 4},
            {'cn_name': '黑鲷鱼', 'name': 'black_porgy', 'template': TEMPLATE_BLACK_PORGY, 'var_name': 'black_porgy',
             'selection': SELECT_BLACK_PORGY, 'selection_check': SELECT_BLACK_PORGY_CHECK,
             'post_action': None, 'category': 'fishery',
             'shop': SHOP_FRY_BLACK_PORGY, 'tab': 'seawater', 'yield': 4, 'buy_max': 4},
            {'cn_name': '黄鳍金枪鱼', 'name': 'yellowfin_tuna', 'template': TEMPLATE_YELLOWFIN_TUNA, 'var_name': 'yellowfin_tuna',
             'selection': SELECT_YELLOWFIN_TUNA, 'selection_check': SELECT_YELLOWFIN_TUNA_CHECK,
             'post_action': POST_YELLOWFIN_TUNA, 'category': 'fishery',
             'shop': SHOP_FRY_YELLOWFIN_TUNA, 'tab': 'seawater', 'yield': 2, 'buy_max': 4},
            {'cn_name': '海参', 'name': 'sea_cucumber', 'template': TEMPLATE_SEA_CUCUMBER, 'var_name': 'sea_cucumber',
             'selection': SELECT_SEA_CUCUMBER, 'selection_check': SELECT_SEA_CUCUMBER_CHECK,
             'post_action': POST_SEA_CUCUMBER, 'category': 'fishery',
             'shop': SHOP_FRY_SEA_CUCUMBER, 'tab': 'other', 'yield': 2, 'buy_max': 4},
        ]

        self.name_to_config = {}
        for item in self.FISHERY_ITEMS:
            self.name_to_config[item['name']] = item

        # 岗位信息
        self.posts = {
            'ISLAND_FISHERY_POST1': {'button': ISLAND_FISHERY_POST1, 'crop': None, 'runs': 0, 'state': 'unknown'},
            'ISLAND_FISHERY_POST2': {'button': ISLAND_FISHERY_POST2, 'crop': None, 'runs': 0, 'state': 'unknown'},
            'ISLAND_FISHERY_POST3': {'button': ISLAND_FISHERY_POST3, 'crop': None, 'runs': 0, 'state': 'unknown'},
        }

        self.to_plant_list = []
        self.inventory_counts = {}
        self.fishery_times = [None] * self.fishery_positions

    def check_inventory_and_prepare_list(self):
        """检查库存并准备需要补种的列表。

        根据各产品单次产量向上取整计算所需鱼苗数，并加入待养殖队列。
        """
        inventory = self.warehouse_inventory()
        self.inventory_counts = inventory
        self.to_plant_list = []

        for item_config in self.FISHERY_ITEMS:
            item_name = item_config['name']
            count = inventory.get(item_name, 0)
            threshold = self.fishery_threshold.get(item_name, 50)
            yield_amount = item_config.get('yield', 1)
            if count < threshold:
                deficit = threshold - count
                fry_needed = (deficit + yield_amount - 1) // yield_amount  # 向上取整
                logger.info(f"[岛屿-渔场] {self._item_cn(item_name)}: 库存{count}<阈值{threshold}, 缺{deficit}, "
                            f"每苗产{yield_amount}, 需购买{fry_needed}个鱼苗")
                for _ in range(fry_needed):
                    self.to_plant_list.append(item_name)

    def _remove_plant_demand(self, product, quantity):
        """从补种需求中扣除已在岗位中的鱼苗数量。

        Args:
            product (str): 目标产品内部名称。
            quantity (int): 需要扣除的鱼苗数量。

        Returns:
            int: 实际成功扣除的数量。
        """
        removed = 0
        for _ in range(max(0, quantity)):
            try:
                self.to_plant_list.remove(product)
                removed += 1
            except ValueError:
                break
        return removed

    def _build_supply_plant_products(self, idle_count):
        """按库存升序轮转分配岗位，未达标物品优先补足。

        Args:
            idle_count (int): 当前可用空闲岗位数。

        Returns:
            tuple[list[str], int, dict[str, int]]:
                - products_to_plant: 安排养殖的产品名称列表。
                - remaining_idle: 剩余未分配的空闲岗位数。
                - supply_post_counts: 各产品分配的补库存岗位数映射。
        """
        # 收集未达标产品及其所需岗位数，按当前库存升序排序（库存最少的最优先）
        demand = []
        for item_config in self.FISHERY_ITEMS:
            product = item_config['name']
            fry_needed = self.to_plant_list.count(product)
            if fry_needed <= 0:
                continue
            buy_max = item_config.get('buy_max', 4)
            post_capacity = buy_max + 1
            post_needed = (fry_needed + post_capacity - 1) // post_capacity
            stock = self.inventory_counts.get(product, 0)
            demand.append((product, post_needed, stock))
            logger.info(
                f"{self._item_cn(product)}: 需养殖{fry_needed}个鱼苗，每岗容量{post_capacity}，"
                f"库存{stock}，需要{post_needed}个岗位"
            )

        demand.sort(key=lambda x: x[2])
        products_to_plant = []
        supply_post_counts = {}
        assigned = {product: 0 for product, _, _ in demand}
        remaining_idle = idle_count
        idx = 0

        # 轮转分配：按库存升序循环，每个未达标产品至少一岗，岗位充足时继续补最少的
        while remaining_idle > 0 and demand and any(assigned[p] < n for p, n, _ in demand):
            product, post_needed, _ = demand[idx % len(demand)]
            if assigned[product] < post_needed:
                products_to_plant.append(product)
                supply_post_counts[product] = supply_post_counts.get(product, 0) + 1
                assigned[product] += 1
                remaining_idle -= 1
            idx += 1

        return products_to_plant, remaining_idle, supply_post_counts

    def _fish_meat_targets(self):
        return {
            FRESHWATER_FISH_MEAT: int(getattr(self.config, 'IslandFishery_MinFreshwaterFishMeat', 0) or 0),
            SALTWATER_FISH_MEAT: int(getattr(self.config, 'IslandFishery_MinSaltwaterFishMeat', 0) or 0),
        }

    def _run_fish_meat_exchange(self):
        """
        鱼肉不足目标时把鱼兑换成鱼肉（目标为 0 时跳过，岛屿生产规划器会按货运缺口与菜品用量写入）；
        兑换时保留各鱼的养殖底线，避免把菜品要用的鱼换光。

        Returns:
            dict: {鱼肉ID: 兑换后持有数量}，读取失败为 None。

        Pages:
            in: 任意页面
            out: page_island
        """
        return self.run_fish_meat_exchange(
            self._fish_meat_targets(),
            keep={fish_id: self.fishery_threshold.get(name, 0) for name, fish_id in FISH_MEAT_FISH_IDS.items()},
        )

    def _best_fish_for_meat(self, meat_id):
        """每批鱼苗产出鱼肉最多的鱼（每苗产量 × 每条鱼肉），没有则返回 None。"""
        sources = FISH_MEAT_SOURCES.get(meat_id, {})
        best = None
        for item in self.FISHERY_ITEMS:
            per_fish = sources.get(FISH_MEAT_FISH_IDS.get(item['name']), 0)
            per_fry = item.get('yield', 1) * per_fish
            if per_fry > 0 and (best is None or per_fry > best[1]):
                best = (item, per_fry, per_fish)
        return best

    def _add_fish_meat_demand(self, owned):
        """
        鱼肉兑换后仍不足目标时，按缺口把鱼苗加入养殖需求。

        Args:
            owned (dict | None): {鱼肉ID: 兑换后持有数量}，读取失败为 None。
        """
        owned = owned or {}
        for meat_id, target in self._fish_meat_targets().items():
            if target <= 0:
                continue
            have = owned.get(meat_id)
            meat_name = '淡水鱼肉' if meat_id == FRESHWATER_FISH_MEAT else '海水鱼肉'
            if have is None:
                logger.info(f'[岛屿-渔场] {meat_name}持有数量未知，不按鱼肉缺口养殖')
                continue
            shortfall = target - have
            if shortfall <= 0:
                continue
            best = self._best_fish_for_meat(meat_id)
            if best is None:
                continue
            item, _, per_fish = best
            yield_amount = item.get('yield', 1)
            fish_needed = (shortfall + per_fish - 1) // per_fish
            fry_needed = (fish_needed + yield_amount - 1) // yield_amount
            logger.info(f'[岛屿-渔场] {meat_name} {have}/{target}，缺{shortfall}，'
                        f'养殖{self._item_cn(item["name"])}（每条{per_fish}鱼肉，每苗产{yield_amount}），'
                        f'需{fish_needed}条，加入{fry_needed}个鱼苗')
            self.to_plant_list.extend([item['name']] * fry_needed)

    def _remove_working_fishery_demand(self):
        """从补养殖需求中扣除首轮岗位扫描发现的工作中鱼苗数量。"""
        for post_id, post_info in self.posts.items():
            product_name = post_info.get('crop')
            if product_name not in self.name_to_config:
                continue
            post_number = post_info.get('runs') or 1
            removed = self._remove_plant_demand(product_name, post_number)
            if removed:
                logger.info(f"[岛屿-渔场] 已在养殖中的{self._item_cn(product_name)}扣除补种需求: {removed}/{post_number} ({post_id})")

    @staticmethod
    def _post_available_for_dispatch(post_info):
        """检查岗位是否可用于本轮派遣。

        只有检测后处于空闲状态的岗位才可在本轮派遣。

        Args:
            post_info (dict): 岗位信息字典。

        Returns:
            bool: 岗位是否处于空闲可派遣状态。
        """
        return post_info.get('state') == 'idle'

    def _planned_fry_target_quantity(self, product, post_count, supply_post_counts, default_post_counts):
        """计算岗位需要的鱼苗总量。

        已有库存与补购差额由派遣页确认。

        Args:
            product (str): 目标产品内部名称。
            post_count (int): 分配给该产品的岗位数量。
            supply_post_counts (dict): 补库存岗位数映射。
            default_post_counts (dict): 默认产品岗位数映射。

        Returns:
            tuple[int, int, int]:
                - 本轮目标鱼苗总量。
                - 该产品总需求缺口。
                - 单岗位最大容量。
        """
        post_capacity = self.name_to_config[product].get('buy_max', 4) + 1
        supply_posts = supply_post_counts.get(product, 0)
        default_posts = default_post_counts.get(product, 0)
        supply_demand = len([p for p in self.to_plant_list if p == product])
        total_target = min(supply_demand, supply_posts * post_capacity) + default_posts * post_capacity
        return min(post_count * post_capacity, total_target), supply_demand, post_capacity

    def warehouse_inventory(self):
        """获取渔场仓库库存信息。

        Returns:
            dict[str, int]: 各渔场产品名称到库存数量的映射。
        """
        self.warehouse_filter('fishery')
        image = self.device.screenshot()
        results = {}
        for item_config in self.FISHERY_ITEMS:
            count = self.ocr_item_quantity(image, item_config['template'])
            results[item_config['name']] = count
            setattr(self, item_config['var_name'], count)
            logger.info(f"{item_config.get('cn_name', item_config['name'])}: {count}")
        return results

    def post_plant_check(self):
        """检查岗位当前正在生产的产品类型。

        Returns:
            str | None: 正在生产的产品内部名称，未识别到则返回 None。
        """
        for item in self.FISHERY_ITEMS:
            if item['post_action'] is not None and self.appear(item['post_action']):
                return item['name']
        return None

    def _fishery_tab_buttons(self, target_tab):
        """获取鱼苗商店指定分类页签的检测与切换按钮。

        Args:
            target_tab (str): 目标分类页签（'freshwater'、'seawater' 或 'other'）。

        Returns:
            tuple[Button, Button] | tuple[None, None]: 页签检测按钮与点击切换按钮。
        """
        if target_tab == 'freshwater':
            return ISLAND_FISH_FRY_SHOP_FRESHWATER_CHECK, ISLAND_FISH_FRY_SHOP_FRESHWATER
        if target_tab == 'seawater':
            return ISLAND_FISH_FRY_SHOP_SEAWATER_CHECK, ISLAND_FISH_FRY_SHOP_SEAWATER
        if target_tab == 'other':
            return ISLAND_FISH_FRY_SHOP_OTHER_CHECK, ISLAND_FISH_FRY_SHOP_OTHER
        logger.warning(f"[岛屿-渔场] 未知页签: {target_tab}")
        return None, None

    def decided_lists(self, post_button, post_id, post_index):
        """检查岗位状态并更新列表，同时记录完成时间与收取成品。

        Args:
            post_button (Button): 岗位按钮。
            post_id (str): 岗位标识，如 'ISLAND_FISHERY_POST1'。
            post_index (int): 岗位索引下标（从 0 开始）。

        Returns:
            bool: 是否在本轮成功收取了已完成鱼获。
        """
        collected = False
        was_complete = False
        self.post_close()
        opened = self.post_open(post_button)
        if self.direct_production and not opened:
            self.posts[post_id].update(crop=None, runs=0, state='unknown')
            return False
        self.device.screenshot()
        was_complete = self.appear(ISLAND_WORK_COMPLETE, offset=1)
        if was_complete or self.appear(POST_GET, offset=(50, 0)):
            collected = True
            if not self.post_get_stay() and self.direct_production:
                self.posts[post_id].update(crop=None, runs=0, state='unknown')
                self.recover_production_dispatch(post_id)
                return False
            self.device.screenshot()

        if self.appear(ISLAND_WORKING):
            product_name = self.post_plant_check()
            ocr_post_number = Digit(OCR_POST_NUMBER, letter=(57, 58, 60), threshold=100,
                                    alphabet='0123456789')
            post_number = ocr_post_number.ocr(self.device.image) or 1
            self.posts[post_id]['crop'] = product_name or 'unknown'
            self.posts[post_id]['runs'] = post_number
            self.posts[post_id]['state'] = 'working'
            # 记录正在工作中的岗位的完成时间
            time_work = Duration(ISLAND_WORKING_TIME)
            time_value = time_work.ocr(self.device.image)
            finish_time = current_time() + time_value
            if post_index < len(self.fishery_times):
                self.fishery_times[post_index] = finish_time
        elif self.appear(ISLAND_POST_SELECT, offset=1):
            self.posts[post_id]['crop'] = None
            self.posts[post_id]['runs'] = 0
            self.posts[post_id]['state'] = 'idle'
            if post_index < len(self.fishery_times):
                self.fishery_times[post_index] = None
        else:
            if was_complete and not self.direct_production:
                self.posts[post_id]['crop'] = None
                self.posts[post_id]['runs'] = 0
                self.posts[post_id]['state'] = 'idle'
                if post_index < len(self.fishery_times):
                    self.fishery_times[post_index] = None
                logger.warning(f"[岛屿-渔场] {post_id}: 收取后状态未识别，按收取前完成态视为空闲")
            else:
                self.posts[post_id]['crop'] = 'unknown'
                self.posts[post_id]['runs'] = 0
                self.posts[post_id]['state'] = 'working'
                logger.warning(f"[岛屿-渔场] {post_id}: 岗位状态未识别，按工作中处理")
        self.post_close()
        return collected

    def post_plant(self, post_button, product, post_index, required_quantity=1):
        """在指定岗位养殖指定产品，并记录完成时间。

        Args:
            post_button (Button): 岗位按钮。
            product (str): 养殖产品内部名称。
            post_index (int): 岗位索引下标。
            required_quantity (int): 计划养殖数量，默认为 1。

        Returns:
            bool: 养殖操作是否成功。
        """
        self.post_close()
        opened = self.post_open(post_button)
        if self.direct_production and not opened:
            return False
        self.device.screenshot()
        if self.direct_production and not self.direct_post_is_idle():
            self.post_close()
            return False
        item_config = self.name_to_config[product]
        selection = item_config['selection']
        selection_check = item_config['selection_check']
        tab_check, tab_button = self._fishery_tab_buttons(item_config['tab'])
        for _ in self.loop(timeout=120, skip_first=False):
            if self.appear_then_click(ISLAND_POST_SELECT, offset=1):
                self.device.sleep(0.5)
                continue
            if self.appear(ISLAND_SELECT_CHARACTER_CHECK, offset=1):
                if self.select_character(character_list=self.rancher_filter):
                    if not self.confirm_selected_character(f"{product}养殖派遣"):
                        self.back_to_postmanage_from_dispatch()
                        return False
                else:
                    logger.warning(f"[岛屿-渔场] {self._item_cn(product)}养殖派遣无可用角色: {self.rancher_filter}")
                    self.back_to_postmanage_from_dispatch()
                    return False
                continue
            if self.appear(ISLAND_SELECT_PRODUCT_CHECK, offset=1):
                if self.select_product(selection, selection_check):
                    material = self.ensure_select_product_material(
                        item_button=item_config['shop'],
                        required_quantity=required_quantity,
                        shop_check=ISLAND_FRY_SHOP_CHECK,
                        item_name=f"{self._item_cn(product)}鱼苗",
                        tab_check=tab_check,
                        tab_button=tab_button,
                    )
                    if material == MATERIAL_RESTOCKED:
                        continue
                    if material == MATERIAL_INSUFFICIENT:
                        logger.warning(f"[岛屿-渔场] {self._item_cn(product)}鱼苗不足且无法补买，跳过本次养殖")
                        self.back_to_postmanage_from_dispatch()
                        return False
                    if self.direct_production:
                        self.appear_then_click(POST_MAX)
                        confirmed = self.confirm_production_dispatch(product)
                    else:
                        self.device.sleep(0.3)
                        confirmed = self.confirm_post_add_order(f"{product}养殖派遣")
                    if not confirmed:
                        self.back_to_postmanage_from_dispatch()
                        return False
                    break
                else:
                    return self._handle_select_product_failure(product)
        else:
            logger.warning(f"[岛屿-渔场] {self._item_cn(product)}养殖派遣超时")
            self.back_to_postmanage_from_dispatch()
            return False

        if self.direct_production:
            self.open_confirmed_working_post(post_button, product)
        else:
            self.post_open(post_button)
            self.device.sleep(0.5)
            self.device.screenshot()
        # OCR并记录完成时间
        time_work = Duration(ISLAND_WORKING_TIME)
        time_value = time_work.ocr(self.device.image)
        finish_time = current_time() + time_value
        ocr_post_number = Digit(OCR_POST_NUMBER, letter=(57, 58, 60), threshold=100,
                                alphabet='0123456789')
        post_number = ocr_post_number.ocr(self.device.image) or 1
        if post_index < len(self.fishery_times):
            self.fishery_times[post_index] = finish_time

        # 更新岗位作物信息
        for post_id, post_info in self.posts.items():
            if post_info['button'] == post_button:
                post_info['crop'] = product
                post_info['runs'] = post_number
                post_info['state'] = 'working'
                break
        if product in self.to_plant_list:
            removed = self._remove_plant_demand(product, post_number)
            logger.info(f"[岛屿-渔场] 已安排养殖{self._item_cn(product)}扣除补种需求: {removed}/{post_number}")

        # 关闭详情弹窗，防止后续操作被弹窗遮挡
        self.post_close()
        return True

    def _build_fry_quantity_queue(self, products_to_plant, supply_post_counts, default_post_counts):
        """按岗位顺序分配本轮每个渔场岗位需要补足的鱼苗数量。

        Args:
            products_to_plant (list[str]): 待养殖产品队列。
            supply_post_counts (dict): 补库存岗位数映射。
            default_post_counts (dict): 默认产品岗位数映射。

        Returns:
            list[int]: 各岗位目标鱼苗数量队列。
        """
        product_counts = {}
        for product_name in products_to_plant:
            product_counts[product_name] = product_counts.get(product_name, 0) + 1

        product_quantities = {}
        for product, count in product_counts.items():
            total_target, supply_demand, post_capacity = self._planned_fry_target_quantity(
                product, count, supply_post_counts, default_post_counts
            )
            logger.info(
                f"{product}鱼苗补货计划，补种需求{supply_demand}个，排产{count}岗，"
                f"本轮目标{total_target}个，每岗容量{post_capacity}个"
            )
            # 补库存岗位只补剩余需求，默认岗位始终按容量安排。
            remaining = total_target - default_post_counts.get(product, 0) * post_capacity
            quantities = []
            for index in range(count):
                if index < supply_post_counts.get(product, 0):
                    target_quantity = min(post_capacity, max(0, remaining))
                    remaining -= target_quantity
                else:
                    target_quantity = post_capacity
                quantities.append(target_quantity)
            product_quantities[product] = quantities

        quantity_queue = []
        used_counts = {}
        for product in products_to_plant:
            used_index = used_counts.get(product, 0)
            used_counts[product] = used_index + 1
            quantity_queue.append(product_quantities[product][used_index])
        return quantity_queue

    def run(self, ranch_finish_times=None):
        """运行渔场自动化管理主流程。

        首轮巡检并收获鱼获，读取库存，分配空闲岗位补种或默认养殖，
        并计算合并下次运行时间。

        Args:
            ranch_finish_times (list[datetime], optional): 牧场任务的完成时间列表，用于合并调度。

        Raises:
            GameBugError: 遇到游戏内部错误需要重启时抛出。
        """
        self.island_error = False

        # 重置渔场时间追踪列表
        self.fishery_times = [None] * self.fishery_positions

        # 首轮先检查岗位并收取已完成鱼获，确保随后读取的仓库库存包含本轮收获。
        self.goto_postmanage()
        self.post_manage_mode(POST_MANAGE_PRODUCTION)
        self.post_close()

        post_buttons = [
            self.posts['ISLAND_FISHERY_POST1']['button'],
            self.posts['ISLAND_FISHERY_POST2']['button'],
            self.posts['ISLAND_FISHERY_POST3']['button'],
        ]

        post_button_mapping = post_buttons[:self.fishery_positions]

        post_id_to_button = {}
        for i, button in enumerate(post_button_mapping):
            post_id = f'ISLAND_FISHERY_POST{i + 1}'
            post_id_to_button[post_id] = button

        idle_posts = []
        collected_posts = []

        logger.info("[岛屿-渔场] 首轮检查渔场岗位，收取已完成鱼获并记录工作中岗位")
        for i in range(self.fishery_positions):
            post_id = f'ISLAND_FISHERY_POST{i + 1}'
            button = post_id_to_button[post_id]

            if self.decided_lists(button, post_id, i):
                collected_posts.append(post_id)

            if self._post_available_for_dispatch(self.posts[post_id]):
                idle_posts.append({
                    'post_id': post_id,
                    'button': button,
                    'index': i,
                })

        if collected_posts:
            logger.info(f"[岛屿-渔场] 首轮渔场岗位检查已收取完成鱼获: {collected_posts}")
        else:
            logger.info("[岛屿-渔场] 首轮渔场岗位检查没有发现可收取鱼获")

        if self.direct_production:
            self._run_fish_meat_exchange()
            self.goto_postmanage()
            self.post_manage_mode(POST_MANAGE_PRODUCTION)
            self.post_close()
            self.to_plant_list = []
            logger.info("[岛屿-渔场] 直产模式：按配置轮养，跳过鱼获库存扫描")
        else:
            self.check_inventory_and_prepare_list()
            fish_meat_owned = self._run_fish_meat_exchange()
            self._add_fish_meat_demand(fish_meat_owned)
            self._remove_working_fishery_demand()

            logger.info(f"[岛屿-渔场] 渔场库存: {self._inv_cn(self.inventory_counts)}")

            self.goto_postmanage()
            self.post_manage_mode(POST_MANAGE_PRODUCTION)
            self.post_close()

        logger.info(f"[岛屿-渔场] \n空闲岗位统计: {len(idle_posts)}个空闲岗位")

        if not idle_posts:
            logger.info("[岛屿-渔场] 没有空闲岗位，跳过养殖")
        elif self.direct_production:
            self._schedule_direct_fishery(idle_posts)
        else:
            # 确定需要养殖的产品
            products_to_plant, remaining_idle, supply_post_counts = self._build_supply_plant_products(len(idle_posts))
            default_post_counts = {}

            # 继续用剩余空闲岗位满足默认产品岗位数；配置了未知产品时退回黄鳍金枪鱼
            default_fish = self.default_fish if self.default_fish in self.name_to_config else 'yellowfin_tuna'
            already_planted_default = 0
            for i in range(self.fishery_positions):
                post_id = f'ISLAND_FISHERY_POST{i + 1}'
                if self.posts[post_id]['crop'] == default_fish:
                    already_planted_default += 1

            logger.info(f"[岛屿-渔场] 已有{already_planted_default}个岗位养殖了默认产品"
                        f"{self.name_to_config[default_fish]['cn_name']}，配置要求{self.plant_yellowfin_tuna}个")

            need_default = max(0, self.plant_yellowfin_tuna - already_planted_default)

            if remaining_idle > 0 and need_default > 0:
                actual_default = min(remaining_idle, need_default)
                for _ in range(actual_default):
                    products_to_plant.append(default_fish)
                    default_post_counts[default_fish] = default_post_counts.get(default_fish, 0) + 1

            if products_to_plant:
                logger.info(f"[岛屿-渔场] \n需要养殖的产品: {products_to_plant}")
                # 养殖
                for i, post_info in enumerate(idle_posts):
                    if i >= len(products_to_plant):
                        logger.info(f"[岛屿-渔场] 跳过渔场岗位{post_info['post_id']}: 没有需要养殖的产品")
                        continue

                    product_to_plant = products_to_plant[i]
                    # 上一岗可能失败或按现有库存多养，按实际扣减后的需求重算。
                    fry_quantity_queue = self._build_fry_quantity_queue(
                        products_to_plant[i:], supply_post_counts, default_post_counts
                    )
                    required_quantity = fry_quantity_queue[0]
                    if supply_post_counts.get(product_to_plant, 0):
                        supply_post_counts[product_to_plant] -= 1
                    else:
                        default_post_counts[product_to_plant] -= 1
                    if required_quantity <= 0:
                        continue
                    logger.info(f"[岛屿-渔场] 尝试养殖渔场岗位{post_info['post_id']}: {product_to_plant}")

                    success = self.post_plant(
                        post_info['button'],
                        product_to_plant,
                        post_info['index'],
                        required_quantity=required_quantity,
                    )

                    if success:
                        logger.info(f"[岛屿-渔场] 养殖渔场岗位{post_info['post_id']}成功: {product_to_plant}")

        logger.info("[岛屿-渔场] \n渔场管理完成！")


        # 设置下次运行时间：合并牧场和渔场的计时器，取最早的时间
        future_finish = []
        six_hours_later = current_time() + timedelta(hours=6)
        future_finish.append(six_hours_later)
        # 合并牧场的结束时间（如果传入了的话）
        if ranch_finish_times:
            future_finish.extend(ranch_finish_times)
            logger.info(f'[岛屿-渔场] 合并牧场 {len(ranch_finish_times)} 个计时器')
        # === 修复：添加渔场自身的完成时间 ===
        fishery_finish_times = [t for t in self.fishery_times if t is not None]
        if fishery_finish_times:
            future_finish.extend(fishery_finish_times)
            logger.info(f'[岛屿-渔场] 合并渔场 {len(fishery_finish_times)} 个计时器')
        future_finish.sort()
        self.config.task_delay(target=future_finish)
        logger.info(f'[岛屿-渔场] 渔场任务完成，合并后总共 {len(future_finish)} 个计时器，下次运行时间: {future_finish[0]}')

        if self.island_error:
            from module.exception import GameBugError
            raise GameBugError("检测到岛屿ERROR1，需要重启")

    def _schedule_direct_fishery(self, idle_posts):
        candidates = [
            item['name'] for item in self.FISHERY_ITEMS
            if self.fishery_threshold.get(item['name'], 0) > 0
        ]
        default = self.default_fish if self.default_fish in self.name_to_config else 'yellowfin_tuna'
        working = sum(
            post['crop'] == default and post['state'] == 'working' for post in self.posts.values()
        )
        queue = self.direct_slot_plan('fishery', candidates, len(idle_posts), default, self.plant_yellowfin_tuna - working)
        logger.info(f"[岛屿-渔场] 直产队列: {[self._item_cn(product) for product in queue]}")
        failed = set()
        products = iter(queue)
        for post in idle_posts:
            for product in products:
                if product not in failed:
                    break
            else:
                break
            capacity = self.name_to_config[product].get('buy_max', 4) + 1
            if not self.post_plant(post['button'], product, post['index'], required_quantity=capacity):
                failed.add(product)
                self.recover_production_dispatch(product)
