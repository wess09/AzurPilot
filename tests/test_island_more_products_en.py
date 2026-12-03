"""Gunpowder, Ornamental Painting and Raw Timber can be selected and planned; Lemon Shrimp pictures match.

Fixtures are crops of live EN 1280x720 screenshots (28/11/2026), pasted back onto a black frame:
- list_*.png: the Select Product list (166, 68, 478, 652): Industrial and Lumber scrolled to the end,
  Forest at the top (Raw Timber, Workable, Premium, Elegant), Grill scrolled to the end;
- selected_*.png: the right-hand panel (700, 200, 890, 360) with that product selected;
- post_*.png: the product icon (580, 290, 710, 390) of an opened Mine / Forest slot while it is producing (29/11/2026).
"""
import inspect
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

import module.config.server as server

_import_server = server.server
server.server = 'en'

from module.base.button import Button
from module.base.utils import load_image
from module.config.config_generated import GeneratedConfig
from module.island.island import Island
from module.island.island_manufacture import IslandManufacture
from module.island.island_mine_forest import IslandMineForest
import module.island_grill.assets as grill_assets
import module.island_manufacture.assets as manufacture_assets
import module.island_mine_forest.assets as forest_assets
from module.island_planner import settings_map
from module.island_planner.data import DIC_ISLAND_ITEM

# post_plant_check order (inventory_config items)
MINE_ITEMS = [{'name': n} for n in ('Copper', 'Aluminium', 'Iron', 'Sulphur', 'Silver', 'Coal')]
FOREST_ITEMS = [{'name': n} for n in ('Elegant', 'Practical', 'Selected', 'Raw')]
server.server = _import_server

FIXTURES = Path(__file__).parent / 'fixtures' / 'island_more_products_en'
LIST, PANEL, POST = (166, 68, 478, 652), (700, 200, 890, 360), (580, 290, 710, 390)

# picture name -> (assets module, list fixture, panel fixture)
NEW = {
    'GUNPOWDER': (manufacture_assets, 'industrial_end', 'gunpowder'),
    'ORNAMENTAL_PAINTING': (manufacture_assets, 'lumber_end', 'ornamental_painting'),
    'RAW_TIMBER': (forest_assets, 'forest_top', 'raw_timber'),
    'LEMON_SHRIMP': (grill_assets, 'grill_end', 'lemon_shrimp'),
}
# Supported pictures fully visible in the same crops: still found, and never taken for the new ones
# (Nails, Chair and Desk, Elegant Wood are cut off at the crop edges; the older tests cover them)
NEIGHBOURS = {
    'industrial_end': (manufacture_assets, ['CHEMICALS', 'CUTLERY']),
    'lumber_end': (manufacture_assets, ['CHOICE_WOODEN_BARREL', 'FILE_CABINET']),
    'forest_top': (forest_assets, ['PRACTICAL', 'SELECTED']),
    'grill_end': (grill_assets, ['CRAYFISH_STIR_FRY', 'CARNIVAL', 'DOUBLE_ENERGY']),
}


def frame(name, area):
    x1, y1, x2, y2 = area
    image = np.zeros((720, 1280, 3), dtype=np.uint8)
    image[y1:y2, x1:x2] = load_image(str(FIXTURES / f'{name}.png'))
    return image


def fresh(button):
    """Rebuild a button for the current server in case another test loaded it as cn."""
    return Button(area=button.raw_area, color=button.raw_color, button=button.raw_button,
                  file=button.raw_file, name=button.raw_name)


def island(image):
    obj = object.__new__(Island)
    obj.device = SimpleNamespace(image=image, stuck_record_add=lambda b: None)
    obj.interval_timer = {}
    obj.config = SimpleNamespace(SERVER='en', BUTTON_OFFSET=30)
    return obj


def in_list(module, name, list_name):
    button = fresh(getattr(module, f'SELECT_{name}'))
    return island(frame(f'list_{list_name}', LIST)).match_template_color(
        button, offset=300, similarity=0.85, threshold=10)


def selected(module, name, panel):
    button = fresh(getattr(module, f'SELECT_{name}_CHECK'))
    return island(frame(f'selected_{panel}', PANEL)).match_template_color(
        button, offset=20, similarity=0.85, threshold=10)


