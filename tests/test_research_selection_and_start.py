"""科研名称纠错/查表兜底与启动状态机回归测试。"""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from module.exception import GameTooManyClickError
from module.research.assets import DETAIL_NEXT, RESEARCH_START, RESEARCH_STOP, RESEARCH_UNAVAILABLE
from module.research.project import ResearchProject
from module.research.research import RewardResearch
from module.research.selector import FILTER, RESEARCH_ENTRANCE


class ResearchProjectFallbackTests(unittest.TestCase):
    def test_s9_dr_05_prefixless_and_dirty_suffix(self):
        for raw_name in ('-037-ULC', '-037-UL', '037-ULC', '0-037-ULC', '0-037-UL'):
            with self.subTest(raw_name=raw_name):
                p = ResearchProject(raw_name, 9)
                self.assertTrue(p.valid)
                self.assertEqual(p.name, 'D-037-UL')
                self.assertEqual(p.duration, '0.5')
                self.assertEqual(p.ship, 'valparaiso')
                self.assertEqual(p.ship_rarity, 'dr')

        for raw_name in ('-081-ULC', '081-UL'):
            with self.subTest(raw_name=raw_name):
                p = ResearchProject(raw_name, 9)
                self.assertTrue(p.valid)
                self.assertEqual(p.name, 'D-081-UL')
                self.assertEqual(p.duration, '0.5')

    def test_prefixless_resolves_by_series_not_global_d_numbers(self):
        p = ResearchProject('-368-ML', 9)
        self.assertTrue(p.valid)
        self.assertEqual(p.name, 'Q-368-MI')
        self.assertEqual(p.genre, 'Q')

    def test_unique_number_fallback_extracts_number_without_prefix(self):
        p = ResearchProject('037-XX', 9)
        self.assertTrue(p.valid)
        self.assertEqual(p.name, 'D-037-UL')
        self.assertEqual(p.duration, '0.5')

    def test_missing_second_hyphen_number_fallback_preserved(self):
        for raw_name in ('D-037ULC', 'D-0370C', '0-037ULC', '0-0370C'):
            with self.subTest(raw_name=raw_name):
                p = ResearchProject(raw_name, 9)
                self.assertTrue(p.valid)
                self.assertEqual(p.name, 'D-037-UL')
                self.assertEqual(p.duration, '0.5')

    def test_suffix_stripped_fallback_requires_unique_match(self):
        ambiguous = ResearchProject('Q-002', 1)
        self.assertFalse(ambiguous.valid)

        unique = ResearchProject('D-037', 9)
        self.assertTrue(unique.valid)
        self.assertEqual(unique.name, 'D-037-UL')

    def test_ambiguous_collisions_and_garbage_stay_invalid(self):
        invalid_cases = (
            ('063-UL', 4),  # D-063-UL vs H-063-UL
            ('068-UL', 4),  # D-068-UL vs Q-068-UL
            ('368-MI', 4),  # D-368-MI vs Q-368-MI
            ('339-MI', 6),  # D-339-MI vs H-339-MI
            ('387-MI', 8),  # D-387-MI vs H-387-MI
            ('-57-MI', 9),
            ('030724I', 9),
            ('', 9),
        )
        for raw_name, series in invalid_cases:
            with self.subTest(raw_name=raw_name, series=series):
                p = ResearchProject(raw_name, series)
                self.assertFalse(p.valid)

    def test_existing_normalization_rules_preserved(self):
        cases = (
            ('I-483-RF', 6, 'D-483-RF'),
            ('H339-MI', 9, 'H-339-MI'),
            ('G-185-MI', 9, 'C-185-MI'),
            ('316-MI', 9, 'E-315-MI'),
            ('D-063-0C', 4, 'D-063-UL'),
        )
        for raw_name, series, expected in cases:
            with self.subTest(raw_name=raw_name, series=series):
                p = ResearchProject(raw_name, series)
                self.assertTrue(p.valid)
                self.assertEqual(p.name, expected)

    def test_filter_ranks_recovered_dr05_first(self):
        projects = [
            ResearchProject('C-153-MI', 8),
            ResearchProject('Q-251-MI', 9),
            ResearchProject('-037-ULC', 9),
            ResearchProject('G-236-MI', 7),
            ResearchProject('Q-289-MI', 9),
        ]
        FILTER.load('S9-DR0.5 > S9-Q2 > reset > shortest')
        result = FILTER.apply(projects, func=lambda p: p.valid)
        self.assertEqual(str(result[0]), 'S9 D-037-UL')


