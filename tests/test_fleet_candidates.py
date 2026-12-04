"""指定替补规则和台账身份边界，不读取用户配置或连接设备。"""
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from module.exception import FleetManagementError
from module.runtime.fleet_rotation import parse_rules, has_candidates, validate_fixed_candidates
from module.runtime.fleet_candidates import ledger_candidates
from module.retire.fleet_favourite import FavouriteShips, LedgerShips


def test_candidate_rules_preserve_priority_and_compact_references():
    rule = parse_rules({'1': {'slots': [4], 'candidates': {'4': ['能代', {'id': 7, 'name': '贝尔法斯特'}, '能代']}}})['1']
    assert rule['candidates']['4'] == ['能代', {'id': 7, 'name': '贝尔法斯特'}]
    assert has_candidates(rule)
    assert not has_candidates(dict(rule, slots=[]))


@pytest.mark.parametrize('queues', [[], {'7': []}, {'0': ['能代']}, {'4': '能代'},
    {'4': ['']}, {'4': [{'id': True, 'name': '能代'}]}, {'4': [{'id': -1, 'name': '能代'}]},
    {'4': [{'name': '能代', 'profile': {}}]}, {'4': [' 能代']}, {'4': ['a' * 65]}, {'4': ['能代'] * 101}])
def test_invalid_candidates_are_rejected(queues):
    with pytest.raises(ValueError):
        parse_rules({'1': {'slots': [4], 'candidates': queues}})


def test_rule_size_and_fixed_slots_remain_guarded():
    with pytest.raises(ValueError, match='20000'):
        parse_rules(' ' * 20001)
    rules = parse_rules({'1': {'slots': [4], 'candidates': {'4': ['企业']}}})
    formation = {'main': {'1': [{'name': '企业', 'slot': 1}]}}
    with pytest.raises(ValueError, match='固定'):
        validate_fixed_candidates(rules, formation)
    validate_fixed_candidates(rules, {'vanguard': {'1': [{'name': '企业', 'slot': 4}]}})


def resolve(rows, queue, slot=4):
    with patch('module.runtime.fleet_candidates.FleetDatabase'), patch('module.runtime.fleet_candidates.report_snapshot', return_value={'ships': rows}):
        return ledger_candidates(SimpleNamespace(config_name='isolated-test'), queue, slot)


def card(**fields):
    return dict(dict(id=7, name='能代', group_type=30221, level=80, review=False), **fields)


def test_confirmed_ledger_id_resolves_filters_and_stale_ids_do_not_bind_another_copy():
    found = resolve([card()], [{'id': 7, 'name': '能代'}])
    assert found[0]['_dock_filters'] == {'index': 'cl', 'faction': 'sakura', 'rarity': 'super_rare'}
    assert resolve([card()], [{'id': 8, 'name': '能代'}]) == []
    assert resolve([card(review=True)], ['能代']) == []


def test_duplicate_copies_and_wrong_fleet_side_stop_before_opening_the_picker():
    with pytest.raises(FleetManagementError, match='同名'):
        resolve([card(), card(id=8)], [{'id': 7, 'name': '能代'}])
    with pytest.raises(FleetManagementError, match='前后排'):
        resolve([card()], ['能代'], slot=1)


def test_ledger_queue_skips_excluded_and_reserved_before_game_navigation():
    tool = LedgerShips.__new__(LedgerShips)
    tool.config = SimpleNamespace()
    targets = [dict(name='已毕业'), dict(name='本轮已选'), dict(name='下一艘')]
    selected = dict(name='下一艘', fleet=0)
    with patch('module.runtime.fleet_candidates.ledger_candidates', return_value=targets), patch.object(FavouriteShips, 'find', return_value=selected) as find:
        assert tool.find(1, 4, {'level': 120}, {'已毕业': {'completed_for': {'level': 120}}}, candidates=['ignored'], reserved=['本轮已选']) == selected
    assert find.call_count == 1
    assert find.call_args.kwargs['target']['name'] == '下一艘'


def test_target_filter_search_accepts_live_level_and_skips_unavailable_ships():
    tool = FavouriteShips.__new__(FavouriteShips)
    tool.manager = Mock()
    tool.manager.RESULT_PATH = 'FleetInfo.FleetInfo.Result'
    tool.config = SimpleNamespace(cross_get=lambda *args: {})
    target = card(_dock_filters={'index': 'cl', 'faction': 'sakura', 'rarity': 'super_rare'})
    scanned = dict(name='能代', fleet=0, level=80, emotion=150, busy=False, review=False)
    tool._scan = Mock(return_value=[scanned])
    selected = tool.find(1, 4, {}, {}, target=target, needed=120)
    assert selected['_ledger_id'] == 7
    assert selected['_favourite_only'] is False
    tool.manager.dock_filter_set.assert_called_once_with(sort='level', reset_index=True, **target['_dock_filters'])
    assert all(not call.args[0] for call in tool.manager.dock_favourite_set.call_args_list)
    tool._scan.return_value = [dict(scanned, level=81)]
    assert tool.find(1, 4, {}, {}, target=target, needed=120)['level'] == 81
    for changed in ({'busy': True}, {'emotion': 119}, {'review': True}, {'fleet': 2}):
        tool._scan.return_value = [dict(scanned, **changed)]
        assert tool.find(1, 4, {}, {}, target=target, needed=120) is None
    tool.manager.device.click.assert_not_called()


