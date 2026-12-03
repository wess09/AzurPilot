"""岛屿矿山与林场模块。

管理矿山和林场的自动化资源采集，包括铜、铝、铁、硫、银等矿产及林木资源。
配置工人筛选与库存管理，支持登录重连与仓库 OCR 数量检测。
"""
from module.island.island import *
from module.island_mine_forest.assets import *
from module.ui.page import *
from module.handler.login import LoginHandler
from module.config.utils import *
from module.island.warehouse import *
from datetime import timedelta
from module.config.time_source import now as current_time


# 矿山与林场岗位生产派遣的最低角色体力（低于该值不派遣，避免体力消耗确认失败）
DISPATCH_STAMINA_MIN = 80


class IslandMineForest(Island,LoginHandler):
    def __init__(self, *args, **kwargs):
        Island.__init__(self, *args, **kwargs)
        self.dispatch_stamina_min = DISPATCH_STAMINA_MIN
        self.worker_filters = {
            'mine': self.config.IslandMine_WorkerFilter,
            'forest': self.config.IslandForest_WorkerFilter,
        }

        # 矿山和林场的库存配置（模仿农田模块的 INVENTORY_CONFIG）
        self.inventory_config = {
            'mine': {
                'filter': 'mine',
                'items': [
                    {'name': 'Copper', 'template': TEMPLATE_COPPER, 'selection': SELECT_COPPER, 'selection_check': SELECT_COPPER_CHECK},
                    {'name': 'Aluminium', 'template': TEMPLATE_ALUMINIUM, 'selection': SELECT_ALUMINIUM, 'selection_check': SELECT_ALUMINIUM_CHECK},
                    {'name': 'Iron', 'template': TEMPLATE_IRON, 'selection': SELECT_IRON, 'selection_check': SELECT_IRON_CHECK},
                    {'name': 'Sulphur', 'template': TEMPLATE_SULPHUR, 'selection': SELECT_SULPHUR, 'selection_check': SELECT_SULPHUR_CHECK},
                    {'name': 'Silver', 'template': TEMPLATE_SILVER, 'selection': SELECT_SILVER, 'selection_check': SELECT_SILVER_CHECK},
                    # 煤炭仓库按文字识别，不需要仓库模板
                    {'name': 'Coal', 'template': None, 'selection': SELECT_COAL, 'selection_check': SELECT_COAL_CHECK},
                ]
            },
            'forest': {
                'filter': 'forest',
                'items': [
                    {'name': 'Elegant', 'template': TEMPLATE_ELEGANT, 'selection': SELECT_ELEGANT, 'selection_check': SELECT_ELEGANT_CHECK},
                    {'name': 'Practical', 'template': TEMPLATE_PRACTICAL, 'selection': SELECT_PRACTICAL, 'selection_check': SELECT_PRACTICAL_CHECK},
                    {'name': 'Selected', 'template': TEMPLATE_SELECTED, 'selection': SELECT_SELECTED, 'selection_check': SELECT_SELECTED_CHECK},
                    # 自然之木仓库按文字识别，不需要仓库模板
                    {'name': 'Raw', 'template': None, 'selection': SELECT_RAW_TIMBER, 'selection_check': SELECT_RAW_TIMBER_CHECK},
                ]
            }
        }

    # 产物配置（选角色/选产物/检测用，模仿农田 name_to_config）
    PRODUCT_CONFIGS = {
        "Copper": (SELECT_COPPER, SELECT_COPPER_CHECK, POST_COPPER),
        "Aluminium": (SELECT_ALUMINIUM, SELECT_ALUMINIUM_CHECK, POST_ALUMINIUM),
        "Iron": (SELECT_IRON, SELECT_IRON_CHECK, POST_IRON),
        "Sulphur": (SELECT_SULPHUR, SELECT_SULPHUR_CHECK, POST_SULPHUR),
        "Silver": (SELECT_SILVER, SELECT_SILVER_CHECK, POST_SILVER),
        "Coal": (SELECT_COAL, SELECT_COAL_CHECK, POST_COAL),
        "Elegant": (SELECT_ELEGANT, SELECT_ELEGANT_CHECK, POST_ELEGANT),
        "Practical": (SELECT_PRACTICAL, SELECT_PRACTICAL_CHECK, POST_PRACTICAL),
        "Selected": (SELECT_SELECTED, SELECT_SELECTED_CHECK, POST_SELECTED),
        "Raw": (SELECT_RAW_TIMBER, SELECT_RAW_TIMBER_CHECK, POST_RAW_TIMBER),
    }

    # 每岗产 4 个
    UNITS_PER_RUN = 4
    # 每次产量不是 4 个的产物（煤炭每次 8 个，见游戏数据 401001）
    PRODUCT_UNITS = {'Coal': 8, 'Raw': 8}
    # 各产物的最大生产次数（实用之木9次，铜矿12次，铁矿8次，其他5次）
    PRODUCT_MAX_RUNS = {
        # 矿山
        'Copper': 12, 'Aluminium': 5, 'Iron': 8,
        'Sulphur': 5, 'Silver': 5, 'Coal': 12,
        # 林场
        'Elegant': 5, 'Practical': 9, 'Selected': 5, 'Raw': 12,
    }


    # 仓库文字识别区域：基坐标 (300,258,408,289)，每项右移 142px
    # y 范围 258~289 以完整捕获中文文字（测试确认 y=261~283 为最佳识别区域）
    OCR_TEXT_BASE = (300, 258, 408, 289)
    OCR_TEXT_DELTA = 142
    # 数字区域：使用 WarehouseOCR 网格的相对偏移 (45, 90, 99, 110)
    # 网格原点 (301,150)，列间距 142px
    WAREHOUSE_GRID_ORIGIN = (301, 150)
    WAREHOUSE_GRID_DELTA = (142, 167)
    NUMBER_REL = (45, 90, 99, 110)

    def _get_threshold(self, product_name):
        """获取指定产品的最低库存阈值"""
        mine_products = ['Copper', 'Aluminium', 'Iron', 'Sulphur', 'Silver', 'Coal']
        forest_products = ['Elegant', 'Practical', 'Selected', 'Raw']
        if product_name in mine_products:
            return getattr(self.config, f'IslandMine_Min{product_name}', 0)
        elif product_name in forest_products:
            return getattr(self.config, f'IslandForest_Min{product_name}', 0)
        return 0

    def _units_per_run(self, product_name):
        """产物每次生产的数量。"""
        return self.PRODUCT_UNITS.get(product_name, self.UNITS_PER_RUN)

    @staticmethod
    def _post_available_for_dispatch(post_info):
        """只有检测后处于空闲状态的岗位才可在本轮派遣。"""
        return post_info.get('state') == 'idle'

    # ==================== 仓库检测（OCR 文字识别物品，再用 Digit 读数量） ====================
    # 所有可识别物品的名称映射（矿山 + 林场）
    # OCR 可能识别不完全，每个物品提供多个可能的名称；
    # 国际服仓库显示英文名，且识别区域较窄，木材名称只取首个单词
    ITEM_CN_NAMES = {
        'Copper': ['铜矿', 'Copper'],
        'Aluminium': ['铝矿', 'Bauxite'],
        'Iron': ['铁矿', 'Iron'],
        'Sulphur': ['硫磺', '硫矿', 'Sulfur'],
        'Silver': ['银矿', 'Silver'],
        'Coal': ['煤炭', 'Coal'],
        'Practical': ['实用之木', '实用之本', 'Workable'],
        'Selected': ['精选之木', '精选之本', 'Premium'],
        'Elegant': ['典雅之木', '典雅之本', 'Elegant'],
        'Raw': ['自然之木', 'Raw', 'Timber'],
    }

    def warehouse_inventory(self, category):
        """
        获取仓库库存。
        扫描仓库网格所有 6 个位置：
        1. OCR 读取每个位置的中文文字确定物品
        2. 匹配到后读取对应图标右下角的数字
        3. 仓库内物品顺序不固定，缺省项数量记为 0
        """
        config = self.inventory_config[category]
        self.warehouse_filter(config['filter'])
        image = self.device.screenshot()

        # 初始化所有物品数量为 0
        results = {item['name']: 0 for item in config['items']}

        # 扫描所有 6 个网格位置（物品顺序不固定）
        for idx in range(6):
            # 文字识别区域
            tx1 = self.OCR_TEXT_BASE[0] + idx * self.OCR_TEXT_DELTA
            ty1 = self.OCR_TEXT_BASE[1]
            tx2 = self.OCR_TEXT_BASE[2] + idx * self.OCR_TEXT_DELTA
            ty2 = self.OCR_TEXT_BASE[3]
            text_area = (tx1, ty1, tx2, ty2)
            text_btn = Button(area=text_area, color=(), button=text_area, name=f'TEXT_POS{idx}')
            ocr = Ocr(text_btn, lang='ppocr_v6')
            text = ocr.ocr(image)

            if not text:
                # 空位，跳过
                continue

            # 匹配识别到的文字与已知物品名
            matched_name = None
            for name, cn_names in self.ITEM_CN_NAMES.items():
                for cn_name in cn_names:
                    if cn_name in text:
                        matched_name = name
                        break
                if matched_name:
                    break

            if matched_name is None:
                logger.info(f"[岛屿-矿山林场]   pos{idx}: 识别到'{text}' → 无法匹配已知物品，跳过")
                continue

            # 只统计当前分类的物品
            if matched_name not in results:
                continue

            # 读取数字区域
            cx = self.WAREHOUSE_GRID_ORIGIN[0] + idx * self.WAREHOUSE_GRID_DELTA[0]
            cy = self.WAREHOUSE_GRID_ORIGIN[1]  # 第 0 行
            nx1 = cx + self.NUMBER_REL[0]
            ny1 = cy + self.NUMBER_REL[1]
            nx2 = cx + self.NUMBER_REL[2]
            ny2 = cy + self.NUMBER_REL[3]
            num_area = (nx1, ny1, nx2, ny2)
            num_btn = Button(area=num_area, color=(), button=num_area, name=f'NUM_{matched_name}')
            digit = Digit(num_btn, letter=(255, 255, 255), threshold=200, alphabet='0123456789')
            count = digit.ocr(image)
            results[matched_name] = count if count else 0
            logger.info(f"  pos{idx}: {self._item_cn(matched_name)}({text.strip()}) = {results[matched_name]}")

        return results

    def check_inventory_and_prepare_lists(self):
        """
        检查仓库库存 + 生产中数量，返回需要生产的产物及缺口数量。
        返回 {'mine': [need1, ...], 'forest': [need1, ...]}
        同时设置 self.needs_count = {(category, product): count_needed}
        """
        needs = {'mine': [], 'forest': []}
        self.needs_count = {}

        for category in ['mine', 'forest']:
            inventory = self.warehouse_inventory(category)
            for item in self.inventory_config[category]['items']:
                name = item['name']
                warehouse_count = inventory.get(name, 0)

                # 加上已在生产中的数量（生产中的岗位 × 每岗4个）
                in_production = 0
                post_ids = self.mine_post_ids if category == 'mine' else self.forest_post_ids
                for pid in post_ids:
                    if self.posts.get(pid, {}).get('crop') == name:
                        runs = self.posts.get(pid, {}).get('runs', 0)
                        in_production += runs * self._units_per_run(name)

                effective_count = warehouse_count + in_production
                threshold = self._get_threshold(name)
                if effective_count < threshold:
                    needs[category].append(name)
                    need_count = threshold - effective_count
                    self.needs_count[(category, name)] = need_count
                    logger.info(f"[岛屿-矿山林场]   {self._item_cn(name)}: 仓库{warehouse_count}+生产中{in_production}={effective_count} < {threshold} → 缺 {need_count}")
                else:
                    logger.info(f"[岛屿-矿山林场]   {self._item_cn(name)}: 仓库{warehouse_count}+生产中{in_production}={effective_count} ≥ {threshold} → 不缺")
            # 库存最少的产物排最前，轮转分配时优先补足
            needs[category].sort(key=lambda name: inventory.get(name, 0))

        needs_cn = {cat: [self._item_cn(x) for x in names] for cat, names in needs.items()}
        logger.info(f"[岛屿-矿山林场] 需要生产的产物: {needs_cn}")
        return needs

    # ==================== 岗位检测（模仿农田 decided_lists） ====================
    def post_plant_check(self, category):
        """检测当前打开的岗位正在生产什么产物"""
        for item in self.inventory_config[category]['items']:
            name = item['name']
            if name in self.PRODUCT_CONFIGS:
                _, _, post_check = self.PRODUCT_CONFIGS[name]
                if post_check is not None and self.appear(post_check):
                    return name
        return None

    def _record_working_post(self, post_id, category, time_var_name):
        """记录当前岗位的生产状态、剩余次数和完成时间。"""
        product_name = self.post_plant_check(category)
        if product_name:
            self.posts[post_id]['crop'] = product_name
        else:
            self.posts[post_id]['crop'] = None
        self.posts[post_id]['state'] = 'working'

        ocr_post_number = Digit(OCR_POST_NUMBER, letter=(57, 58, 60), threshold=100,
                                alphabet='0123456789')
        number = ocr_post_number.ocr(self.device.image)
        self.posts[post_id]['runs'] = number if number else 0
        logger.info(f"[岛屿-矿山林场]   {post_id}: 正在生产 {product_name or '未知'}，剩余 {self.posts[post_id]['runs']} 次")

        time_work = Duration(ISLAND_WORKING_TIME)
        time_value = time_work.ocr(self.device.image)
        finish_time = current_time() + time_value if time_value is not None else None
        setattr(self, time_var_name, finish_time)

    # 收取后岗位详情可能在「获得物品」弹窗关闭后才重新出现；
    # 等待它显示空闲或工作中，避免下一个岗位误读到这个仍在屏幕上的旧弹窗
    POST_STATE_SETTLE_SECONDS = 3

    def _settle_post_state_after_collect(self):
        """收取产物后等待岗位详情稳定显示空闲或工作中。

        实机 EN（30/11、01/12）：收取后状态短暂无法识别，随后的 post_close 在弹窗重现前返回，
        下一个岗位的 post_open 直接认领了这个旧弹窗（未点击目标岗位），把有完成产物的岗位记为空闲，
        之后派遣时一直等待选角色界面直到卡死重启。

        Returns:
            bool: 是否识别到空闲或工作中状态。
        """
        for _ in self.loop(timeout=self.POST_STATE_SETTLE_SECONDS, skip_first=False):
            if self.appear(ISLAND_POST_SELECT, offset=1) or self.appear(ISLAND_WORKING):
                return True
            if self.appear(ISLAND_GET, offset=30):
                self.device.click(ISLAND_POST_SAFE_AREA)
                continue
        return False

    def collect_and_detect_post(self, post_button, post_id, category, time_var_name):
        """
        打开岗位，收获已完成产物，并检测当前状态。
        一次打开完成收获+检测，避免重复开岗。
        对工作中岗位，读取生产次数用于后续计算防止多产。
        """
        collected = False
        self.post_close()
        if not self.post_open(post_button):
            return False
        self.device.screenshot()
        was_complete = self.appear(ISLAND_WORK_COMPLETE, offset=1)

        if was_complete or self.appear(POST_GET, offset=(50, 0)):
            # 已完成或工作中产物可收 → 先收取，再复检岗位状态
            if not self.post_get_stay() and self.direct_production:
                self.recover_production_dispatch(post_id)
                return False
            collected = True
            self._settle_post_state_after_collect()
            idle = self.appear(ISLAND_POST_SELECT, offset=1)
            if idle and (not self.direct_production or self.direct_post_is_idle()):
                self.posts[post_id]['crop'] = None
                self.posts[post_id]['runs'] = 0
                self.posts[post_id]['state'] = 'idle'
                setattr(self, time_var_name, None)
                logger.info(f"[岛屿-矿山林场]   {post_id}: 收获完成，空闲")
            elif self.appear(ISLAND_WORKING):
                self._record_working_post(post_id, category, time_var_name)
            else:
                if was_complete and not self.direct_production:
                    self.posts[post_id]['crop'] = None
                    self.posts[post_id]['runs'] = 0
                    self.posts[post_id]['state'] = 'idle'
                    setattr(self, time_var_name, None)
                    logger.warning(f"[岛屿-矿山林场]   {post_id}: 收取后状态未识别，按收取前完成态视为空闲")
                else:
                    self.posts[post_id]['crop'] = 'unknown'
                    self.posts[post_id]['runs'] = 0
                    self.posts[post_id]['state'] = 'working'
                    logger.warning(f"[岛屿-矿山林场]   {post_id}: 岗位状态未识别，按工作中处理")

        elif self.appear(ISLAND_WORKING):
            # 正在工作 → 检测产物
            self._record_working_post(post_id, category, time_var_name)

        elif self.appear(ISLAND_POST_SELECT, offset=1):
            # 空闲
            self.posts[post_id]['crop'] = None
            self.posts[post_id]['runs'] = 0
            self.posts[post_id]['state'] = 'idle'
            setattr(self, time_var_name, None)
            logger.info(f"[岛屿-矿山林场]   {post_id}: 空闲")

        self.post_close()
        return collected

    # ==================== 设置生产（模仿农田 post_plant，去掉选种） ====================
    # 产物图标（铜/铝/铁/银等）形状高度相似：实测相邻矿石的亮度相似度可达
    # 0.88~0.97（铝模板在铜画面上 0.959、铁模板在铜画面上 0.972），
    # 所以模板命中后必须再验一次颜色，实测这些错误命中的颜色差为 17~40，
    # 用阈值 10 可以稳定拦下。
    PRODUCT_CONFIRM_OFFSET = 20
    PRODUCT_CONFIRM_SIMILARITY = 0.85
    PRODUCT_CONFIRM_THRESHOLD = 10

    def is_product_confirmed(self, category, product):
        """确认右侧产物图标是否为指定产物：模板命中后再验一次颜色。

        Args:
            category (str): 区域类型，'mine' 或 'forest'。
            product (str): 目标产物名称。

        Returns:
            bool: 右侧图标是否为该产物。
        """
        check = None
        for item in self.inventory_config[category]['items']:
            if item['name'] == product:
                check = item.get('selection_check')
                break
        if check is None:
            return False

        # 用最新画面复核，避免沿用滑动/点击前的旧截图
        self.device.screenshot()
        return self.match_template_color(
            check,
            offset=self.PRODUCT_CONFIRM_OFFSET,
            similarity=self.PRODUCT_CONFIRM_SIMILARITY,
            threshold=self.PRODUCT_CONFIRM_THRESHOLD,
        )

    def post_plant(self, post_button, product, category, time_var_name, need_count=None):
        """
        设置岗位生产（模仿农田 post_plant，去掉买种子步骤）。
        按缺口数量计算生产次数，避免浪费。
        """
        self.post_close()
        if not self.post_open(post_button):
            return False
        self.device.screenshot()
        if self.direct_production and not self.direct_post_is_idle():
            self.post_close()
            return False

        # 获取该产物的选择按钮和确认检测按钮
        selection = None
        selection_check = None
        for item in self.inventory_config[category]['items']:
            if item['name'] == product:
                selection = item['selection']
                selection_check = item['selection_check']
                break

        # 计算需要生产多少单位
        max_runs = self.PRODUCT_MAX_RUNS.get(product, 5)
        units_per_run = self._units_per_run(product)
        max_units = max_runs * units_per_run
        if need_count and need_count > 0:
            # 每岗最少 1 次，不超过该产物最大次数
            runs = max(1, min(max_runs, -(-need_count // units_per_run)))  # ceil 除法
            target_units = runs * units_per_run
        else:
            runs = max_runs
            target_units = max_units  # 默认满产
        logger.info(f"[岛屿-矿山林场]   {self._item_cn(product)}: 缺 {need_count or '满产'} 单位，安排 {runs}/{max_runs} 次生产 ({target_units} 单位)")

        # 状态循环统一交给 self.loop 管理超时，避免识别失败时无限重试卡死
        collect_attempts = 0
        for _ in self.loop(timeout=120, skip_first=False):
            if self.appear_then_click(ISLAND_POST_SELECT, offset=1):
                continue

            # 记为空闲的岗位实际有完成产物或仍在生产时，不能等待选角色界面直到卡死：
            # 完成产物先收取（最多两次）再按收取后的状态继续，生产中则跳过该岗位。
            # 只在岗位详情弹窗上判断，选角色/选产物界面不参与
            detail = self.appear(ISLAND_POST_CHECK, offset=1) or self.appear(ISLAND_POST_VACANT_CHECK, offset=1)
            if detail and (self.appear(ISLAND_WORK_COMPLETE, offset=1) or self.appear(POST_GET, offset=(50, 0))):
                if collect_attempts >= 2:
                    logger.warning(f"[岛屿-矿山林场] {self._item_cn(product)} 岗位产物收取未完成，跳过该岗位")
                    self.post_close()
                    return False
                collect_attempts += 1
                logger.warning("[岛屿-矿山林场] 派遣岗位实际有完成产物，先收取")
                self.post_get_stay()
                self._settle_post_state_after_collect()
                continue
            if detail and self.appear(ISLAND_WORKING):
                logger.warning("[岛屿-矿山林场] 派遣岗位实际正在生产，跳过该岗位")
                self.post_close()
                return False

            if self.appear(ISLAND_SELECT_CHARACTER_CHECK, offset=1):
                character_filter = self.worker_filters.get(category, "WorkerJuu")
                if self.select_character(character_list=character_filter):
                    if not self.confirm_selected_character(f"{product}生产派遣"):
                        self.back_to_postmanage_from_dispatch()
                        return False
                else:
                    logger.warning(f"[岛屿-矿山林场] {self._item_cn(product)}生产派遣无可用角色: {character_filter}")
                    self.back_to_postmanage_from_dispatch()
                    return False
                continue

            if self.appear(ISLAND_SELECT_PRODUCT_CHECK, offset=1):
                if selection is None:
                    logger.warning(f"[岛屿-矿山林场] 产物 {self._item_cn(product)} 缺少选择按钮资源，跳过该岗位")
                    self.back_to_postmanage_from_dispatch()
                    return False

                if selection_check is None:
                    # 没有确认模板时按原行为直接点击固定位置
                    self.device.click(selection)
                    self.device.sleep(0.3)
                    selected = True
                else:
                    # 统一走框架的产物选择逻辑：模板匹配定位后点击，找不到则滑动列表继续搜索。
                    # 记录坐标会随列表滚动/版本变化失效，固定坐标点击容易选错产物。
                    framework_selected = self.select_product(selection, selection_check)
                    # 图标相近时框架的形状匹配可能命中相邻产物，这里取最新画面再验一次颜色
                    selected = self.is_product_confirmed(category, product)
                    if framework_selected and not selected:
                        logger.warning(
                            f"[岛屿-矿山林场] 产物 {self._item_cn(product)} 颜色复核未通过，判定为未选中"
                        )
                    elif selected and not framework_selected:
                        logger.info(
                            f"[岛屿-矿山林场] 产物 {self._item_cn(product)} 已通过颜色复核，按已选中处理"
                        )
                if not selected:
                    logger.warning(f"[岛屿-矿山林场] 产物 {self._item_cn(product)} 选择失败，跳过该岗位")
                    self.back_to_postmanage_from_dispatch()
                    return False

                # 设置生产数量
                if runs == max_runs:
                    # 满产直接用 POST_MAX
                    if self.direct_production:
                        self.appear_then_click(POST_MAX)
                    else:
                        self.device.click(POST_MAX)
                        self.device.sleep(0.3)
                elif runs > 1:
                    # 默认1次，用 POST_ADD_ONE_A/B/C 轮转增加次数
                    self.post_add_one(runs - 1, interval=0.1)
                # runs == 1 时默认就是1次，不用操作
                if self.direct_production:
                    if not self.confirm_production_dispatch(product):
                        return False
                else:
                    self.device.click(POST_ADD_ORDER)
                    self.device.sleep(0.5)
                break
        else:
            logger.warning(f"[岛屿-矿山林场] {self._item_cn(product)} 生产派遣超时，跳过该岗位")
            self.back_to_postmanage_from_dispatch()
            return False

        # 重新打开 → 记录时间
        if self.direct_production:
            self.open_confirmed_working_post(post_button, product)
        else:
            self.post_open(post_button)
            self.device.sleep(0.3)
            self.device.screenshot()
        time_work = Duration(ISLAND_WORKING_TIME)
        time_value = time_work.ocr(self.device.image)
        finish_time = current_time() + time_value
        setattr(self, time_var_name, finish_time)

        # 更新岗位记录
        for pid, pinfo in self.posts.items():
            if pinfo['button'] == post_button:
                pinfo['crop'] = product
                pinfo['state'] = 'working'
                break

        # 关闭详情弹窗，防止后续滑动/操作被弹窗遮挡
        self.post_close()
        return True

    # ==================== 主运行流程 ====================
    def run(self):
        """
        流程：
          1. 初始化岗位信息，进入管理 → 收获 + 检测所有岗位（一次遍历）
          2. 退出管理，去仓库检查库存
          3. 回到管理 → 分配空闲岗位
          4. 执行生产
        """
        self.island_error = False

        # ===== 读取岗位数量 =====
        mine_positions = self.config.IslandMine_Positions
        forest_positions = self.config.IslandForest_Positions

        # ===== 初始化岗位信息 =====
        self.posts = {}
        MINE_POST_BUTTONS = [ISLAND_MINE_POST1, ISLAND_MINE_POST2, ISLAND_MINE_POST3, ISLAND_MINE_POST4]
        FOREST_POST_BUTTONS = [ISLAND_FOREST_POST1, ISLAND_FOREST_POST2, ISLAND_FOREST_POST3, ISLAND_FOREST_POST4]
        self.time_vars = {'mine': [None] * mine_positions, 'forest': [None] * forest_positions}

        self.mine_post_ids = []
        for i in range(mine_positions):
            pid = f'ISLAND_MINE_POST{i + 1}'
            self.mine_post_ids.append(pid)
            self.posts[pid] = {'button': MINE_POST_BUTTONS[i], 'crop': None, 'runs': 0, 'state': 'unknown'}

        self.forest_post_ids = []
        for i in range(forest_positions):
            pid = f'ISLAND_FOREST_POST{i + 1}'
            self.forest_post_ids.append(pid)
            self.posts[pid] = {'button': FOREST_POST_BUTTONS[i], 'crop': None, 'runs': 0, 'state': 'unknown'}

        # ===== 步骤1：进入管理 → 收获 + 检测所有岗位 =====
        logger.info("[岛屿-矿山林场] 进入管理页面，收获已完成产物并检测岗位状态")
        self.goto_postmanage()
        self.post_manage_mode(POST_MANAGE_PRODUCTION)
        self.post_close()
        # 回顶部（滑动距离不够时自动补滑，直到列表首行岗位出现）
        self.post_manage_swipe_to_top()

        # 矿山（在上方可见）
        collected_posts = []
        for pid in self.mine_post_ids:
            info = self.posts[pid]
            time_var = f'time_{pid}'
            setattr(self, time_var, None)
            if self.collect_and_detect_post(info['button'], pid, 'mine', time_var):
                collected_posts.append(pid)

        # 滑动到林场
        self.device.sleep(1)
        self.post_manage_down_swipe(600)
        self.device.sleep(0.5)

        # 林场
        for pid in self.forest_post_ids:
            info = self.posts[pid]
            time_var = f'time_{pid}'
            setattr(self, time_var, None)
            if self.collect_and_detect_post(info['button'], pid, 'forest', time_var):
                collected_posts.append(pid)

        if collected_posts:
            logger.info(f"[岛屿-矿山林场] 首轮岗位检查已收取完成产物: {collected_posts}")
        else:
            logger.info("[岛屿-矿山林场] 首轮岗位检查没有发现可收取产物")

        # ===== 步骤2：退出管理 → 去仓库检查库存 =====
        if self.direct_production:
            logger.info("[岛屿-矿山林场] 直产模式：按配置轮采，跳过仓库扫描")
        else:
            logger.info("[岛屿-矿山林场] 退出管理，检查仓库库存")
            self.ui_goto(page_island_management)
            needs = self.check_inventory_and_prepare_lists()
            self.goto_postmanage()
            self.post_manage_mode(POST_MANAGE_PRODUCTION)
            self.post_close()

        # ===== 步骤3：分配空闲岗位 =====
        # 找出空闲岗位（crop == None）
        idle_posts = {'mine': [], 'forest': []}
        for category, post_ids in [('mine', self.mine_post_ids), ('forest', self.forest_post_ids)]:
            for pid in post_ids:
                if self._post_available_for_dispatch(self.posts[pid]):
                    idle_posts[category].append(pid)

        logger.info(f"[岛屿-矿山林场] 空闲岗位: 矿山 {len(idle_posts['mine'])} 个, 林场 {len(idle_posts['forest'])} 个")

        # 产物有缺口的先分配（库存最少优先轮转），剩下的默认
        all_to_plant = {'mine': [], 'forest': []}
        for category in ['mine', 'forest']:
            idle_count = len(idle_posts[category])
            default_product, default_count = self._default_collection(category)
            if self.direct_production:
                products = [item['name'] for item in self.inventory_config[category]['items']]
                thresholds = {product: self._get_threshold(product) for product in products}
                enabled = [product for product in products if thresholds[product] > 0]
                working = sum(
                    self.posts[pid]['crop'] == default_product and self.posts[pid]['state'] == 'working'
                    for pid in (self.mine_post_ids if category == 'mine' else self.forest_post_ids)
                )
                queue = self.direct_slot_plan(category, enabled, idle_count, default_product, default_count - working)
                all_to_plant[category] = [(product, thresholds[product] or None) for product in queue]
                continue

            # needs 中属于该分类的产物（已按库存升序）
            cat_needs = needs.get(category, [])

            # 计算每个缺口产物需要的岗位数（每岗最多 max_runs * 每次产量 单位）
            remaining_need = {
                name: self.needs_count.get((category, name), 0)
                for name in cat_needs
            }
            posts_needed = {}
            for name in cat_needs:
                max_units_per_post = self.PRODUCT_MAX_RUNS.get(name, 5) * self._units_per_run(name)
                posts_needed[name] = max(1, -(-remaining_need[name] // max_units_per_post))
            assigned = {name: 0 for name in cat_needs}

            # 按库存升序轮转分配岗位（如 A B C A B ...），每个缺口产物至少一岗，
            # 岗位充足时继续补最少的产物，直到岗位用完或所有缺口产物岗位需求满足
            idx = 0
            while len(all_to_plant[category]) < idle_count and \
                    any(assigned[n] < posts_needed[n] for n in cat_needs):
                name = cat_needs[idx % len(cat_needs)]
                if assigned[name] < posts_needed[name]:
                    max_units_per_post = self.PRODUCT_MAX_RUNS.get(name, 5) * self._units_per_run(name)
                    post_need = min(remaining_need[name], max_units_per_post)
                    remaining_need[name] -= post_need
                    assigned[name] += 1
                    all_to_plant[category].append((name, post_need))
                idx += 1

            # 所有缺口产物岗位需求满足后，剩余空闲 → 按配置分配默认产物
            remaining = idle_count - len(all_to_plant[category])
            # MineSilver / CutElegant（配置名沿用）：几个空闲岗位生产默认产物，其余空着。
            # 默认产物由 DefaultOre / DefaultWood 选择，未知值退回银矿 / 典雅之木
            for _ in range(min(default_count, remaining)):
                all_to_plant[category].append((default_product, None))

            if all_to_plant[category]:
                logger.info(
                    f"[岛屿-矿山林场] {category} 需要种植: "
                    f"{[(p, n) for p, n in all_to_plant[category]]}"
                )

        # ===== 步骤4：执行种植（无需买种子） =====
        if any(all_to_plant.values()):
            # 先回到顶部（矿山可见）
            self.post_manage_swipe_to_top()
            self.device.sleep(0.5)

            # 处理矿山
            self._schedule_collection('mine', idle_posts['mine'], all_to_plant['mine'])

            # 滑动到林场
            self.device.sleep(1)
            self.post_manage_down_swipe(600)
            self.device.sleep(0.5)

            # 处理林场
            self._schedule_collection('forest', idle_posts['forest'], all_to_plant['forest'])

        # ===== 收集完成时间 =====
        future_finish = []
        for category in ['mine', 'forest']:
            post_ids = self.mine_post_ids if category == 'mine' else self.forest_post_ids
            for pid in post_ids:
                time_var = f'time_{pid}'
                ft = getattr(self, time_var, None)
                if ft is not None:
                    future_finish.append(ft)

        six_hours_later = current_time() + timedelta(hours=6)
        future_finish.append(six_hours_later)
        future_finish.sort()
        self.config.task_delay(target=future_finish)
        logger.info(f'[岛屿-矿山林场] 下次运行时间: {future_finish[0]}')

        if self.island_error:
            from module.exception import GameBugError
            raise GameBugError("检测到岛屿ERROR1，需要重启")

    def _default_collection(self, category):
        items = {item['name'] for item in self.inventory_config[category]['items']}
        if category == 'mine':
            product = self.config.IslandMine_DefaultOre
            return (product if product in items else 'Silver'), self.config.IslandMine_MineSilver
        product = self.config.IslandForest_DefaultWood
        return (product if product in items else 'Elegant'), self.config.IslandForest_CutElegant

    def _schedule_collection(self, category, posts, orders):
        failed = set()
        usable_orders = iter(orders)
        for post_id in posts:
            for product, need_count in usable_orders:
                if product not in failed:
                    break
            else:
                return
            logger.info(f"[岛屿-矿山林场] {post_id}: 安排{self._item_cn(product)}")
            success = self.post_plant(self.posts[post_id]['button'], product, category, f'time_{post_id}', need_count)
            if self.direct_production and not success:
                failed.add(product)
                self.recover_production_dispatch(product)
