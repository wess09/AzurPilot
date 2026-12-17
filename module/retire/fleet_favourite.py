"""候补舰队耗尽后，从常用中选择未编队的舰船，不更改常用标记。"""

from collections import Counter
from copy import deepcopy

from module.equipment.assets import EQUIPMENT_CODE_ENTRANCE
from module.exception import FleetManagementError
from module.ocr.ocr import Ocr
from module.os.ship_exp import ShipLevel
from module.awaken.assets import OCR_SHIP_LEVEL, OCR_SHIP_EXP
from module.retire.assets import DOCK_CHECK
from module.retire.fleet_management import position_button
from module.retire.fleet_training import FleetTrainingReader, TrainingExp, training_level
from module.retire.scanner import StatusScanner
from module.runtime.fleet_formation import FormationDockScanner
from module.runtime.fleet_training import completed, excluded
from module.ui.page import page_dock, page_fleet


class FavouriteScanner(FormationDockScanner):
    def __init__(self, *, resolve_portrait=None):
        super().__init__(fleets={0})
        self.resolve_portrait = resolve_portrait
        self.status = StatusScanner()
        self.status_text = Ocr((0, 0, 138, 30), lang='ppocr_v6', name='常用舰船占用状态')

    def scan(self, image, **kwargs):
        cards = super().scan(image, **kwargs)
        for card in cards:
            ship = card.ship
            if (self.resolve_portrait is not None and card.fleet == 0 and ship.get('level')
                    and ship.get('raw_name')):
                identity = self.resolve_portrait(image, card.x, card.y, ship['raw_name'])
                if identity:
                    ship.update(name=identity, review=False, portrait_name=identity)
            if card.fleet != 0 or ship.get('review'):
                ship['busy'] = True
                continue
            pixels = image[card.y:card.y + 204, card.x:card.x + 138]
            # 大世界使用横向文字条，不带普通1至6队徽标，也必须排除。
            text = self.status_text.ocr([pixels[132:162]], direct_ocr=True)
            card.ship['busy'] = (self.status._match(pixels) != 'free'
                                 or any(word in str(text) for word in ('作战', '委托', '编队', '训练', '演习')))
        return cards


