"""全坞换旗舰和清仓保护。只用模拟页面和离线图像。"""
import unittest
from types import SimpleNamespace
from unittest.mock import ANY, Mock, call, patch

import numpy as np

from module.campaign.flagship_search import (
    _resolve_alias, _verify_named_results, eligible, find_flagship,
)
from module.campaign.gems_farming import GemsFarming
from module.exception import RequestHumanTakeover
from module.retire.assets import DOCK_CHECK, DOCK_EMPTY, DOCK_SEARCH_ACTIVE
from module.retire.dock import DOCK_FAVOURITE, DOCK_SEARCH_DISMISS, DOCK_SEARCH_INPUT
from module.retire.fleet_favourite import FavouriteScanner
from module.retire.fleet_management import FleetManagement
from module.retire.scanner import FleetNameScanner, HashGenerator
from module.runtime.fleet_formation import FormationDockScanner
from module.runtime.ship_portraits import _portrait_templates
from module.retire.flagship_names import three_oil
from module.retire.retirement import Retirement
from tests.test_fleet_selection import runner


def card(index, **values):
    data = dict(name='博格', level=1, busy=False, emotion=100, review=False, favourite=index < 5)
    data.update(values)
    return SimpleNamespace(ship=data, col=index % 7, x=93 + index % 7 * 165,
                           y=76 + index // 7 * 227, fleet=0)


class FlagshipTests(unittest.TestCase):
    def setUp(self):
        self.main = runner(GemsFarming, Campaign_Mode='normal',
                           Retirement_RetireMode='enhance', GemsFarming_CommonCV='name_search',
                           GemsFarming_FlagshipShipNames='博格')
        self.config = self.main.config
        self.config.task = SimpleNamespace(command='ThreeOilLowCost')

    def test_scope_and_vanguard(self):
        for attr, value in [('SERVER', 'en'), ('Campaign_Mode', 'hard'),
                            ('GemsFarming_ChangeFlagship', 'disabled'),
                            ('task', SimpleNamespace(command='GemsFarming'))]:
            with patch.object(self.config, attr, value):
                self.assertFalse(three_oil(self.config))
        self.config.GemsFarming_CommonDD = 'name_search'
        self.config.GemsFarming_VanguardShipNames = '格里芬'
        self.main.find_name_search_candidates = Mock(return_value=[])
        self.main.get_common_rarity_dd()
        self.main.dock_favourite_set.assert_called_once_with(True, wait_loading=False)
        self.assertEqual(['格里芬'], self.main.find_name_search_candidates.call_args.args[1])

    def test_ten_copies_and_shortage(self):
        cards = [card(i) for i in range(10)]
        self.assertEqual(5, sum(c.ship['favourite'] for c in cards))
        self.assertTrue(all(eligible(c, '博格', 16) for c in cards))
        for c in cards[:9]:
            c.ship['level'] = 2
        with (patch('module.campaign.flagship_search.FleetManagement') as manager,
              patch('module.campaign.flagship_search.FavouriteScanner') as scanner,
              patch.object(DOCK_FAVOURITE, 'get', return_value='off')):
            dock = manager.return_value
            dock.appear.return_value = False
            dock.device.image = np.zeros((720, 1280, 3), np.uint8)
            for c in cards:
                dock.device.image[c.y+54:c.y+114, c.x+14:c.x+110] = _portrait_templates()[10602, False].image
            dock._dock_pages.return_value = [(cards[:7], []), (cards[7:], [])]
            scanner.return_value.scan.return_value = cards[-1:]
            self.assertEqual(1, self.main.get_common_rarity_cv()[0].level)
            dock.dock_search_name.assert_called_once_with('博格', verify_input=True, verify_results=ANY)
            dock.assert_has_calls([
                call._prepare_dock(sort='level', index='cv', faction='all', rarity='common'),
                call.dock_sort_method_dsc_set(False),
                call.dock_search_close(),
            ])
            cards[-1].ship['busy'] = True
            self.assertEqual([], find_flagship(self.main, ['博格'], 16))
            dock.device.click.assert_not_called()

            def first_page():
                yield cards[:7], []
                self.fail('首屏已有合格旗舰，不应再翻页')

            cards[1].ship['level'] = cards[2].ship['level'] = 1
            dock._dock_pages.return_value = first_page()
            scanner.return_value.scan.return_value = [cards[1]]
            self.assertEqual(1, self.main.get_common_rarity_cv()[0].level)
            dock.dock_search_name.return_value = False
            with self.assertRaises(RequestHumanTakeover):
                self.main.get_common_rarity_cv()

    def replay(self, name, portrait, *, fault='', vanguard=False):
        dock = object.__new__(FleetManagement)
        image = np.zeros((720, 1280, 3), np.uint8)
        image[130:190, 107:203] = _portrait_templates()[portrait, False].image
        # 首排第五格被历史面板覆盖。收起后即使只有这一格改变也能触发旧警告。
        image[76:280, 752:890] = (255 - np.indices((204, 138)).sum(axis=0) // 2)[:, :, None]
        overlay = image.copy()
        overlay[53:168, 703:974] = 180
        self.assertNotEqual(HashGenerator().scan(image), HashGenerator().scan(overlay))
        dock.device = device = Mock(image=image)
        dock._prepare_dock = Mock()
        dock.dock_sort_method_dsc_set = Mock()
        dock.dock_search_close = Mock(return_value=True)
        dock.handle_dock_cards_loading = Mock(return_value=HashGenerator().scan(image))
        dock.appear = lambda b, **kw: b in (DOCK_CHECK, DOCK_SEARCH_ACTIVE) or (
            b is DOCK_EMPTY and fault == 'empty')
        dock.image_crop = Mock(return_value=image[:36, :265])
        cards = [card(0, name=name)]
        if fault == 'alias':
            cards[0].ship.update(raw_name='港1突', portrait_name=name)
        if fault == 'mixed':
            cards.append(card(1, name='卡辛'))
        dock._dock_pages = Mock(return_value=[(cards, [])])
        clock = 1
        after = 0

        def screenshot():
            nonlocal clock, after
            clock += .25
            if device.click.called:
                after += 1
            device.image = overlay if after < 2 or fault == 'history' else image
            if fault == 'animation' and after % 2 or fault == 'delayed' and after in (2, 3):
                device.image = image.copy()
                device.image[76:280, 752:890] = 0

        device.screenshot.side_effect = screenshot
        text = {'cleared': '', 'wrong': '卡辛'}.get(fault, name)
        slots = {} if fault in ('empty', 'blank') else {76: [0]}
        # 模拟完整的 7×2 舰名网格，按扫描器实际选取的区域返回 OCR 结果。
        areas = FleetNameScanner().ocr_model.buttons
        labels = dict.fromkeys(areas, '')
        labels[areas[0]] = '港1突' if fault == 'alias' else name
        if fault in ('alias_mixed', 'wrong_slot', 'unknown_slot'):
            slots[303] = [5]
            labels[areas[12]] = {'alias_mixed': '港1突', 'wrong_slot': '兰利'}.get(fault, '')
        with (patch('module.base.timer.time', lambda: clock),
              patch('module.campaign.flagship_search.FleetManagement', return_value=dock),
              patch('module.campaign.flagship_search.FavouriteScanner') as scanner,
              patch.object(FleetNameScanner, 'scan', autospec=True) as names,
              patch.object(DOCK_FAVOURITE, 'get', return_value='off'),
              patch('module.runtime.mind_recognition.top_dock_slots', return_value=slots),
              patch('module.ocr.ocr.Ocr') as reader,
              patch('module.retire.dock.OCR_DOCK_SELECTED.ocr',
                    return_value=(int(fault == 'selected'), 0, 1))):
            reader.return_value.cnocr.atomic_ocr_for_single_lines.return_value = [text]
            fresh = card(0, name=name, busy=fault == 'busy')
            if fault == 'alias':
                fresh.ship.update(raw_name='港1突', portrait_name=name)
            scanner.return_value.scan.return_value = [fresh]
            names.side_effect = lambda scanner, image: [labels[area] for area in scanner.ocr_model.buttons]
            if vanguard:
                if fault == 'alias_mixed':
                    self.assertTrue(dock.dock_search_name(name, verify_input=True))
                else:
                    self.assertFalse(dock.dock_search_name(name))
            elif fault in ('empty', 'wrong_slot', 'unknown_slot'):
                with self.assertRaises(RequestHumanTakeover):
                    self.main.get_common_rarity_cv()
                dock._dock_pages.assert_not_called()
            elif fault and fault not in ('delayed', 'alias'):
                with self.assertRaises(RequestHumanTakeover):
                    self.main.get_common_rarity_cv()
            else:
                self.assertEqual(1, self.main.get_common_rarity_cv()[0].level)
                self.assertGreaterEqual(after, 8 if fault == 'delayed' else 5)
        device.input_text_fastinput_ime.assert_called_once_with(name, DOCK_SEARCH_INPUT)
        device.click.assert_called_once_with(DOCK_SEARCH_DISMISS)
        self.assertLessEqual(after, 22)

    def test_four_searches(self):
        for preset, name, key in [('bogue', '博格', 10602), ('ranger', '突击者', 10704),
                                  ('langley', '兰利', 10701), ('hermes', '竞技神', 20601)]:
            self.config.GemsFarming_FlagshipShipNames = preset
            for fault in ('', 'delayed', 'empty', 'wrong', 'mixed', 'portrait', 'busy'):
                with self.subTest(preset=preset, fault=fault):
                    other = 10701 if key == 10602 else 10602
                    self.replay(name, other if fault == 'portrait' else key, fault=fault)

    def test_unverified_search_and_vanguard(self):
        for fault in ('cleared', 'selected', 'blank', 'history', 'animation', 'wrong_slot', 'unknown_slot'):
            with self.subTest(fault=fault):
                self.replay('博格', 10602, fault=fault)
        self.replay('格里芬', 10602, vanguard=True)
        self.replay('格里芬', 10602, vanguard=True, fault='alias_mixed')
        self.config.GemsFarming_FlagshipShipNames = '突击者'
        self.replay('突击者', 10704, fault='alias')
        self.config.GemsFarming_CommonCV = 'name_search'
        self.config.GemsFarming_FlagshipShipNames = '博格'
        self.replay('博格', 10602)

    def test_empty_priority(self):
        self.config.GemsFarming_FlagshipShipNames = '\n'.join(['博格', '突击者', '兰利', '竞技神'])
        with (patch('module.campaign.flagship_search.FleetManagement') as manager,
              patch.object(DOCK_FAVOURITE, 'get', return_value='off')):
            dock = manager.return_value
            dock.appear.return_value = True
            self.assertEqual([], self.main.get_common_rarity_cv())
            self.assertEqual(['博格', '突击者', '兰利', '竞技神'],
                             [item.args[0] for item in dock.dock_search_name.call_args_list])
            dock.device.click.assert_not_called()

    def test_retirement_targets_only_selected_name(self):
        retire = object.__new__(Retirement)
        retire.config = self.config
        retire.config.COMMON_CV_THRESHOLD = 0.5
        retire.device = SimpleNamespace(image=np.zeros((720, 1280, 3), np.uint8))
        retire._retirement_common_cv_target = None
        templates = {key: Mock() for key in ('BOGUE', 'RANGER', 'LANGLEY', 'HERMES')}
        for template in templates.values():
            template.match_result.return_value = (1, Mock(button=(0, 0, 1, 1), area=(0, 0, 1, 1), color=()))
        with (patch('module.retire.retirement.resize', return_value=np.zeros((669, 1189, 3), np.uint8)),
              patch.multiple('module.retire.retirement', **{f'TEMPLATE_{key}': value for key, value in templates.items()})):
            for name, key in [('博格', 'bogue'), ('突击者', 'ranger'), ('兰利', 'langley'), ('竞技神', 'hermes')]:
                with self.subTest(name=name):
                    retire._retirement_common_cv_target = name
                    retire.config.GemsFarming_CommonCV = 'name_search'
                    retire.get_common_ship_filter = Mock(return_value=[key])
                    retire.retirement_get_common_rarity_cv_in_page()
                    retire.get_common_ship_filter.assert_called_once_with(key, ship_type='cv', output=False)
                    templates[key.upper()].match_result.assert_called_once()
                    for other in set(templates) - {key.upper()}:
                        templates[other].match_result.assert_not_called()
                    for template in templates.values():
                        template.match_result.reset_mock()

    def test_ambiguous_name_search_and_other_presets_keep_one_native_candidate_list(self):
        retire = object.__new__(Retirement)
        retire.config = self.config
        retire.config.COMMON_CV_THRESHOLD = 0.5
        retire.device = SimpleNamespace(image=np.zeros((720, 1280, 3), np.uint8))
        retire._retirement_common_cv_target = None
        retire.get_common_ship_filter = Mock(return_value=['bogue', 'ranger', 'langley', 'hermes'])
        with patch('module.retire.retirement.resize', return_value=np.zeros((669, 1189, 3), np.uint8)):
            self.config.GemsFarming_FlagshipShipNames = '\n'.join(['博格', '突击者', '兰利', '竞技神'])
            for preset in ('name_search', 'any', 'custom', 'eagle'):
                with self.subTest(preset=preset):
                    retire.config.GemsFarming_CommonCV = preset
                    retire.get_common_ship_filter.return_value = ['bogue', 'ranger', 'langley', 'hermes']
                    retire.retirement_get_common_rarity_cv_in_page()
                    if preset == 'name_search':
                        self.assertEqual('bogue > ranger > langley > hermes',
                                         retire.get_common_ship_filter.call_args.args[0])
                    elif preset == 'custom':
                        self.assertEqual(self.config.GemsFarming_CommonCVFilter,
                                         retire.get_common_ship_filter.call_args.args[0])
                    else:
                        self.assertEqual(self.config.COMMON_CV_FILTER,
                                         retire.get_common_ship_filter.call_args.args[0])
                    retire.get_common_ship_filter.reset_mock()

    def test_alias_must_beat_other_carrier_portraits(self):
        image = np.zeros((720, 1280, 3), np.uint8)
        image[130:190, 107:203] = _portrait_templates()[10704, False].image
        self.assertEqual('突击者', _resolve_alias(image, 93, 76, '港1突'))
        self.assertTrue(_verify_named_results(image, [(93, 76)], ['港1突'], '突击者'))
        self.assertFalse(_verify_named_results(image, [(93, 76)], ['港1突'], '博格'))
        self.assertFalse(_verify_named_results(image, [(93, 76)], ['兰利'], '突击者'))
        self.assertTrue(_verify_named_results(image, [(93, 76), (258, 76)],
                                             ['突击者', '陌生别名'], '突击者'))
        self.assertFalse(_verify_named_results(image, [(93, 76), (258, 76)],
                                              ['突击者', '兰利'], '突击者'))
        self.assertFalse(_verify_named_results(image, [(258, 76)], ['陌生别名'], '突击者'))

    def test_alias_scanner_preserves_level_busy_and_fleet_checks(self):
        image = np.zeros((720, 1280, 3), np.uint8)
        image[130:190, 107:203] = _portrait_templates()[10704, False].image
        scanner = FavouriteScanner(resolve_portrait=_resolve_alias)
        scanner.status = Mock()
        scanner.status_text = Mock()
        renamed = card(0, name='', raw_name='港1突', review=True)
        with patch.object(FormationDockScanner, 'scan', return_value=[renamed]):
            scanner.status._match.return_value = 'free'
            scanner.status_text.ocr.return_value = ''
            self.assertTrue(eligible(scanner.scan(image)[0], '突击者', 16))
            self.assertEqual('港1突', renamed.ship['raw_name'])
            scanner.status_text.ocr.return_value = '委托中'
            self.assertFalse(eligible(scanner.scan(image)[0], '突击者', 16))
            renamed.fleet = 2
            self.assertFalse(eligible(scanner.scan(image)[0], '突击者', 16))
            self.assertFalse(eligible(card(0, name='突击者', level=2), '突击者', 16))

    def test_filter_presets_do_not_search_and_keep_level_one(self):
        original = card(0, level=2)
        bogue = card(1)
        hermes = card(2, name='竞技神', emotion=150)
        with (patch('module.campaign.flagship_search.FleetManagement') as manager,
              patch('module.campaign.flagship_search.FavouriteScanner') as scanner):
            dock = manager.return_value
            dock.device.image = np.zeros((720, 1280, 3), np.uint8)
            for candidate, group in ((bogue, 10602), (hermes, 20601)):
                x, y = candidate.x, candidate.y
                dock.device.image[y+54:y+114, x+14:x+110] = _portrait_templates()[group, False].image
            dock._dock_pages.return_value = [([original], []), ([bogue, hermes], [])]
            for mode, expected, faction in (
                ('eagle', bogue, 'eagle'), ('any', hermes, 'all'),
                ('custom', hermes, 'all'), ('bogue', bogue, 'all')
            ):
                with self.subTest(mode=mode):
                    self.config.GemsFarming_CommonCV = mode
                    self.main.get_common_ship_filter.return_value = ['hermes', 'bogue']
                    scanner.return_value.scan.return_value = [expected]
                    [found] = self.main.get_common_rarity_cv()
                    self.assertEqual(1, found.level)
                    self.assertEqual(expected.ship['name'], self.main._three_oil_selected_cv_name)
                    dock._prepare_dock.assert_called_with(sort='level', index='cv', faction=faction,
                                                        rarity='common')
                    dock.dock_search_name.assert_not_called()
            self.main.get_common_ship_filter.assert_called_once_with(
                self.config.GemsFarming_CommonCVFilter, ship_type='cv')

    def test_bad_card(self):
        for bad in (dict(level=0), dict(level=2), dict(emotion=15), dict(emotion=None),
                    dict(busy=True), dict(review=True), dict(raw_name='博'), dict(name='兰利')):
            self.assertFalse(eligible(card(0, **bad), '博格', 16))
        c = card(0)
        c.fleet = 3
        self.assertFalse(eligible(c, '博格', 16))
