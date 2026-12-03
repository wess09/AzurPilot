"""港口末行被批量购买按钮遮挡时，仍按固定价格检查余额和购买商品。"""

from unittest.mock import Mock, patch

import numpy as np

from module.base.button import ButtonGrid
from module.os_shop.item import OSShopItemGrid, PortShopItemGrid
from module.os_shop.shop import OSShop


def make_grid(grid_class, names):
    grid = grid_class(ButtonGrid(origin=(836, 519), delta=(160, 0), button_shape=(98, 98),
                                grid_shape=(2, 1)), templates={})
    grid.match_template = Mock(side_effect=names)
    grid.match_cost_template = Mock(return_value='PurpleCoins')
    grid.amount_ocr = Mock()
    grid.amount_ocr.ocr_batch_with_validation.return_value = [1, 1]
    grid.price_ocr = Mock()
    grid.price_ocr.ocr.return_value = [5, 0]
    grid.counter_ocr = Mock()
    grid.counter_ocr.ocr.return_value = [[1, 1], [2, 2]]
    return grid


def test_port_shop_keeps_items_with_obscured_price_and_currency():
    image = np.full((720, 1280, 3), 255, dtype=np.uint8)
    image[641:685, 940:1150] = (30, 100, 240)
    grid = make_grid(PortShopItemGrid, ['OrdnanceTestingReportT3', 'GearDesignPlanT3'])
    # 纸面图案也可能让数量 1 被读成 21；固定单份价格不能随该误读放大。
    grid.amount_ocr.ocr_batch_with_validation.return_value = [21, 1]

    items = grid.predict(image, counter=True, shop_index=3, scroll_pos=1.0)

    assert [(item.name, item.cost, item.price, item.count) for item in items] == [
        ('OrdnanceTestingReportT3', 'PurpleCoins', 500, 1),
        ('GearDesignPlanT3', 'PurpleCoins', 300, 2),
    ]
    assert all(item.shop_index == 3 and item.scroll_pos == 1.0 for item in items)
    assert [item.amount for item in items] == [1, 1]
    grid.match_cost_template.assert_not_called()
    grid.price_ocr.ocr.assert_not_called()

    # Issue #1547：116 紫币买不起 500 的实验计划，应在点击商品前跳过。
    shop = object.__new__(OSShop)
    shop.config = Mock()
    shop.device = Mock()
    shop.os_shop_get_coins = Mock()
    shop.scan_all = Mock(return_value=items)
    shop.items_filter_in_os_shop = lambda items: items
    shop.get_currency_coins = Mock(return_value=116)
    shop.is_coins_both_not_enough = Mock(return_value=False)
    shop.os_shop_buy_execute = Mock()
    with patch('module.os_shop.shop.logger'):
        assert shop.handle_port_supply_buy()
    shop.os_shop_buy_execute.assert_not_called()
    shop.device.click.assert_not_called()


def test_port_shop_unknown_item_is_not_assigned_a_guessed_price():
    grid = make_grid(PortShopItemGrid, ['UnknownItem', 'ActionPoint100'])
    items = grid.predict(np.full((720, 1280, 3), 255, dtype=np.uint8))
    assert [(item.name, item.cost, item.price) for item in items] == [
        ('ActionPoint100', 'YellowCoins', 5000),
    ]


def test_akashi_shop_still_recognizes_currency_and_price():
    grid = make_grid(OSShopItemGrid, ['OrdnanceTestingReportT3', 'GearDesignPlanT3'])
    grid.price_ocr.ocr.return_value = [600, 400]
    items = grid.predict(np.full((720, 1280, 3), 255, dtype=np.uint8))
    assert [item.price for item in items] == [600, 400]
    assert grid.match_cost_template.call_count == 2
    grid.price_ocr.ocr.assert_called_once()