class FavouriteShips(FleetTrainingReader):
    def __init__(self, manager):
        if manager.config.SERVER != 'cn':
            raise FleetManagementError('船坞候补当前仅支持国服1280×720布局')
        super().__init__(manager)

    def _pages(self, *, normal_dock=False):
        return self.manager._dock_pages(FavouriteScanner(), max_rows=float('inf'), normal_dock=normal_dock)

    def _scan(self, *, normal_dock=False):
        merged = []
        for _, merged in self._pages(normal_dock=normal_dock):
            pass
        return [dict(card.ship, fleet=card.fleet) for card, _ in merged]

    def _locate(self, name, *, normal_dock=False, level=None):
        for cards, _ in self._pages(normal_dock=normal_dock):
            matches = [card for card in cards if card.fleet == 0 and card.ship.get('name') == name
                       and not card.ship.get('busy') and not card.ship.get('review')
                       and (level is None or card.ship.get('level') == level)]
            if len(matches) > 1:
                raise FleetManagementError('常用候补存在同名舰船，无法唯一确认，不执行换船')
            if matches:
                card = matches[0]
                return position_button((card.x + 20, card.y + 40, card.x + 115, card.y + 145), '常用候补舰船')
        raise FleetManagementError('未能重新确认未编队常用候补，不执行换船')

    def _profile(self, ship, targets):
        values = {}
        if 'level' in targets:
            level_reader = ShipLevel(OCR_SHIP_LEVEL, name='常用培养等级')
            exp_reader = TrainingExp(OCR_SHIP_EXP, name='常用培养经验')
            previous = None
            for _ in self.loop(skip_first=False, timeout=8):
                if self.appear(EQUIPMENT_CODE_ENTRANCE):
                    level = level_reader.ocr(self.device.image)
                    exp = exp_reader.ocr(self.device.image) if level > 0 else None
                    if level == ship['level'] and (level, exp) == previous:
                        values.update(level=training_level(level, exp), display_level=level, exp=exp)
                        break
                    previous = level, exp
            if 'level' not in values:
                raise FleetManagementError('常用候补等级未能从两张新截图确认，不执行换船')
        if 'affinity' in targets:
            values['affinity'] = self._affinity()
        return values

    def find(self, fleet, slot, targets, records, *, needed=0, reserved=(), observe=None, target=None):
        """从常用或指定台账候选中选择，前后排沿用目标舰位限制；培养数据在详情实读。

        Pages:
            in: 编队或舰队详情
            out: 编队页
        """
        normal = bool(targets)
        self.manager.finish_rotation()
        self.manager.fleet_enter(fleet)
        # 普通船坞不显示心情；先在选船页核实心情和占用，再去普通船坞读取培养详情。
        self.manager.prepare_rotation(fleet, slots=[slot], scan=False)
        self.manager.dock_favourite_set(target is None)
        if target is not None:
            self.manager.dock_filter_set(sort='level', reset_index=True, **target['_dock_filters'])
        try:
            entries = self._scan()
            profile_ready = False
            counts = Counter(ship.get('name') for ship in entries)
            formation = self.config.cross_get(self.manager.RESULT_PATH, {})
            assigned = {ship.get('name') for teams in formation.values() if isinstance(teams, dict)
                        for ships in teams.values() for ship in ships if ship.get('occupied', True)}
            for ship in entries:
                name = ship.get('name')
                if target is not None:
                    if name != target['name']:
                        continue
                    if counts[name] != 1:
                        raise FleetManagementError('指定替补在游戏中存在同名舰船，不执行换船')
                    # 台账等级可能因后宅或演习升级而过期；唯一舰名以本次卡面等级为准。
                if (not name or ship.get('review') or ship.get('busy') or ship['fleet'] != 0
                        or counts[name] != 1 or name in assigned or name in reserved
                        or excluded(records.get(name, {}), targets)
                        or type(ship.get('emotion')) is not int or ship['emotion'] < needed):
                    continue
                if targets:
                    if not profile_ready:
                        self.manager.finish_rotation()
                        self.manager._commit_formation()
                        self.manager.ui_ensure(page_dock)
                        filters = target['_dock_filters'] if target is not None else {
                            'index': 'main' if slot <= 3 else 'vanguard'}
                        self.manager._prepare_dock(**filters)
                        self.manager.dock_favourite_set(target is None)
                        profile_ready = True
                    # 跳转后仍要确认卡面等级，不能把另一个副本的详情当作当前候补。
                    button = self._locate(name, normal_dock=True, level=ship['level'])
                    self.ui_click(button, appear_button=DOCK_CHECK, check_button=EQUIPMENT_CODE_ENTRANCE, retry_wait=2)
                    values = self._profile(ship, targets)
                    self.ui_back(DOCK_CHECK)
                    if observe is not None:
                        observe(name, values, ship.get('emotion'))
                    if completed(values, targets):
                        continue
                    ship.update(values)
                if target is not None:
                    ship.update(_dock_filters=target['_dock_filters'], _favourite_only=False, _ledger_id=target['id'])
                return ship
            return None
        finally:
            if self.manager.appear(DOCK_CHECK):
                self.manager.dock_favourite_set(False)
            self.manager._level_prepared = False
            self.manager.finish_rotation()
            if normal and self.manager.appear(DOCK_CHECK):
                self.manager.dock_reset()
                self.manager.ui_ensure(page_fleet)

    def replace(self, fleet, slot, candidate):
        """确认当前仍未编队且身份唯一后选入；换后按固定舰位重读目标队。

        Pages:
            in: 编队页
            out: 目标队编队页
        """
        self.manager.finish_rotation()
        self.manager.prepare_rotation(fleet, slots=[slot], scan=False)
        self.manager.dock_favourite_set(candidate.get('_favourite_only', True))
        if candidate.get('_dock_filters'):
            self.manager.dock_filter_set(sort='level', reset_index=True, **candidate['_dock_filters'])
        entries = self._scan()
        matches = [ship for ship in entries if ship.get('name') == candidate['name']]
        if (len(matches) != 1 or matches[0]['fleet'] != 0 or matches[0].get('busy')
                or matches[0].get('review')
                or (candidate.get('_ledger_id') and matches[0].get('level') != candidate.get('display_level', candidate['level']))):
            raise FleetManagementError('常用候补身份或空闲状态已变化，保留待确认记录')
        button = self._locate(candidate['name'])
        baseline = self.device.image.copy()
        self.device.click(button)
        self.manager._confirm_replacement(baseline)
        self.manager._rotation_picker = None
        self.manager._level_prepared = False
        # 移除旧舰位卡面；从固定详情重新采集新船，不能把旧画像当作新船身份。
        self.manager.__dict__.get('_slot_portraits', {}).pop((fleet, slot), None)
        result = deepcopy(self.config.cross_get(self.manager.RESULT_PATH, {}))
        category = 'main' if slot <= 3 else 'vanguard'
        result[category][str(fleet)] = [dict({key: value for key, value in candidate.items() if not key.startswith('_')}, slot=slot)
                                       if ship.get('slot') == slot else ship
                                      for ship in result[category][str(fleet)]]
        self.manager._save_result(result)
        FleetTrainingReader(self.manager).inventory([fleet], slots={fleet: [slot]})
        return self.manager.rotation_readings()


class LedgerShips(FavouriteShips):
    """沿用常用候补的实读、占用排除和换后核对，只更换候选来源。"""

    def find(self, fleet, slot, targets, records, *, candidates, needed=0, reserved=(), observe=None):
        from module.runtime.fleet_candidates import ledger_candidates
        queue = []
        for item in candidates:
            name = item if isinstance(item, str) else item['name']
            if name not in reserved and not excluded(records.get(name, {}), targets):
                queue.append(item)
        for target in ledger_candidates(self.config, queue, slot):
            if target['name'] in reserved or excluded(records.get(target['name'], {}), targets):
                continue
            candidate = super().find(fleet, slot, targets, records, needed=needed,
                                     reserved=reserved, observe=observe, target=target)
            if candidate is not None:
                return candidate
        return None
