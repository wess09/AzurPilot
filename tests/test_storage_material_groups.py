"""同卡面合并后，新识别和旧快照采用相同的数量分组。"""

import unittest

import cv2
import numpy as np

from module.storage.statistics_recognition import StorageCatalog
from module.statistics.item import ItemGrid


class MaterialGroupTests(unittest.TestCase):
    def setUp(self):
        self.catalog = StorageCatalog.__new__(StorageCatalog)
        self.catalog.items = [dict(id='HomecomingPack', name='回归礼包', group='材料',
                                   aliases=['HomecomingDayTwo', 'HomecomingDayThree'])]

    def test_snapshot_adds_all_days_and_uses_current_name(self):
        items = [dict(id=identifier, name='旧名称', group='材料', amount=amount) for identifier, amount in
                 [('HomecomingPack', 2), ('HomecomingDayTwo', 3), ('HomecomingDayThree', 5)]]
        self.assertEqual(self.catalog.merge_items(items),
                         [dict(id='HomecomingPack', name='回归礼包', group='材料', amount=10)])

    def test_incomplete_group_keeps_unknown_quantity(self):
        items = [dict(id=identifier, name='旧名称', group='材料', amount=amount) for identifier, amount in
                 [('HomecomingDayTwo', None), ('HomecomingPack', 3)]]
        self.assertIsNone(self.catalog.merge_items(items)[0]['amount'])

    def test_timeline_merges_each_snapshot_independently(self):
        rows = [dict(ts='2026-11-28', source='仓库统计', HomecomingPack=2, HomecomingDayTwo=3),
                dict(ts='2026-11-29', source='仓库统计', HomecomingDayThree=4, OtherItem=7)]
        self.assertEqual(self.catalog.merge_timeline(rows),
                         [dict(ts='2026-11-28', source='仓库统计', HomecomingPack=5),
                          dict(ts='2026-11-29', source='仓库统计', HomecomingPack=4, OtherItem=7)])


class MaterialDetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = StorageCatalog()
        cls.matcher = cls.catalog.materials
        cls.identifiers = {item['warehouse_template']: item['id'] for item in cls.catalog.items}
        cls.definitions = {item['id']: item for item in cls.catalog.items}

    def icon(self, name, offset=0):
        identifier = self.identifiers[name]
        definition = self.definitions[identifier]
        image = self.matcher.images[self.matcher.index[identifier]]
        reference = np.full((96, 96, 3), definition['background'], dtype=np.uint8)
        x1, y1, x2, y2 = definition.get('match_area', (40, 21, 89, 70))
        reference[y1:y2, x1:x2] = image
        if 'detail_area' in definition:
            family = self.matcher.detail_families[identifier]
            x1, y1, x2, y2 = definition['detail_area']
            reference[y1:y2, x1:x2] = self.matcher.detail_grids[family].templates[identifier]
        icon = np.zeros((128, 128, 3), dtype=np.uint8)
        image = cv2.resize(reference, (128, 128), interpolation=cv2.INTER_CUBIC)
        icon[offset:, offset:] = image[:128 - offset, :128 - offset]
        return identifier, icon

    def test_same_card_with_one_pixel_offset(self):
        identifier, icon = self.icon('TEMPLATE_7TH_ANNIVERSARY_COIN', offset=1)
        self.assertEqual(self.catalog.identify(icon), identifier)

    def test_coin_number_separates_same_outline(self):
        identifier, icon = self.icon('TEMPLATE_7TH_ANNIVERSARY_COIN')
        other = self.identifiers['TEMPLATE_8TH_ANNIVERSARY_COIN']
        scores = self.matcher.scores(icon)
        self.assertGreater(scores[identifier] - scores[other], .022)
        self.assertEqual(self.catalog.identify(icon), identifier)

    def test_research_series_separates_same_crate(self):
        identifier, icon = self.icon('TEMPLATE_PR_VOUCHER_BLUEPRINT_BUNDLE_SERIES_1')
        other = self.identifiers['TEMPLATE_PR_VOUCHER_BLUEPRINT_BUNDLE_SERIES_2']
        self.assertLess(self.matcher.scores(icon, other)[other], .90)
        self.assertEqual(self.catalog.identify(icon), identifier)

    def test_year_field_separates_same_tidings_design(self):
        identifier, icon = self.icon('TEMPLATE_NEW_YEAR_TIDINGS_2020')
        other = self.identifiers['TEMPLATE_NEW_YEAR_TIDINGS_2021']
        self.assertLess(self.matcher.scores(icon, other)[other], .90)
        self.assertEqual(self.catalog.identify(icon), identifier)

    def test_item_grid_read_only_lookup_preserves_default_registration(self):
        grid = ItemGrid(grids=None, templates={}, template_area=(0, 0, 24, 24))
        image = np.zeros((24, 24, 3), dtype=np.uint8)
        self.assertIsNone(grid.match_template(image, add_unknown=False))
        self.assertEqual(grid.templates, {})
        self.assertEqual(grid.match_template(image), '1')
        self.assertIn('1', grid.templates)


if __name__ == '__main__':
    unittest.main()
