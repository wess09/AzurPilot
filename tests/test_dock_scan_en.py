"""EN dock scan: English ship names map to the same identities, fleet badges 5/6 are told apart,
the WebUI receives every ship's names per language, and EN dock screenshots can be uploaded.

Names below are the exact text read from a live EN dock (29/11/2026): about 11 characters fit on a card,
then the game shows "..". Fleet fixtures are the badge area (x, y+117, x+35, y+162) of real EN dock cards.
"""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

import module.config.server as server
from module.base.utils import load_image
from module.runtime.fleet_tech_identity import FleetTechIdentity

FIXTURES = Path(__file__).parent / 'fixtures' / 'dock_scan_en'


def match(identity, text, rarity='SSR'):
    info, _ = identity.match([text] * 3, rarity)
    return info['name'] if info else None


class EnNameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = FleetTechIdentity('en')
        cls.cn = FleetTechIdentity('cn')

    def test_cross_group_truncated_name_is_not_confirmed_by_rarity(self):
        from module.runtime.fleet_tech_identity import FleetTechIdentity
        info, _ = FleetTechIdentity('en').match(['Northampto..', 'Northampto..'], 'SSR', ellipsis=True)
        self.assertIsNone(info)

    def test_real_retrofit_keeps_its_taiwanese_name(self):
        from module.runtime.mind_calculator import local_names
        data = json.loads((Path(__file__).parents[1] / 'assets/ship/ship_data.json').read_text(encoding='utf-8'))
        row = data['101994']
        self.assertEqual(local_names(row['name']['cn'], row['group_type'])['tw'], row['name']['tw'].strip())

    def test_ambiguous_display_name_does_not_choose_a_group(self):
        from module.runtime.mind_calculator import local_names
        with patch('module.runtime.mind_calculator.find_ships', return_value=[
            {'group_type': 1, 'names': {'en': 'First'}}, {'group_type': 2, 'names': {'en': 'Second'}},
        ]):
            self.assertIsNone(local_names('ambiguous'))
            self.assertEqual(local_names('ambiguous', 2), {'en': 'Second'})

    def test_full_english_names(self):
        for text, cn in [('Belfast', '贝尔法斯特'), ('New Jersey', '新泽西'), ('Laffey II', '拉菲II'),
                         ('Yorktown II', '约克城II'), ('Rodney META', '罗德尼·META'), ('Amagi(CV)', '天城'),
                         ('Ägir', '埃吉尔'), ('Shangri-La', '香格里拉')]:
            with self.subTest(text=text):
                self.assertEqual(match(self.en, text), cn)

    def test_cut_off_names_complete_to_the_only_ship(self):
        for text, cn in [('Belfast (Re..', '贝尔法斯特·改'), ('Essex (Retr..', '埃塞克斯.改'),
                         ('Hiryuu (Ret..', '飞龙.改'), ('Javelin (Re..', '标枪.改'),
                         ('Glorious ME..', '光荣·META'), ('Bristol MET..', '布里斯托尔·META'),
                         ('Duke of Yor..', '约克公爵'), ('Friedrich d..', '腓特烈大帝'),
                         ('De Zeven Pr..', '七省'), ('Max Immelma..', '马克斯·殷麦曼')]:
            with self.subTest(text=text):
                self.assertEqual(match(self.en, text), cn)

    def test_cut_name_is_longer_than_what_is_shown(self):
        # "San Diego (.." can only be the retrofit; plain "San Diego" would fit on the card
        self.assertEqual(match(self.en, 'San Diego (..', 'SR'), '圣地亚哥.改')
        # the game's EN name is "Helena META " (trailing space), so the card shows "Helena META.."
        info, _ = self.en.match(['Helena META..'] * 3, 'SSR', meta_frame=True)
        self.assertEqual(info and info['name'], '海伦娜·META')

    def test_retrofit_or_not_decided_by_card_rarity(self):
        # "Independence" and "Independence (Retrofit)" are both cut to "Independenc.."
        self.assertEqual(match(self.en, 'Independenc..', 'SSR'), '独立.改')
        self.assertEqual(match(self.en, 'Independenc..', 'SR'), '独立')
        self.assertIsNone(match(self.en, 'Independenc..', ''))

    def test_ambiguous_cut_names_need_checking(self):
        # Admiral Hipper, its retrofit, META and μ all start with "Admiral Hip"
        self.assertIsNone(match(self.en, 'Admiral Hip..'))

    def test_misread_and_wrong_names_are_not_guessed(self):
        self.assertEqual(match(self.en, '1-404'), '伊404')
        # no fuzzy matching on EN: before this change "Jeanne d'Ar.." / "Belfast (Re.." fuzzy-matched other ships
        info, _ = self.en.match(['Belfazt (Rx..'] * 3, 'SSR', fuzzy=True)
        self.assertIsNone(info)

    def test_cn_identity_unchanged(self):
        self.assertEqual(self.cn.language, 'cn')
        self.assertEqual(match(self.cn, '贝尔法斯特'), '贝尔法斯特')
        self.assertIsNone(match(self.cn, 'Belfast'))
        self.assertEqual(FleetTechIdentity('jp').language, 'cn')


