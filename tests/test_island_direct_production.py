"""Direct-mode scheduling and production confirmation with a controlled game UI."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from module.exception import GameBugError, GameStuckError
from module.island import island as ui
from module.island.island import Island
from module.island.island_business import IslandBusiness
from module.island.island_farm import IslandFarm
from module.island.island_manufacture import IslandManufacture
from module.island.island_mine_forest import IslandMineForest
from module.island.island_rancher import IslandRancher


def make_island(task_class=Island, **settings):
    task = object.__new__(task_class)
    task.config = SimpleNamespace(IslandDirectProduction_Enable=True, **settings)
    task.device = Mock()
    task.island_error = False
    return task


def test_rotation_uses_saved_cursor_and_respects_default_limit():
    first = make_island()
    assert first.direct_slot_plan('farm', ['wheat', 'corn', 'soy'], 2, 'wheat', 0) == ['wheat', 'corn']
    after_restart = make_island(IslandDirectProduction_Cursors=first.config.IslandDirectProduction_Cursors)
    assert after_restart.direct_slot_plan('farm', ['wheat', 'corn', 'soy'], 2, 'wheat', 0) == ['soy', 'wheat']
    assert after_restart.direct_slot_plan('nursery', ['lavender'], 2, 'lavender', 1) == ['lavender']
    assert after_restart.direct_slot_plan('nursery', [], 2, 'lavender', 1) == ['lavender']


@pytest.mark.parametrize('frames, expected, clicks', [
    ([{ui.ISLAND_SELECT_PRODUCT_CHECK, ui.POST_ADD_ORDER}, set(), {'list'}], True, 1),
    ([{ui.ISLAND_SELECT_PRODUCT_CHECK}, {ui.ISLAND_SELECT_PRODUCT_CHECK}], False, 0),
    ([{'list'}], False, 0),
    ([{ui.ISLAND_SELECT_PRODUCT_CHECK, ui.POST_ADD_ORDER}] * 4, GameStuckError, 1),
    ([{ui.ERROR1}], GameBugError, 0),
])
def test_confirm_production_requires_positive_transition_and_never_double_submits(frames, expected, clicks):
    island = make_island()

    def loop(*, timeout, skip_first):
        assert timeout == 10 and not skip_first
        for frame in frames:
            island.device.image = frame
            yield frame

    island.loop = loop
    island.appear = lambda button, **kwargs: button in island.device.image
    island.ui_page_appear = lambda page: page is ui.page_island_postmanage and 'list' in island.device.image
    if isinstance(expected, bool):
        assert island.confirm_production_dispatch('test') is expected
    else:
        with pytest.raises(expected):
            island.confirm_production_dispatch('test')
    assert island.device.click.call_count == clicks


def test_dispatch_recovery_and_confirmation_fail_closed():
    island = make_island()
    island.back_to_postmanage_from_dispatch = Mock(return_value=False)
    with pytest.raises(GameStuckError, match='无法返回岗位管理页'):
        island.recover_production_dispatch('test')
    island.post_close = Mock(return_value=True)
    island.post_open = Mock(return_value=True)
    island.appear = Mock(return_value=False)
    island.loop = Mock(return_value=iter([None]))
    with pytest.raises(GameStuckError, match='未识别到已派遣岗位'):
        island.open_confirmed_working_post('post', 'test')


def test_direct_farm_run_obeys_season_crop_targets_and_idle_posts():
    farm = make_island(IslandFarm, task_delay=Mock())
    farm.farm_positions = farm.orchard_positions = farm.nursery_positions = 1
    farm.posts = {
        f'ISLAND_{category}_POST{i}': {'button': object(), 'crop': None}
        for category, count in [('FARM', 4), ('ORCHARD', 4), ('NURSERY', 2)]
        for i in range(1, count + 1)
    }
    farm.INVENTORY_CONFIG = {
        category: {'items': [{'name': crop} for crop in crops], 'threshold': 10}
        for category, crops in {
            'farm': ('wheat', 'corn'), 'orchard': ('persimmon', 'apple'), 'nursery': ('lavender',),
        }.items()
    }
    farm.crop_targets = {'farm': {'wheat': 0}, 'orchard': {}, 'nursery': {}}
    farm.plant_config = {
        category: {'default_crop': default, 'plant_default': 0}
        for category, default in [('farm', 'wheat'), ('orchard', 'apple'), ('nursery', 'lavender')]
    }
    farm.ignore_avocado = farm.ignore_pineapple = False
    farm._is_orchard_crop_in_season = lambda crop: crop != 'persimmon'
    for name in ('ui_ensure', 'goto_postmanage', 'post_manage_mode', 'post_close', 'post_manage_swipe',
                 'post_manage_swipe_until_appear', 'check_inventory_and_prepare_lists'):
        setattr(farm, name, Mock())
    farm.decided_lists = lambda button, post, category, timer: category != 'nursery'
    farm.post_plant = Mock(return_value=True)

    farm.run()

    farm.check_inventory_and_prepare_lists.assert_not_called()
    assert [call.args[1:3] for call in farm.post_plant.call_args_list] == [('corn', 'farm'), ('apple', 'orchard')]


def test_direct_mine_and_forest_use_configured_items_at_idle_posts():
    cfg = dict(
        IslandMine_Positions=2, IslandForest_Positions=1,
        IslandMine_WorkerFilter='WorkerJuu', IslandForest_WorkerFilter='WorkerJuu',
        IslandMine_MinCopper=5, IslandMine_MinIron=9, IslandForest_MinRaw=9,
        IslandMine_DefaultOre='Silver', IslandForest_DefaultWood='Elegant',
        IslandMine_MineSilver=0, IslandForest_CutElegant=0, task_delay=Mock(),
    )
    with patch.object(Island, '__init__', lambda task, **kwargs: None):
        task = make_island(IslandMineForest, **cfg)
        task.__init__()
    for name in ('goto_postmanage', 'post_manage_mode', 'post_close', 'post_manage_swipe_to_top',
                 'post_manage_down_swipe'):
        setattr(task, name, Mock())
    task.check_inventory_and_prepare_lists = Mock()
    task.post_plant = Mock(return_value=True)
    task.collect_and_detect_post = lambda button, post, category, timer: task.posts[post].update(
        state='working' if post == 'ISLAND_MINE_POST2' else 'idle'
    )

    task.run()
    task.run()

    task.check_inventory_and_prepare_lists.assert_not_called()
    assert [call.args[1] for call in task.post_plant.call_args_list] == ['Copper', 'Raw', 'Iron', 'Raw']
    assert {item['name'] for item in task.inventory_config['mine']['items']} == {
        'Copper', 'Aluminium', 'Iron', 'Sulphur', 'Silver', 'Coal',
    }
    assert task._units_per_run('Raw') == 8


def test_direct_ranch_keeps_feed_gate_before_confirmation():
    ranch = make_island(IslandRancher)
    post = 'ISLAND_RANCH_POST1'
    ranch.ranch_feed_map = {post: 'chicken_feed'}
    ranch.inventory_counts = {'mill': {'chicken_feed': 49}}
    ranch.loop = Mock(return_value=iter([None]))
    ranch.appear = lambda button, **kwargs: button is ui.ISLAND_SELECT_PRODUCT_CHECK
    ranch.appear_then_click = Mock(return_value=False)
    ranch.confirm_production_dispatch = Mock(return_value=True)
    ranch.recover_production_dispatch = Mock()

    assert not ranch.ranch_post_get_and_add(post)
    ranch.confirm_production_dispatch.assert_not_called()
    ranch.recover_production_dispatch.assert_called_once_with(post)

    ranch.loop.return_value = iter([None])
    ranch.inventory_counts['mill']['chicken_feed'] = 50
    assert ranch.ranch_post_get_and_add(post)
    ranch.confirm_production_dispatch.assert_called_once_with(post)


def test_direct_manufacture_uses_order_without_loading_finished_stock():
    task = make_island(IslandManufacture, Industrial_Products='gunpowder > chemicals', task_delay=Mock())
    task.post_buttons = {'INDUSTRIAL_POST1': object()}
    task.time_prefix = 'time_manufacture'
    task.post_manage_swipe_count = 2
    task.manufacture = {'industrial_production': {'items': [{'name': 'chemicals'}, {'name': 'gunpowder'}]}}
    for name in ('goto_postmanage', 'post_manage_mode', 'post_close', 'post_manage_up_swipe', 'post_check'):
        setattr(task, name, Mock())
    task.get_idle_posts = task.get_idle_posts_by_category = Mock(return_value=list(task.post_buttons))
    task.get_warehouse_counts = Mock()
    task.select_product_with_material_check = Mock()
    task.schedule_wood_processing = task.schedule_electronic_processing = task.schedule_handmade = Mock()

    task.run()

    task.get_warehouse_counts.assert_not_called()
    post, products = task.select_product_with_material_check.call_args.args
    assert post == 'INDUSTRIAL_POST1'
    assert [product['name'] for product in products] == ['gunpowder', 'chemicals']


def test_direct_business_uses_only_identified_sales_items():
    shop_name = '有鱼餐馆'
    shop = make_island(IslandBusiness, IslandBusinessShop1_SeasonalFallback='fallback')
    seasonal = {'name': 'seasonal'}
    fallback = {'name': 'fallback'}
    shop.active_products = {shop_name: [seasonal, seasonal]}
    shop.shop_products = {shop_name: [seasonal, fallback]}
    shop.seasonal_replace_enabled = True
    shop.seasonal_threshold = 7
    shop.season = 'spring'
    shop._SEASONAL_REPLACE_CHECKS = (
        (shop_name, {'spring': {'product_name': 'seasonal'}}, 'IslandBusinessShop1_SeasonalFallback', 'p', 'r'),
    )
    shop._check_seasonal_product_quantity_and_replace = Mock()
    shop._click_business_product = Mock(side_effect=lambda product: product is fallback)

    shop._check_seasonal_products_for_batch([{'name': shop_name}])
    assert shop._select_business_product(shop_name) == 1
    assert [call.args[0] for call in shop._click_business_product.call_args_list] == [seasonal, fallback]
    shop._check_seasonal_product_quantity_and_replace.assert_not_called()
