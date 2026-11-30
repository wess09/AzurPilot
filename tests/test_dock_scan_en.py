"""EN dock scan: English ship names map to the same identities, and fleet badges 5/6 are told apart.

Names below are the exact text read from a live EN dock (29/11/2026): about 11 characters fit on a card,
then the game shows "..". Fleet fixtures are the badge area (x, y+117, x+35, y+162) of real EN dock cards.
"""
import unittest
from pathlib import Path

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


if __name__ == '__main__':
    unittest.main()