class EnFleetBadgeTest(unittest.TestCase):
    def setUp(self):
        self._server = server.server
        server.server = 'en'
        from module.base.template import Template
        from module.retire.scanner import FleetScanner
        self.reader = FleetScanner()
        # other tests may already have loaded these templates as cn; rebuild them for en
        self.reader.templates = {Template(file=template.raw_file): fleet
                                 for template, fleet in self.reader.templates.items()}

    def tearDown(self):
        server.server = self._server

    def fleet(self, path):
        from module.runtime.mind_recognition import fleet_status
        return fleet_status(np.ascontiguousarray(load_image(str(path))), self.reader)

    def test_every_badge_reads_its_number(self):
        paths = sorted(FIXTURES.glob('fleet*.png'))
        self.assertGreaterEqual(len(paths), 16)
        for path in paths:
            with self.subTest(fixture=path.name):
                self.assertEqual(self.fleet(path), int(path.name[5]))

    def test_cn_keeps_rejecting_close_5_and_6(self):
        from module.runtime.mind_recognition import _fleet_badge_5_or_6
        server.server = 'cn'
        region = np.ascontiguousarray(load_image(str(FIXTURES / 'fleet5_1.png')))
        self.assertEqual(_fleet_badge_5_or_6(region), -1)



class DisplayNamesTest(unittest.TestCase):
    def test_local_names_for_catalog_names(self):
        from module.runtime.mind_calculator import local_names
        self.assertEqual(local_names('贝尔法斯特', 20212)['en'], 'Belfast')
        self.assertEqual(local_names('贝尔法斯特·改', 20212)['en'], 'Belfast (Retrofit)')
        # retrofits that only have a CN "改" name in ship_data use the EN list's "(Retrofit)" name
        self.assertEqual(local_names('飞龙.改', 30704)['en'], 'Hiryuu (Retrofit)')
        # trailing spaces in the game data are not shown
        self.assertEqual(local_names('海伦娜·META', 970201)['en'], 'Helena META')
        self.assertEqual(local_names('贝尔法斯特', 20212)['cn'], '贝尔法斯特')
        self.assertIsNone(local_names('待核对舰船', None))
        self.assertIsNone(local_names('贝尔法斯特', 99999))

    def test_dock_report_carries_names_for_ships_and_pending_changes(self):
        from module.api.config_service import ConfigService
        from module.api.dock_service import DockService
        from tests.test_api import fixture
        with tempfile.TemporaryDirectory() as temp:
            dock = DockService(ConfigService(fixture(temp)))
            revision = dock.report('testpilot')['revision']
            report = dock.stage_import('testpilot', revision, [
                dict(name='贝尔法斯特·改', level=125, rarity='UR', base_rarity='SSR', group_type=20212, form='retrofit'),
                dict(name='Unread card', level=100, review=True)])
            changes = {item['name']: item for item in report['pending_changes']}
            self.assertEqual(changes['贝尔法斯特·改']['names']['en'], 'Belfast (Retrofit)')
            self.assertEqual(changes['贝尔法斯特·改']['after']['names']['en'], 'Belfast (Retrofit)')
            self.assertIsNone(changes['Unread card']['names'])
            json.dumps(report, ensure_ascii=False)