class _FakeTimer:
    def __init__(self, limit, reached_seq=None):
        self.limit = limit
        self._reached_seq = list(reached_seq) if reached_seq is not None else None
        self._cleared = False
        self.reset_count = 0

    def reached(self):
        if self._cleared:
            self._cleared = False
            return True
        if self._reached_seq is not None:
            return self._reached_seq.pop(0) if self._reached_seq else True
        return True

    def reset(self):
        self.reset_count += 1
        return self

    def clear(self):
        self._cleared = True
        return self


class ResearchStartStateMachineTests(unittest.TestCase):
    def make_harness(self, projects, *, initial_offset=0):
        research = object.__new__(RewardResearch)
        research.config = SimpleNamespace()
        research.projects = list(projects)
        research._research_project_offset = initial_offset
        research.research_project_started = None

        state = {
            'carousel': list(projects),
            'in_detail': False,
            'detail_project': None,
            'start_visible': False,
            'stop_visible': False,
            'unavailable_visible': False,
            'max_rgb': 255,
            'entrance_clicks': [],
            'start_clicks': [],
            'detail_quits': 0,
            'list_inits': 0,
            'start_interval_ready': True,
            'on_entrance': None,
            'on_start': None,
            'on_screenshot': None,
        }

        def click(btn):
            if btn in RESEARCH_ENTRANCE:
                slot = RESEARCH_ENTRANCE.index(btn)
                clicked_proj = state['carousel'][slot]
                state['entrance_clicks'].append((slot, str(clicked_proj)))
                if state['on_entrance']:
                    state['on_entrance'](slot, clicked_proj, state)
                else:
                    # 默认模拟游戏 5 卡轮播：点 slot 会将其旋至中央(2)并展开详情页
                    shift = (slot - 2) % 5
                    state['carousel'] = state['carousel'][shift:] + state['carousel'][:shift]
                    state['in_detail'] = True
                    state['detail_project'] = state['carousel'][2]
                    state['start_visible'] = True
            elif btn is RESEARCH_START:
                state['start_clicks'].append(str(state['detail_project']))
                state['start_interval_ready'] = False
                if state['on_start']:
                    state['on_start'](state)

        def screenshot():
            if state['on_screenshot']:
                state['on_screenshot'](state)

        def appear(btn, offset=0, interval=0, similarity=0.85, threshold=10, page_check=False):
            if btn is RESEARCH_STOP:
                return state['stop_visible']
            if btn is RESEARCH_UNAVAILABLE:
                return state['unavailable_visible']
            if btn is DETAIL_NEXT:
                return state['in_detail']
            if btn is RESEARCH_START:
                if not state['start_visible']:
                    return False
                if interval and not state['start_interval_ready']:
                    return False
                return True
            return False

        def research_detail_quit():
            state['detail_quits'] += 1
            state['in_detail'] = False
            state['detail_project'] = None
            state['start_visible'] = False
            state['stop_visible'] = False
            state['unavailable_visible'] = False

        def research_project_list_init(from_queue=False):
            state['list_inits'] += 1
            research._research_project_offset = 0
            research.projects = list(state['carousel'])

        def appear_then_click(btn, screenshot=False, genre='items', offset=0, interval=0, similarity=0.85, threshold=30):
            if appear(btn, offset=offset, interval=interval, similarity=similarity, threshold=threshold):
                click(btn)
                return True
            return False

        research.device = SimpleNamespace(
            image=np.zeros((720, 1280, 3), dtype=np.uint8),
            click=click,
            screenshot=screenshot,
            sleep=lambda _: None,
        )
        research.image_crop = lambda *args, **kwargs: np.full((10, 10, 3), state['max_rgb'], dtype=np.uint8)
        research.is_in_research = lambda: True
        research.appear = appear
        research.appear_then_click = appear_then_click
        research.get_interval_timer = lambda button, interval=3, renew=True: SimpleNamespace(
            reached=lambda: state['start_interval_ready']
        )
        research.handle_popup_confirm = lambda name: False
        research.ensure_research_stable = lambda: None
        research.interval_clear = lambda buttons: state.__setitem__('start_interval_ready', True)
        research.popup_interval_clear = lambda: None
        research.research_detail_quit = research_detail_quit
        research.research_queue_add = lambda: True
        research.research_project_list_init = research_project_list_init

        return research, state

    def sample_projects(self):
        return [
            ResearchProject('C-153-MI', 8),
            ResearchProject('Q-251-MI', 9),
            ResearchProject('D-037-UL', 9),
            ResearchProject('G-236-MI', 7),
            ResearchProject('Q-289-MI', 9),
        ]

    def test_offset_updates_immediately_after_opening_detail_prevents_wrong_card(self):
        projects = self.sample_projects()
        target = projects[1]  # S9 Q-251-MI (index=1)
        research, state = self.make_harness(projects)
        step = {'n': 0}

        def on_screenshot(st):
            step['n'] += 1
            if step['n'] == 2:
                # 首次打开详情后，模拟弹窗异常并退回列表，但轮播已经平移
                st['in_detail'] = False
                st['start_visible'] = False
                st['detail_project'] = None
                st['start_interval_ready'] = True
            elif step['n'] == 3:
                st['stop_visible'] = True

        state['on_screenshot'] = on_screenshot
        research._inspect_research_detail = lambda p: 'match' if str(state['detail_project']) == str(p) else 'mismatch'

        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)):
            result = research.research_project_start(target, add_queue=False)

        self.assertTrue(result)
        self.assertEqual(research._research_project_offset, (1 - 2) % 5)
        self.assertEqual(state['entrance_clicks'], [(1, 'S9 Q-251-MI'), (2, 'S9 Q-251-MI')])
        self.assertEqual(state['start_clicks'], ['S9 Q-251-MI'])

    def test_swallowed_entrance_click_keeps_old_offset(self):
        projects = self.sample_projects()
        target = projects[1]
        research, state = self.make_harness(projects)
        attempts = {'n': 0}

        def on_entrance(slot, clicked_proj, st):
            attempts['n'] += 1
            if attempts['n'] == 1:
                # 第一次点击被吞，未展开详情页也不旋转轮播
                return
            shift = (slot - 2) % 5
            st['carousel'] = st['carousel'][shift:] + st['carousel'][:shift]
            st['in_detail'] = True
            st['detail_project'] = st['carousel'][2]
            st['start_visible'] = True

        def on_start(st):
            st['stop_visible'] = True

        state['on_entrance'] = on_entrance
        state['on_start'] = on_start
        research._inspect_research_detail = lambda p: 'match'

        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)):
            result = research.research_project_start(target, add_queue=False)

        self.assertTrue(result)
        self.assertEqual(state['entrance_clicks'], [(1, 'S9 Q-251-MI'), (1, 'S9 Q-251-MI')])
        self.assertEqual(state['start_clicks'], ['S9 Q-251-MI'])

    def test_timeout_while_in_detail_does_not_click_entrance(self):
        projects = self.sample_projects()
        target = projects[1]
        research, state = self.make_harness(projects)
        ticks = {'n': 0}

        def on_screenshot(st):
            ticks['n'] += 1
            if ticks['n'] == 3:
                st['stop_visible'] = True

        state['on_screenshot'] = on_screenshot
        research._inspect_research_detail = lambda p: 'match'

        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)):
            result = research.research_project_start(target, add_queue=False)

        self.assertTrue(result)
        self.assertEqual(len(state['entrance_clicks']), 1)

    def test_click_count_limit_raises_before_clicking_start_on_wrong_card(self):
        projects = self.sample_projects()
        target = projects[1]
        research, state = self.make_harness(projects)

        # 模拟 3 次入口点击均未能进入正确启动状态
        def on_entrance(slot, clicked_proj, st):
            st['in_detail'] = False
            st['start_visible'] = False

        state['on_entrance'] = on_entrance

        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)):
            with self.assertRaises(GameTooManyClickError):
                research.research_project_start(target, add_queue=False)

        self.assertEqual(len(state['entrance_clicks']), 3)
        self.assertEqual(state['start_clicks'], [])

    def test_start_click_limit_raises_before_fourth_start_click(self):
        projects = self.sample_projects()
        target = projects[2]
        research, state = self.make_harness(projects)
        state['in_detail'] = True
        state['detail_project'] = target
        state['start_visible'] = True
        state['on_screenshot'] = lambda st: st.__setitem__('start_interval_ready', True)
        research._inspect_research_detail = lambda p: 'match'

        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)):
            with self.assertRaises(GameTooManyClickError):
                research.research_project_start(target, add_queue=False)

        self.assertEqual(len(state['start_clicks']), 3)

    def test_detail_mismatch_blocks_start_and_resyncs_once(self):
        projects = self.sample_projects()
        target = projects[1]  # S9 Q-251-MI
        wrong = projects[0]   # S8 C-153-MI
        research, state = self.make_harness(projects)
        # 初始轮播已错位：C-153-MI 被放在了 slot 1
        state['carousel'] = [projects[4], wrong, target, projects[2], projects[3]]
        state['on_start'] = lambda st: st.__setitem__('stop_visible', True)
        research._inspect_research_detail = lambda p: 'match' if str(state['detail_project']) == str(p) else 'mismatch'

        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)):
            result = research.research_project_start(target, add_queue=False)

        self.assertTrue(result)
        self.assertEqual(state['detail_quits'], 2)  # 1 次错卡退回 + 1 次启动完成后退出
        self.assertEqual(state['list_inits'], 1)
        self.assertEqual(state['start_clicks'], ['S9 Q-251-MI'])

    def test_repeated_detail_mismatch_returns_none_without_clicking_start(self):
        projects = self.sample_projects()
        target = projects[1]
        wrong = projects[0]
        research, state = self.make_harness(projects)
        state['in_detail'] = True
        state['detail_project'] = wrong
        state['start_visible'] = True
        research._inspect_research_detail = lambda p: 'mismatch'

        def on_entrance(slot, clicked_proj, st):
            st['in_detail'] = True
            st['detail_project'] = wrong
            st['start_visible'] = True

        state['on_entrance'] = on_entrance

        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)):
            result = research.research_project_start(target, add_queue=False)

        self.assertIsNone(result)
        self.assertEqual(state['start_clicks'], [])
        self.assertEqual(state['list_inits'], 1)

    def test_int_project_skips_detail_verification(self):
        projects = self.sample_projects()
        research, state = self.make_harness(projects)

        def on_entrance(slot, clicked_proj, st):
            st['in_detail'] = True
            st['detail_project'] = clicked_proj
            st['stop_visible'] = True

        state['on_entrance'] = on_entrance
        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)), \
             patch('module.research.research.get_detail_series') as mock_series, \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr') as mock_ocr:
            result = research.research_project_start(2, add_queue=True)
            self.assertTrue(research._verify_research_detail(2))

        self.assertTrue(result)
        mock_series.assert_not_called()
        mock_ocr.assert_not_called()
        self.assertEqual(state['entrance_clicks'], [(2, 'S9 D-037-UL')])

    def test_verify_research_detail_flags_series_and_duration_conflicts(self):
        research = object.__new__(RewardResearch)
        research.device = SimpleNamespace(image=np.zeros((720, 1280, 3), dtype=np.uint8))
        target = ResearchProject('Q-251-MI', 9)

        with patch('module.research.research.get_detail_series', return_value=8), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 21600)):
            self.assertFalse(research._verify_research_detail(target))

        with patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 21600)):
            self.assertFalse(research._verify_research_detail(target))

        with patch('module.research.research.get_detail_series', return_value=8), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 7200)):
            self.assertFalse(research._verify_research_detail(target))

        # 两项均未识别（0 / 0）时不得放行
        with patch('module.research.research.get_detail_series', return_value=0), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 0)):
            self.assertEqual(research._inspect_research_detail(target), 'unverified')
            self.assertFalse(research._verify_research_detail(target))

        # 同期同时长存在多候选时，仅匹配期数和时长不足以放行，需进一步核实名称/编号或舰船
        with patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 7200)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value='Q-251-MI'), \
             patch('module.research.research.get_research_cost_jp', return_value={'need_coin': False, 'need_cube': False, 'need_part': True}):
            self.assertEqual(research._inspect_research_detail(target), 'match')
            self.assertTrue(research._verify_research_detail(target))

        # 唯一（期数, 时长）项目无需额外二次识别
        unique_project = ResearchProject('G-412-MI', 9)
        with patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 5400)):
            self.assertEqual(research._inspect_research_detail(unique_project), 'match')

        # 优先使用 project.data['time'] 原始秒数，避免 duration 格式化截断末尾零
        long_project = SimpleNamespace(raw_series=9, series='S9', duration='1', data={'time': 36000})
        with patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 36000)):
            self.assertEqual(research._inspect_research_detail(long_project), 'match')

    def test_ambiguous_series_duration_checks_number_and_ship(self):
        research = object.__new__(RewardResearch)
        research.device = SimpleNamespace(image=np.zeros((720, 1280, 3), dtype=np.uint8))
        target = ResearchProject('D-037-UL', 9)  # S9, 1800s, valparaiso

        # D-081-UL 也是 S9 / 1800s，但名称不同
        with patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value='D-081-UL'), \
             patch('module.research.research.get_research_ship_jp', return_value=''):
            self.assertEqual(research._inspect_research_detail(target), 'mismatch')
            self.assertFalse(research._verify_research_detail(target))

        # 名称未读出但舰船蓝图冲突（maximmelmann != valparaiso）
        with patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value=''), \
             patch('module.research.research.get_research_ship_jp', return_value='maximmelmann'):
            self.assertEqual(research._inspect_research_detail(target), 'mismatch')
            self.assertFalse(research._verify_research_detail(target))

        # 名称和舰船均未读出时返回 unverified，不直接放行
        with patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value=''), \
             patch('module.research.research.get_research_ship_jp', return_value=''):
            self.assertEqual(research._inspect_research_detail(target), 'unverified')
            self.assertFalse(research._verify_research_detail(target))

        # 名称未读出但舰船蓝图匹配（valparaiso）则放行
        with patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value=''), \
             patch('module.research.research.get_research_ship_jp', return_value='valparaiso'):
            self.assertEqual(research._inspect_research_detail(target), 'match')
            self.assertTrue(research._verify_research_detail(target))

        # S4 063-UL 同期同编号存在 D-063-UL / H-063-UL，仅凭编号不足以确认，需舰船蓝图确认
        s4_target = ResearchProject('D-063-UL', 4)
        with patch('module.research.research.get_detail_series', return_value=4), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value='063-UL'), \
             patch('module.research.research.get_research_ship_jp', return_value=''):
            self.assertEqual(research._inspect_research_detail(s4_target), 'unverified')
            self.assertFalse(research._verify_research_detail(s4_target))

        with patch('module.research.research.get_detail_series', return_value=4), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value='063-UL'), \
             patch('module.research.research.get_research_ship_jp', return_value='hakuryu'):
            self.assertEqual(research._inspect_research_detail(s4_target), 'match')
            self.assertTrue(research._verify_research_detail(s4_target))

    def test_same_series_duration_wrong_ship_never_clicks_start(self):
        d037 = ResearchProject('D-037-UL', 9)
        d081 = ResearchProject('D-081-UL', 9)
        projects = [d081, d037, ResearchProject('C-153-MI', 8), ResearchProject('G-236-MI', 7), ResearchProject('Q-289-MI', 9)]
        research, state = self.make_harness(projects)
        state['in_detail'] = True
        state['detail_project'] = d081
        state['start_visible'] = True

        def on_entrance(slot, clicked_proj, st):
            st['in_detail'] = True
            st['detail_project'] = d081
            st['start_visible'] = True

        state['on_entrance'] = on_entrance
        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)), \
             patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value='D-081-UL'), \
             patch('module.research.research.get_research_ship_jp', return_value='maximmelmann'):
            result = research.research_project_start(d037, add_queue=False)

        self.assertIsNone(result)
        self.assertEqual(state['start_clicks'], [])
        self.assertEqual(state['list_inits'], 1)

    def test_unreadable_detail_re_screenshots_and_recovers(self):
        projects = self.sample_projects()
        target = projects[2]  # S9 D-037-UL
        research, state = self.make_harness(projects)
        state['in_detail'] = True
        state['detail_project'] = target
        state['start_visible'] = True
        state['on_start'] = lambda st: st.__setitem__('stop_visible', True)

        series_seq = iter([0, 0, 9])
        dur_seq = iter([0, 0, 1800])
        screenshots = {'n': 0}

        def on_screenshot(st):
            screenshots['n'] += 1

        state['on_screenshot'] = on_screenshot
        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)), \
             patch('module.research.research.get_detail_series', side_effect=lambda _: next(series_seq)), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', side_effect=lambda _: SimpleNamespace(total_seconds=lambda v=next(dur_seq): v)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value='D-037-UL'), \
             patch('module.research.research.get_research_ship_jp', return_value='valparaiso'):
            result = research.research_project_start(target, add_queue=False)

        self.assertTrue(result)
        self.assertEqual(screenshots['n'], 3)  # 2 次重截 + 1 次点击后确认 RESEARCH_STOP
        self.assertEqual(state['list_inits'], 0)
        self.assertEqual(state['start_clicks'], ['S9 D-037-UL'])

    def test_persistent_unreadable_detail_exits_and_never_clicks_start(self):
        projects = self.sample_projects()
        target = projects[2]  # S9 D-037-UL
        research, state = self.make_harness(projects)
        state['in_detail'] = True
        state['detail_project'] = target
        state['start_visible'] = True

        def on_entrance(slot, clicked_proj, st):
            st['in_detail'] = True
            st['detail_project'] = target
            st['start_visible'] = True

        state['on_entrance'] = on_entrance
        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)), \
             patch('module.research.research.get_detail_series', return_value=0), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 0)):
            result = research.research_project_start(target, add_queue=False)

        self.assertIsNone(result)
        self.assertEqual(state['start_clicks'], [])
        self.assertEqual(state['list_inits'], 1)
        self.assertEqual(state['detail_quits'], 2)

    def test_third_entrance_click_in_detail_does_not_abort(self):
        projects = self.sample_projects()
        target = projects[1]
        research, state = self.make_harness(projects)
        attempts = {'n': 0}

        def on_entrance(slot, clicked_proj, st):
            attempts['n'] += 1
            if attempts['n'] < 3:
                return
            shift = (slot - 2) % 5
            st['carousel'] = st['carousel'][shift:] + st['carousel'][:shift]
            st['in_detail'] = True
            st['detail_project'] = st['carousel'][2]
            st['start_visible'] = False

        ticks = {'n': 0}

        def on_screenshot(st):
            if st['in_detail']:
                ticks['n'] += 1
                if ticks['n'] == 2:
                    st['start_visible'] = True

        state['on_entrance'] = on_entrance
        state['on_screenshot'] = on_screenshot
        state['on_start'] = lambda st: st.__setitem__('stop_visible', True)
        research._inspect_research_detail = lambda p: 'match'

        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)):
            result = research.research_project_start(target, add_queue=False)

        self.assertTrue(result)
        self.assertEqual(len(state['entrance_clicks']), 3)
        self.assertEqual(state['start_clicks'], ['S9 Q-251-MI'])

    def test_research_stop_on_mismatched_project_resyncs_instead_of_accepting(self):
        projects = self.sample_projects()
        target = projects[1]  # S9 Q-251-MI
        wrong = projects[0]   # S8 C-153-MI
        research, state = self.make_harness(projects)
        # 首次错位：slot 1 实际是已在运行的错卡
        state['carousel'] = [projects[4], wrong, target, projects[2], projects[3]]
        research._inspect_research_detail = lambda p: 'match' if str(state['detail_project']) == str(p) else 'mismatch'

        def on_entrance(slot, clicked_proj, st):
            shift = (slot - 2) % 5
            st['carousel'] = st['carousel'][shift:] + st['carousel'][:shift]
            st['in_detail'] = True
            st['detail_project'] = st['carousel'][2]
            if st['detail_project'] is wrong:
                st['stop_visible'] = True
                st['start_visible'] = False
            else:
                st['start_visible'] = True
                st['stop_visible'] = False

        state['on_entrance'] = on_entrance
        state['on_start'] = lambda st: st.__setitem__('stop_visible', True)

        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)):
            result = research.research_project_start(target, add_queue=False)

        self.assertTrue(result)
        self.assertEqual(state['list_inits'], 1)
        self.assertEqual(state['start_clicks'], ['S9 Q-251-MI'])

    def test_post_start_ocr_flicker_on_research_stop_does_not_abandon_started_project(self):
        projects = self.sample_projects()
        target = projects[1]
        research, state = self.make_harness(projects)
        verify_results = iter(['match', 'mismatch'])
        research._inspect_research_detail = lambda p: next(verify_results)
        state['on_start'] = lambda st: st.__setitem__('stop_visible', True)

        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)), \
             patch('module.statistics.resource_tracking.record_research_cost') as mock_cost:
            result = research.research_project_start(target, add_queue=False)

        self.assertTrue(result)
        self.assertIs(research.research_project_started, target)
        self.assertEqual(state['list_inits'], 0)
        self.assertEqual(state['start_clicks'], ['S9 Q-251-MI'])
        mock_cost.assert_called_once_with(research.config, target)

    def test_blueprint_mismatch_vetoes_even_when_detail_name_matches(self):
        d037 = ResearchProject('D-037-UL', 9)
        d081 = ResearchProject('D-081-UL', 9)
        research = object.__new__(RewardResearch)
        research.device = SimpleNamespace(image=np.zeros((720, 1280, 3), dtype=np.uint8))

        # 名称 OCR 误读为 D-037-UL，但蓝图识别为 maximmelmann，仍必须否决
        with patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value='D-037-UL'), \
             patch('module.research.research.get_research_ship_jp', return_value='maximmelmann'):
            self.assertEqual(research._inspect_research_detail(d037), 'mismatch')
            self.assertFalse(research._verify_research_detail(d037))

        # 蓝图无法识别时，保留名称确认结果
        with patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value='D-037-UL'), \
             patch('module.research.research.get_research_ship_jp', return_value=''):
            self.assertEqual(research._inspect_research_detail(d037), 'match')
            self.assertTrue(research._verify_research_detail(d037))

        # 状态机端到端：名称误读匹配但蓝图冲突时不得点击 RESEARCH_START
        projects = [d081, d037, ResearchProject('C-153-MI', 8), ResearchProject('G-236-MI', 7), ResearchProject('Q-289-MI', 9)]
        sm_research, state = self.make_harness(projects)
        state['in_detail'] = True
        state['detail_project'] = d081
        state['start_visible'] = True

        def on_entrance(slot, clicked_proj, st):
            st['in_detail'] = True
            st['detail_project'] = d081
            st['start_visible'] = True

        state['on_entrance'] = on_entrance
        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)), \
             patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value='D-037-UL'), \
             patch('module.research.research.get_research_ship_jp', return_value='maximmelmann'):
            result = sm_research.research_project_start(d037, add_queue=False)

        self.assertIsNone(result)
        self.assertEqual(state['start_clicks'], [])
        self.assertEqual(state['list_inits'], 1)

    def test_q_cost_icon_fallback_and_conflict_veto(self):
        q051 = ResearchProject('Q-051-UL', 9)  # need_coin=True, need_part=True
        q251 = ResearchProject('Q-251-MI', 9)  # need_coin=False, need_part=True
        research = object.__new__(RewardResearch)
        research.device = SimpleNamespace(image=np.zeros((720, 1280, 3), dtype=np.uint8))

        # Q-0.5h 名称 OCR 为空，但消耗为金币+部件（无魔方） -> 放行
        with patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value=''), \
             patch('module.research.research.get_research_cost_jp', return_value={'need_coin': True, 'need_cube': False, 'need_part': True}):
            self.assertEqual(research._inspect_research_detail(q051), 'match')

        # 检测到魔方消耗（D/H 特征）时，即使名称 OCR 误读为 Q-051-UL 或为空也必须否决
        for ocr_name in ('Q-051-UL', ''):
            with self.subTest(ocr_name=ocr_name):
                with patch('module.research.research.get_detail_series', return_value=9), \
                     patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
                     patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value=ocr_name), \
                     patch('module.research.research.get_research_cost_jp', return_value={'need_coin': True, 'need_cube': True, 'need_part': False}):
                    self.assertEqual(research._inspect_research_detail(q051), 'mismatch')

        # 名称为空且未识别到部件消耗 -> unverified
        for cost in (
            {'need_coin': True, 'need_cube': False, 'need_part': False},
            {'need_coin': False, 'need_cube': False, 'need_part': False},
        ):
            with self.subTest(cost=cost):
                with patch('module.research.research.get_detail_series', return_value=9), \
                     patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
                     patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value=''), \
                     patch('module.research.research.get_research_cost_jp', return_value=cost):
                    self.assertEqual(research._inspect_research_detail(q051), 'unverified')

        # 不耗金币的 Q-251-MI 检测到金币消耗 -> mismatch
        with patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 7200)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value=''), \
             patch('module.research.research.get_research_cost_jp', return_value={'need_coin': True, 'need_cube': False, 'need_part': False}):
            self.assertEqual(research._inspect_research_detail(q251), 'mismatch')

        # 状态机端到端：Q 目标遇到魔方消耗冲突时不得点击 RESEARCH_START
        projects = [q051, ResearchProject('D-037-UL', 9), ResearchProject('C-153-MI', 8), ResearchProject('G-236-MI', 7), ResearchProject('Q-289-MI', 9)]
        sm_research, state = self.make_harness(projects)
        state['in_detail'] = True
        state['detail_project'] = projects[1]
        state['start_visible'] = True

        def on_entrance(slot, clicked_proj, st):
            st['in_detail'] = True
            st['detail_project'] = projects[1]
            st['start_visible'] = True

        state['on_entrance'] = on_entrance
        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)), \
             patch('module.research.research.get_detail_series', return_value=9), \
             patch('module.research.research.OCR_DETAIL_DURATION.ocr', return_value=SimpleNamespace(total_seconds=lambda: 1800)), \
             patch('module.research.research.OCR_DETAIL_NAME.ocr', return_value='Q-051-UL'), \
             patch('module.research.research.get_research_cost_jp', return_value={'need_coin': True, 'need_cube': True, 'need_part': False}):
            result = sm_research.research_project_start(q051, add_queue=False)

        self.assertIsNone(result)
        self.assertEqual(state['start_clicks'], [])
        self.assertEqual(state['list_inits'], 1)

    def test_unavailable_on_mismatched_card_resyncs_and_starts_target(self):
        q051 = ResearchProject('Q-051-UL', 9)
        d037 = ResearchProject('D-037-UL', 9)
        projects = [q051, d037, ResearchProject('C-153-MI', 8), ResearchProject('G-236-MI', 7), ResearchProject('Q-289-MI', 9)]
        research, state = self.make_harness(projects)
        # 轮播错位：slot 0 实际是资源不足置灰的 D-037-UL，而不是目标 Q-051-UL
        state['carousel'] = [d037, q051, projects[2], projects[3], projects[4]]
        research._inspect_research_detail = lambda p: 'match' if str(state['detail_project']) == str(p) else 'mismatch'

        def on_entrance(slot, clicked_proj, st):
            shift = (slot - 2) % 5
            st['carousel'] = st['carousel'][shift:] + st['carousel'][:shift]
            st['in_detail'] = True
            st['detail_project'] = st['carousel'][2]
            if st['detail_project'] is d037:
                st['unavailable_visible'] = True
                st['max_rgb'] = 200
                st['start_visible'] = False
            else:
                st['unavailable_visible'] = False
                st['max_rgb'] = 255
                st['start_visible'] = True

        state['on_entrance'] = on_entrance
        state['on_start'] = lambda st: st.__setitem__('stop_visible', True)

        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)):
            result = research.research_project_start(q051, add_queue=False)

        self.assertTrue(result)
        self.assertEqual(state['list_inits'], 1)
        self.assertEqual(state['start_clicks'], ['S9 Q-051-UL'])

        # 若确实是目标项目本身资源不足，则直接返回 False，不做多余重识别
        research2, state2 = self.make_harness(projects)
        state2['in_detail'] = True
        state2['detail_project'] = q051
        state2['unavailable_visible'] = True
        state2['max_rgb'] = 200
        state2['start_visible'] = False
        research2._inspect_research_detail = lambda p: 'match'

        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)):
            result2 = research2.research_project_start(q051, add_queue=False)

        self.assertFalse(result2)
        self.assertEqual(state2['list_inits'], 0)
        self.assertEqual(state2['start_clicks'], [])

    def test_mismatch_after_three_entrance_clicks_still_allows_single_resync(self):
        target = ResearchProject('D-037-UL', 9)
        wrong = ResearchProject('C-153-MI', 8)
        projects = [wrong, target, ResearchProject('G-236-MI', 7), ResearchProject('Q-251-MI', 9), ResearchProject('Q-289-MI', 9)]
        research, state = self.make_harness(projects)
        # 初始错位：slot 1 实际为 wrong
        state['carousel'] = [projects[4], wrong, target, projects[2], projects[3]]
        attempts = {'n': 0}

        def on_entrance(slot, clicked_proj, st):
            attempts['n'] += 1
            if attempts['n'] < 3:
                # 前两次入口点击被吞，第 3 次才打开错卡（此时 click_count == 3）
                return
            shift = (slot - 2) % 5
            st['carousel'] = st['carousel'][shift:] + st['carousel'][:shift]
            st['in_detail'] = True
            st['detail_project'] = st['carousel'][2]
            st['start_visible'] = True

        state['on_entrance'] = on_entrance
        state['on_start'] = lambda st: st.__setitem__('stop_visible', True)
        research._inspect_research_detail = lambda p: 'match' if str(state['detail_project']) == str(p) else 'mismatch'

        with patch('module.research.research.Timer', lambda limit: _FakeTimer(limit)):
            result = research.research_project_start(target, add_queue=False)

        self.assertTrue(result)
        self.assertEqual(state['list_inits'], 1)
        self.assertEqual(attempts['n'], 4)
        self.assertEqual(state['start_clicks'], ['S9 D-037-UL'])


if __name__ == '__main__':
    unittest.main()
