"""PhoneMaa handoff regressions, without a phone or a user's configuration."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from module.phone_maa.phone_maa import PhoneMaa, load_project

REGISTRY = Path(__file__).resolve().parents[1] / 'module/phone_maa/projects.json'


class Bridge:
    def __init__(self, fail=None, drained=True, success=True):
        self.fail = fail
        self.drained = drained
        self.success = success
        self.calls = []
        self.launched = False
        self.game_stops = 0

    def _azurpilot_android_call(self, payload, *, retry=True):
        assert retry is False
        self.calls.append(payload)
        method = payload['method']
        response = {'ok': True, 'run_id': payload.get('run_id')}
        if method == self.fail:
            return {**response, 'ok': False, 'code': 'injected_failure'}
        if method == 'ping':
            return {**response, 'capabilities': {'phoneMaa': 1}}
        if method == 'shell':
            cmd = payload['cmd']
            if cmd == 'am get-current-user':
                return {**response, 'code': 0, 'stdout': '0\n'}
            if cmd.startswith('cmd package resolve-activity'):
                package = cmd.split()[-1]
                activity = ('kr.supercreative.ssr.SuperActivity' if package == 'com.tencent.czn'
                            else 'org.example.game.MainActivity')
                return {**response, 'code': 0, 'stdout': f'{package}/{activity}'}
            if cmd == 'dumpsys window displays':
                return {**response, 'code': 0, 'stdout':
                        'mCurrentFocus=Window{123 u0 com.tencent.czn/kr.supercreative.ssr.SuperActivity}'}
            if 'com.bilibili.azurlane' in cmd and self.fail == 'stop_al':
                return {**response, 'code': 0, 'stdout': 'User 0: stopped=false'}
            if 'com.tencent.czn' in cmd:
                self.game_stops += 1
                if self.game_stops > 1 and self.fail == 'cleanup':
                    return {**response, 'code': 1, 'stdout': ''}
            return {**response, 'code': 0, 'stdout': 'User 0: installed=true stopped=true'}
        if method == 'phone_maa_release':
            return {**response, 'stage': 'released', 'ap_released': True, 'drained': False}
        if method == 'phone_maa_run':
            self.launched = True
            if self.fail == 'launch_disconnect':
                raise OSError('connection lost after write')
            if self.fail == 'launch_unknown':
                return {**response, 'ok': False, 'code': 'launch_unknown', 'stage': 'running'}
            return {**response, 'stage': 'running', 'launched': True, 'drained': False}
        if method == 'phone_maa_status':
            if self.fail == 'timeout':
                return {**response, 'stage': 'running', 'drained': False}
            return {**response, 'stage': 'terminal', 'drained': self.drained,
                    'success': self.success, 'error': '' if self.success else 'task_failed'}
        if method == 'phone_maa_restore':
            if self.launched and (not self.drained or self.fail in ('timeout', 'launch_disconnect')):
                return {**response, 'ok': False, 'code': 'drain_unknown', 'stage': 'running'}
            return {**response, 'stage': 'restored', 'drained': True}
        raise AssertionError(method)


def configuration(registry=REGISTRY, project='maa_kes'):
    return SimpleNamespace(
        PhoneMaa_Registry=str(registry), PhoneMaa_Project=project,
        Emulator_Serial='azurpilot_android', Emulator_ScreenshotMethod='azurpilot_android',
        Emulator_ControlMethod='azurpilot_android', Emulator_PackageName='com.bilibili.azurlane',
        task_call=Mock(return_value=True), task_delay=Mock())


class PhoneMaaHandoffTests(unittest.TestCase):
    def execute(self, fail=None, drained=True, success=True):
        config = configuration()
        bridge = Bridge(fail, drained, success)
        task = PhoneMaa(config, bridge)
        if fail == 'timeout':
            task._clock = Mock(side_effect=[0, 2000])
        result = task.run()
        return task, bridge, result

    def test_success_order_and_restart(self):
        task, bridge, result = self.execute()
        self.assertIs(result, True)
        self.assertTrue(task.safe_to_resume)
        methods = [c['method'] for c in bridge.calls]
        self.assertLess(methods.index('phone_maa_release'), methods.index('phone_maa_run'))
        self.assertLess(methods.index('phone_maa_status'), methods.index('phone_maa_restore'))
        stop_al = next(i for i, c in enumerate(bridge.calls)
                       if 'com.bilibili.azurlane' in c.get('cmd', ''))
        self.assertLess(methods.index('phone_maa_release'), stop_al)
        self.assertLess(stop_al, methods.index('phone_maa_run'))
        task.config.task_call.assert_called_once_with('Restart')
        task.config.task_delay.assert_called_once_with(success=True)

    def test_release_failure_is_recoverable_without_game_restart(self):
        task, bridge, result = self.execute('phone_maa_release')
        self.assertEqual(result, 'recoverable')
        self.assertFalse(any(c['method'] == 'phone_maa_run' for c in bridge.calls))
        task.config.task_call.assert_not_called()

    def test_stop_confirmation_failure_is_recoverable_and_restores(self):
        task, bridge, result = self.execute('stop_al')
        self.assertEqual(result, 'recoverable')
        self.assertTrue(task.safe_to_resume)
        self.assertFalse(any(c['method'] == 'phone_maa_run' for c in bridge.calls))
        task.config.task_call.assert_called_once_with('Restart')

    def test_launch_rejection_is_false_but_unlaunched_run_can_restore(self):
        task, bridge, result = self.execute('phone_maa_run')
        self.assertIs(result, False)
        self.assertTrue(task.safe_to_resume)
        task.config.task_call.assert_called_once_with('Restart')

    def test_lost_launch_response_is_not_replayed_or_assumed_drained(self):
        task, bridge, result = self.execute('launch_disconnect')
        self.assertIs(result, False)
        self.assertFalse(task.safe_to_resume)
        self.assertEqual(sum(c['method'] == 'phone_maa_run' for c in bridge.calls), 1)
        self.assertEqual(bridge.game_stops, 1)  # pre-stop only, no unsafe cleanup
        task.config.task_call.assert_not_called()

    def test_timeout_is_false_and_does_not_steal_the_display(self):
        task, bridge, result = self.execute('timeout')
        self.assertIs(result, False)
        self.assertFalse(task.safe_to_resume)
        self.assertEqual(bridge.game_stops, 1)
        task.config.task_call.assert_not_called()

    def test_cleanup_failure_does_not_change_business_success(self):
        task, bridge, result = self.execute('cleanup')
        self.assertIs(result, True)
        self.assertTrue(task.safe_to_resume)
        task.config.task_call.assert_called_once_with('Restart')

    def test_restore_failure_blocks_without_changing_business_result(self):
        task, bridge, result = self.execute('phone_maa_restore')
        self.assertIs(result, True)
        self.assertFalse(task.safe_to_resume)
        task.config.task_call.assert_not_called()

    def test_terminal_business_failure_remains_false_after_cleanup(self):
        task, bridge, result = self.execute(success=False)
        self.assertIs(result, False)
        self.assertTrue(task.safe_to_resume)
        task.config.task_call.assert_called_once_with('Restart')

    def test_terminal_without_drain_cannot_resume(self):
        task, bridge, result = self.execute(drained=False)
        self.assertIs(result, True)  # preserve the business result separately
        self.assertFalse(task.safe_to_resume)
        self.assertEqual(bridge.game_stops, 1)
        task.config.task_call.assert_not_called()

    def test_launch_unknown_waits_for_authenticated_terminal_without_replay(self):
        task, bridge, result = self.execute('launch_unknown')
        self.assertIs(result, True)
        self.assertTrue(task.safe_to_resume)
        self.assertEqual(sum(c['method'] == 'phone_maa_run' for c in bridge.calls), 1)

    def test_scheduler_persistence_failure_blocks_without_replacing_result(self):
        for operation in ('task_call', 'task_delay'):
            with self.subTest(operation=operation):
                config = configuration()
                getattr(config, operation).side_effect = OSError('cannot persist configuration')
                task = PhoneMaa(config, Bridge())
                self.assertIs(task.run(), True)
                self.assertFalse(task.safe_to_resume)

    def test_rejected_restart_request_blocks_without_replacing_result(self):
        config = configuration()
        config.task_call.return_value = False
        task = PhoneMaa(config, Bridge())
        self.assertIs(task.run(), True)
        self.assertFalse(task.safe_to_resume)

    def test_missing_privilege_fails_once_before_release(self):
        task, bridge, result = self.execute('ping')
        self.assertIs(result, False)
        self.assertFalse(task.safe_to_resume)
        self.assertEqual([c['method'] for c in bridge.calls], ['ping'])
        task.config.task_call.assert_not_called()

    def test_disabled_demo_never_launches(self):
        bridge = Bridge()
        task = PhoneMaa(configuration(project='demo'), bridge)
        self.assertIs(task.run(), False)
        self.assertEqual(bridge.calls, [])

    def test_second_project_requires_only_registry_and_icon(self):
        original = json.loads(REGISTRY.read_text(encoding='utf-8'))
        second = copy.deepcopy(original['projects'][1])
        second.update(id='another_maa', enabled=True, icon='another.svg')
        second['host']['package'] = 'org.example.second'
        second['host']['args']['tasks'] = ['DifferentTask']
        with tempfile.TemporaryDirectory() as directory:
            registry = Path(directory) / 'projects.json'
            registry.write_text(json.dumps({'version': 1, 'projects': [second]}), encoding='utf-8')
            (Path(directory) / 'another.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
            bridge = Bridge()
            task = PhoneMaa(configuration(registry, 'another_maa'), bridge)
            self.assertIs(task.run(), True)
            launch = next(c for c in bridge.calls if c['method'] == 'phone_maa_run')
            self.assertEqual(launch['host']['package'], 'org.example.second')
            self.assertEqual(launch['host']['args']['tasks'], ['DifferentTask'])
            self.assertEqual(launch['timeout_s'], 60)

    def test_registry_cannot_add_arbitrary_script_primitive(self):
        data = json.loads(REGISTRY.read_text(encoding='utf-8'))
        data['projects'][0]['pre'] = [{'action': 'shell', 'package': 'com.tencent.czn'}]
        with tempfile.TemporaryDirectory() as directory:
            registry = Path(directory) / 'projects.json'
            data['projects'][0]['icon'] = 'icon.svg'
            (Path(directory) / 'icon.svg').write_text('<svg/>')
            registry.write_text(json.dumps(data), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'primitives'):
                load_project(registry, 'maa_kes')

    def test_run_boundary_preserves_tri_state_without_screenshot(self):
        from alas import AzurLaneAutoScript
        app = AzurLaneAutoScript.__new__(AzurLaneAutoScript)
        app.device = Mock()
        app.phone_maa = Mock()
        with patch('module.runtime.preview.set_task'):
            for result in (True, False, 'recoverable'):
                app.phone_maa.return_value = result
                self.assertEqual(app._run('phone_maa'), result)
        app.device.screenshot.assert_not_called()


if __name__ == '__main__':
    unittest.main()