class ScreenshotUploadTest(unittest.TestCase):
    def service(self, package):
        from types import SimpleNamespace
        from module.api.mind_calculator_service import MindCalculatorService
        service = object.__new__(MindCalculatorService)
        data = {'Alas': {'Emulator': {'PackageName': package}}}
        service.configs = SimpleNamespace(path=lambda instance: None, read=lambda instance: (data, None))
        return service

    def test_en_upload_uses_en_names_and_assets_then_restores_server(self):
        from module.runtime.fleet_tech_identity import FleetTechIdentity
        seen = {}

        def recognize(image, filename, identity=None, language=None):
            seen.update(server=server.server, identity=identity, language=language)
            return [dict(name='贝尔法斯特', level=120, rarity='SSR', base_rarity='SSR', review=False, source='x',
                         group_type=20212, type=2, candidates=[], identity_ambiguous=False)]

        previous = server.server
        with patch('module.runtime.mind_calculator.recognize', side_effect=recognize):
            ships = self.service('com.YoStarEN.AzurLane')._recognize('test', None, 'dock.png')
        self.assertEqual(seen['server'], previous)
        self.assertEqual(seen['language'], 'en')
        self.assertIsInstance(seen['identity'], FleetTechIdentity)
        self.assertEqual(seen['identity'].language, 'en')
        self.assertEqual(server.server, previous)
        # only fields accepted by dock.stageImport are passed on
        self.assertEqual(set(ships[0]), {'name', 'level', 'rarity', 'base_rarity', 'review', 'source', 'group_type'})

    def test_cn_upload_unchanged(self):
        ships = [dict(name='标枪', level=120, rarity='SR', base_rarity='SR', review=False, source='x',
                      group_type=20121)]
        with patch('module.runtime.mind_calculator.recognize', return_value=ships) as recognize:
            result = self.service('com.bilibili.azurlane')._recognize('test', None, 'dock.png')
        recognize.assert_called_once_with(None, 'dock.png', identity=None, language='cn')
        self.assertEqual(result, ships)

    def test_en_resources_work_while_process_server_is_cn(self):
        from PIL import Image
        from module.runtime.mind_calculator import recognize
        from module.runtime.mind_recognition import _fleet_reader
        pixels = np.zeros((720, 1280, 3), dtype=np.uint8)
        pixels[10:46, 100:200] = load_image(str(FIXTURES / 'dock_header.png'))
        with patch.object(server, 'server', 'cn'), \
                patch('module.runtime.mind_recognition.recognize_cards', return_value=[]) as cards:
            self.assertEqual(recognize(Image.fromarray(pixels), 'dock.png', language='en'), [])
            self.assertEqual(cards.call_args.kwargs['language'], 'en')
            reader = _fleet_reader('en')
            self.assertTrue(all('/en/' in template.file.replace('\\', '/') for template in reader.templates))
            self.assertEqual(server.server, 'cn')

    def test_concurrent_uploads_keep_the_process_server_unchanged(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        barrier = Barrier(2)
        previous = server.server
        def recognize(image, filename, *, identity, language):
            barrier.wait(timeout=5)
            self.assertEqual(server.server, previous)
            self.assertEqual(identity.language if identity else 'cn', language)
            return []
        with patch('module.runtime.mind_calculator.recognize', side_effect=recognize), \
                patch.object(server, 'set_server') as change, ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.service(package)._recognize, 'test', None, 'dock.png')
                       for package in ('com.bilibili.azurlane', 'com.YoStarEN.AzurLane')]
            self.assertEqual([future.result(timeout=10) for future in futures], [[], []])
        change.assert_not_called()

    def test_en_dock_header_picture_matches_the_live_header(self):
        from module.base.button import Button
        from module.retire.assets import DOCK_CHECK
        previous = server.server
        server.server = 'en'
        try:
            button = Button(area=DOCK_CHECK.raw_area, color=DOCK_CHECK.raw_color, button=DOCK_CHECK.raw_button,
                            file=DOCK_CHECK.raw_file, name=DOCK_CHECK.raw_name)
            # header crop from a live EN dock (29/11/2026), pasted at its real position
            image = np.zeros((720, 1280, 3), dtype=np.uint8)
            image[10:46, 100:200] = load_image(str(FIXTURES / 'dock_header.png'))
            self.assertTrue(button.match(image, offset=(0, 0)))
        finally:
            server.server = previous



class EnDockBottomTest(unittest.TestCase):
    """Live EN dock at the very bottom (MuMu 12, 30/11/2026): the scroll thumb's last cap row scores 197."""
    def setUp(self):
        self._server = server.server
        server.server = 'en'

    def tearDown(self):
        server.server = self._server

    def test_cn_keeps_its_original_cap_threshold(self):
        server.server = 'cn'
        strip = np.array(load_image(str(FIXTURES / 'scroll_bottom.png')))
        scanner = self.scanner(strip)
        self.assertFalse(scanner._dock_scroll_at_bottom(scanner._dock_scroll_thumb()))

    def scanner(self, strip):
        from module.retire.dock import DOCK_SCROLL
        from module.retire.dock_scan import DockScan
        scanner = DockScan.__new__(DockScan)
        pixels = np.array(load_image(str(Path(__file__).parent / 'fixtures' / 'mind_dock_bottom.png')))
        x1, y1, x2, y2 = DOCK_SCROLL.area
        pixels[y1:y2, x1:x2] = strip
        scanner.device = SimpleNamespace(image=pixels)
        return scanner

    def test_en_bottom_cap_is_bottom(self):
        strip = np.array(load_image(str(FIXTURES / 'scroll_bottom.png')))
        scanner = self.scanner(strip)
        thumb = scanner._dock_scroll_thumb()
        self.assertEqual((thumb[0], thumb[-1]), (488, 562))
        self.assertTrue(scanner._dock_scroll_at_bottom(thumb))

    def test_en_strip_above_bottom_is_not_bottom(self):
        strip = np.array(load_image(str(FIXTURES / 'scroll_bottom.png')))
        for shift in (1, 2):
            moved = strip.copy()
            moved[:-shift], moved[-shift:] = strip[shift:], 0
            scanner = self.scanner(moved)
            self.assertFalse(scanner._dock_scroll_at_bottom(scanner._dock_scroll_thumb()), shift)
        dark = strip.copy()
        dark[-2:] = 0
        scanner = self.scanner(dark)
        self.assertFalse(scanner._dock_scroll_at_bottom(scanner._dock_scroll_thumb()))


if __name__ == '__main__':
    unittest.main()