@pytest.mark.parametrize(('ship_type', 'nationality', 'index', 'faction'), [
    ('超巡', 11, 'vanguard', 'tulipa'), ('导驱', 97, 'vanguard', 'meta'),
    ('运输', 12, 'vanguard', 'pedreria'), ('驱逐', 96, 'dd', 'tempesta'),
])
def test_special_types_and_new_factions_use_supported_filter_options(ship_type, nationality, index, faction):
    info = dict(group_type=30221, type=ship_type, nationality=nationality, rarity='SSR')
    with patch('module.runtime.fleet_candidates.find_ships', return_value=[info]):
        result = resolve([card()], ['能代'])
    assert result[0]['_dock_filters'] == dict(index=index, faction=faction, rarity='super_rare')


def test_game_duplicate_name_and_changed_candidate_stop_before_click():
    tool = FavouriteShips.__new__(FavouriteShips)
    tool.manager = Mock()
    tool.manager.RESULT_PATH = 'FleetInfo.FleetInfo.Result'
    tool.config = SimpleNamespace(cross_get=lambda *args: {})
    target = card(_dock_filters={'index': 'cl', 'faction': 'all', 'rarity': 'all'})
    scanned = dict(name='能代', fleet=0, level=80, emotion=150, busy=False, review=False)
    tool._scan = Mock(return_value=[scanned, dict(scanned, level=81)])
    with pytest.raises(FleetManagementError, match='同名'):
        tool.find(1, 4, {}, {}, target=target)
    candidate = dict(scanned, _ledger_id=7, _favourite_only=False, _dock_filters=target['_dock_filters'])
    tool._scan.return_value = [dict(scanned, level=81)]
    with pytest.raises(FleetManagementError, match='变化'):
        tool.replace(1, 4, candidate)
    tool.manager.device.click.assert_not_called()


def test_config_patch_rejects_fixed_candidates_and_overlong_rules_atomically(tmp_path):
    from module.api.config_service import ConfigService
    from module.api.protocol import ApiError, ConfigChange
    from tests.test_api import fixture
    service = ConfigService(fixture(str(tmp_path)))
    path = service.path('testpilot')
    raw = service.read_json(path)
    raw['FleetInfo']['FleetInfo']['Result'] = {'main': {'1': [{'name': '企业', 'slot': 1}]}}
    path.write_text(json.dumps(raw), encoding='utf-8')
    original = path.read_bytes()
    for value in (json.dumps({'1': {'slots': [4], 'candidates': {'4': ['企业']}}}), ' ' * 20001):
        with pytest.raises(ApiError):
            service.patch('testpilot', None, [ConfigChange(path='FleetInfo.FleetRotation.Rules', value=value)])
        assert path.read_bytes() == original


def test_real_ledger_is_read_without_changing_its_revision_or_cards(tmp_path):
    from module.runtime.fleet_database import FleetDatabase
    from module.runtime.dock_data import report_snapshot
    database = FleetDatabase(tmp_path / 'isolated.json')
    before = report_snapshot(database.load())
    database.patch_cards([dict(name='能代', group_type=30221, level=80, rarity='SSR', base_rarity='SSR')], before['revision'])
    snapshot = report_snapshot(database.load())
    reference = {'id': snapshot['ships'][0]['id'], 'name': '能代'}
    with patch('module.runtime.fleet_candidates.filepath_config', return_value=tmp_path / 'isolated.json'):
        result = ledger_candidates(SimpleNamespace(config_name='isolated'), [reference], 4)
    assert result[0]['name'] == '能代'
    assert report_snapshot(database.load()) == snapshot


def test_dock_candidate_reading_recovers_via_dock_and_targeted_scan_keeps_source_pool():
    from module.retire.assets import DOCK_CHECK
    from module.retire.fleet_management import FleetManagement
    from module.retire.fleet_training import FleetTrainingReader
    reader = FleetTrainingReader.__new__(FleetTrainingReader)
    reader.device = SimpleNamespace(has_cached_image=True, image=object())
    reader.config = SimpleNamespace(cross_get=lambda *args: {'reading': {'fleet': 1, 'slots': [4], 'favourite': False, 'dock': True}})
    reader.manager = Mock()
    reader.appear = lambda button: button is DOCK_CHECK
    reader.ui_back = Mock()
    reader._back_to_details = Mock()
    with patch('module.retire.fleet_training.AffinityReader') as affinity:
        affinity.return_value.read.return_value = None
        reader.recover_page()
    reader.manager.dock_reset.assert_called_once()
    reader._back_to_details.assert_not_called()

    manager = FleetManagement.__new__(FleetManagement)
    manager.RESULT_PATH = 'FleetInfo.FleetInfo.Result'
    manager.config = SimpleNamespace(cross_get=lambda *args: {'vanguard': {'1': [{'slot': 4, 'name': '拉菲', 'level': 80}], '3': [{'slot': 5, 'name': '能代', 'level': 90}]}})
    manager._rotation_pool = {'vanguard': ({'3': [{'name': '能代', 'level': 90}]}, {'3': ['face3']})}
    manager._reference_portraits = {'1': ['face1']}
    manager._scan_category = Mock(return_value={'1': [{'name': '拉菲', 'level': 80, 'emotion': 150}]})
    manager._save_result = Mock()
    manager._rotation_picker = (1, 4)
    with patch('module.retire.fleet_management.FormationDockScanner'):
        manager._scan_rotation_category('vanguard', fleets={1})
    dock, portraits = manager._rotation_pool['vanguard']
    assert '3' in dock and '1' in dock
    assert portraits['3'] == ['face3'] and portraits['1'] == ['face1']