class PicturesTest(unittest.TestCase):
    def setUp(self):
        self._server = server.server
        server.server = 'en'

    def tearDown(self):
        server.server = self._server

    def test_new_product_found_only_in_its_own_list(self):
        for name, (module, own, _) in NEW.items():
            for list_name in NEIGHBOURS:
                with self.subTest(name=name, list=list_name):
                    self.assertEqual(bool(in_list(module, name, list_name)), list_name == own)

    def test_neighbours_still_found(self):
        for list_name, (module, names) in NEIGHBOURS.items():
            for name in names:
                with self.subTest(name=name, list=list_name):
                    self.assertTrue(in_list(module, name, list_name))

    def test_neighbour_panels_not_taken_for_new_products(self):
        for list_name, (module, names) in NEIGHBOURS.items():
            for name in names:
                for _, (_, _, panel) in NEW.items():
                    with self.subTest(picture=name, panel=panel):
                        self.assertFalse(selected(module, name, panel))

    def test_raw_timber_not_confused_with_workable_wood(self):
        self.assertTrue(in_list(forest_assets, 'PRACTICAL', 'forest_top'))
        self.assertTrue(selected(forest_assets, 'RAW_TIMBER', 'raw_timber'))
        self.assertFalse(selected(forest_assets, 'PRACTICAL', 'raw_timber'))

    def test_selected_panel_matches_only_its_product(self):
        for name, (module, _, _) in NEW.items():
            for _, (_, _, panel) in NEW.items():
                with self.subTest(picture=name, panel=panel):
                    self.assertEqual(bool(selected(module, name, panel)), NEW[name][2] == panel)


class ProducingSlotTest(unittest.TestCase):
    """A slot producing Coal / Raw Timber is recognised, and the older pictures don't take it."""
    # fixture -> (category, product the slot is making)
    SLOTS = {
        'post_coal': ('mine', 'Coal'),
        'post_silver': ('mine', 'Silver'),
        'post_raw_timber': ('forest', 'Raw'),
        'post_elegant': ('forest', 'Elegant'),
    }

    def setUp(self):
        self._server = server.server
        server.server = 'en'

    def tearDown(self):
        server.server = self._server

    def test_post_check_finds_the_producing_product(self):
        for name, (category, product) in self.SLOTS.items():
            obj = island(frame(name, POST))
            found = None
            items = [item['name'] for item in (FOREST_ITEMS if category == 'forest' else MINE_ITEMS)]
            for item in items:
                post_check = IslandMineForest.PRODUCT_CONFIGS[item][2]
                if post_check is not None and obj.appear(fresh(post_check)):
                    found = item
                    break
            with self.subTest(slot=name):
                self.assertEqual(found, product)


class WiringTest(unittest.TestCase):
    def test_manufacture_task_lists_new_products(self):
        source = inspect.getsource(IslandManufacture.__init__)
        for name in ('gunpowder', 'ornamental_painting'):
            self.assertIn(f"'{name}'", source)

    def test_planner_ids_match_game_names(self):
        ids = {name: item_id for data in settings_map.MANUFACTURE_PRODUCTS.values()
               for name, item_id in data['products'].items()}
        self.assertEqual(DIC_ISLAND_ITEM[ids['gunpowder']]['name']['en'], 'Gunpowder')
        self.assertEqual(DIC_ISLAND_ITEM[ids['ornamental_painting']]['name']['en'], 'Ornamental Painting')
        self.assertEqual(DIC_ISLAND_ITEM[settings_map.PRODUCT_ITEM_IDS['wood']['Raw']]['name']['en'], 'Raw Timber')

    def test_raw_timber_config_and_forest_task(self):
        self.assertEqual(settings_map.THRESHOLD_GROUPS['wood'][2800], 'IslandMineForest.IslandForest.MinRaw')
        self.assertEqual(GeneratedConfig.IslandForest_MinRaw, 0)
        self.assertIn('Raw', IslandMineForest.PRODUCT_CONFIGS)
        self.assertEqual(object.__new__(IslandMineForest)._units_per_run('Raw'), 8)
        self.assertEqual(IslandMineForest.PRODUCT_MAX_RUNS['Raw'], 12)
        self.assertIn('Timber', IslandMineForest.ITEM_CN_NAMES['Raw'])

    def test_lemon_shrimp_not_planned_yet(self):
        # Grill needs warehouse / producing / business pictures before the planner may use Lemon Shrimp
        self.assertNotIn('lemon_shrimp', settings_map.DISH_ITEM_IDS)


if __name__ == '__main__':
    unittest.main()
