"""MCP 结构化工具契约回归：不操作真实设备或更新。"""
import asyncio
import datetime
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

import jsonschema
from types import SimpleNamespace
from unittest.mock import Mock, patch

from module.api.config_service import ConfigService
from module.api.protocol import ApiError
from module.api.runtime_service import RuntimeService
from module.mcp.tools import Tools
from module.mcp.execution import DeviceCleanupError
from module.mcp.registry import TOOL_BY_NAME
from module.runtime.process_manager import ProcessManager
from module.runtime.setting import State


def fixture(directory):
    root = Path(directory)
    data = {
        'Alas': {
            'Emulator': {
                'Serial': '127.0.0.1:5555',
                'PackageName': 'com.bilibili.azurlane',
                'ServerName': 'cn',
                'ScreenshotMethod': 'nemu_ipc',
                'ControlMethod': 'nemu_ipc',
            },
            'Error': {
                'HandleError': True,
                'SaveError': True,
                'TaskRestartLimit': 10,
            },
        },
        'Main': {
            'Scheduler': {'Enable': False, 'NextRun': '2026-01-01 00:00:00'},
            'Option': {'Count': 2, 'Locked': False, 'Choice': 'a', 'Flag': True},
        },
    }
    args = {
        'Alas': {
            'Emulator': {
                'Serial': {'type': 'input', 'value': 'auto'},
                'PackageName': {'type': 'select', 'value': 'auto', 'option': ['auto', 'com.bilibili.azurlane']},
            },
        },
        'Main': {
            'Scheduler': {
                'Enable': {'type': 'checkbox', 'value': False},
                'NextRun': {'type': 'datetime', 'value': '2026-01-01 00:00:00'},
            },
            'Option': {
                'Count': {'value': 2, 'validate': [1, 5]},
                'Locked': {'value': False, 'display': 'readonly'},
                'Choice': {'value': 'a', 'option': ['a', 'b']},
                'Flag': {'type': 'checkbox', 'value': True},
            },
        },
    }
    for name, value in [('config/template.json', data), ('config/demo.json', data),
                        ('module/config/argument/args.json', args),
                        ('module/config/argument/menu.json', {}), ('module/config/i18n/zh-CN.json', {})]:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding='utf-8')
    return root


def screenshot_result():
    return {'image': 'YWJj', 'frame_id': 'f' * 32, 'width': 1280, 'height': 720,
            'orientation': 'landscape', 'captured_at': '2026-11-06T10:00:00+00:00',
            'cached': False, 'backend': 'ADB'}


class McpToolsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = fixture(self.directory.name)
        self.configs = ConfigService(self.root)
        self.runtime = RuntimeService(self.configs)
        self.tools = Tools(self.configs, self.runtime)
        self.addAsyncCleanup(self.tools.close)

    async def invoke(self, name, **arguments):
        return await self.tools.call(name, arguments)

    async def data(self, name, **arguments):
        result = await self.invoke(name, **arguments)
        self.assertFalse(result.isError, result.content[0].text)
        jsonschema.validate(result.structuredContent, TOOL_BY_NAME[name].output)
        return result.structuredContent

    async def error(self, name, **arguments):
        result = await self.invoke(name, **arguments)
        self.assertTrue(result.isError)
        self.assertEqual('failed', result.structuredContent['status'])
        return result.structuredContent

    def read_config(self):
        return self.configs.read('demo')[0]

    async def test_read_does_not_write_or_create_instances(self):
        path = self.root / 'config/demo.json'
        before = path.read_bytes(), path.stat().st_mtime_ns
        config = await self.data('azurpilot_get_config', instance='demo', path='Main.Option.Count')
        self.assertEqual('argument', config['kind'])
        self.assertEqual(2, config['argument']['value'])
        context = await self.data('azurpilot_get_context', instance='demo')
        self.assertEqual('stopped', context['instance_status'])
        self.assertIsNone(context['current_task'])
        self.assertIn('schedule_summary', context)
        self.assertEqual('127.0.0.1:5555', context['emulator']['serial'])
        self.assertIn('device', context)
        self.assertEqual(before, (path.read_bytes(), path.stat().st_mtime_ns))
        error = await self.error('azurpilot_get_config', instance='missing')
        self.assertEqual('NOT_FOUND', error['error']['code'])
        self.assertFalse((self.root / 'config/missing.json').exists())

    async def test_list_instances_returns_extended_fields_and_counts(self):
        path = self.root / 'config/demo.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        data['Main']['Scheduler']['Enable'] = True
        data['Main']['Scheduler']['NextRun'] = '2020-01-01 00:00:00'
        path.write_text(json.dumps(data), encoding='utf-8')
        result = await self.data('azurpilot_list_instances')
        self.assertEqual({'total': 1, 'running': 0, 'stopped': 1, 'error': 0, 'updating': 0},
                         result['counts'])
        inst = result['instances'][0]
        self.assertEqual('demo', inst['name'])
        self.assertEqual('127.0.0.1:5555', inst['serial'])
        self.assertEqual('cn', inst['server'])
        self.assertEqual('cn', inst['region'])
        self.assertEqual(1, inst['enabled_task_count'])
        self.assertEqual(1, inst['pending_task_count'])

    async def test_context_merges_schedule_without_truncation_chinese_labels_and_disk_error(self):
        path = self.root / 'config/demo.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        data['_stockInstance'] = 'test-identity'
        data['Dashboard'] = {'Oil': {'Value': 123, 'Limit': 500}}
        # 构造 >12 个已启用任务以验证不再被 [:10] 截断
        for idx in range(14):
            task_name = f'Task{idx:02d}'
            data[task_name] = {'Scheduler': {'Enable': True, 'NextRun': f'2099-01-01 00:{idx:02d}:00'}}
        path.write_text(json.dumps(data), encoding='utf-8')

        from module.logger import get_log_file_path
        log_path = get_log_file_path('demo', root=self.root)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text('2026-12-21 10:00:00.000 | ERROR | 磁盘兜底错误\n', encoding='utf-8')

        context = await self.data('azurpilot_get_context', instance='demo')
        self.assertEqual(14, len(context['schedule']))
        self.assertEqual(14, context['schedule_summary']['total_enabled'])
        self.assertFalse(context['schedule_summary']['truncated'])
        self.assertEqual('石油', context['resources']['Oil']['label'])
        self.assertEqual(123, context['resources']['Oil']['value'])
        self.assertEqual('磁盘兜底错误', context['recent_error']['text'].split(' | ')[-1])
        self.assertEqual('file', context['recent_error']['source'])
        self.assertEqual('test-identity', self.read_config()['_stockInstance'])

        limited = await self.data('azurpilot_get_context', instance='demo', schedule_limit=5)
        self.assertEqual(5, len(limited['schedule']))
        self.assertTrue(limited['schedule_summary']['truncated'])

    async def test_search_config_supports_top_level_group_stopwords_aliases_and_missing_en(self):
        self.configs.args['OilTask'] = {
            'Scheduler': {'Enable': {'type': 'checkbox', 'value': False}},
            'OilGroup': {'Target': {'type': 'input', 'value': 24000}},
        }
        # Top-level Group key (OilGroup) + nested Task key
        self.configs.translations = {
            'Task': {'Main': {'name': '每日任务'}, 'OilTask': {'name': '低耗刷油'}},
            'OilGroup': {'_info': {'name': '低耗油控'}, 'Target': {'name': '目标石油', 'help': '低耗阈值'}},
            'Main': {'Option': {'_info': {'name': '日常选项'},
                                'Count': {'name': '次数', 'help': '每日清空'}}},
        }
        # 确保即使缺少 en-US.json 也能正常搜索
        self.assertFalse((self.root / 'module/config/i18n/en-US.json').exists())

        natural = await self.invoke('azurpilot_search_config', query='请问怎么设置每日任务的参数？')
        self.assertFalse(natural.isError, natural.content[0].text)
        jsonschema.validate(natural.structuredContent, TOOL_BY_NAME['azurpilot_search_config'].output)
        self.assertIn('Main', [item['task'] for item in natural.structuredContent['tasks']])
        self.assertIn('、', natural.content[0].text)

        alias = await self.data('azurpilot_search_config', query='清油')
        self.assertIn('OilTask', [item['task'] for item in alias['tasks']])
        self.assertIn('OilTask.OilGroup.Target', [item['path'] for item in alias['fields']])

        missing = await self.invoke('azurpilot_search_config', query='不存在的关键词')
        self.assertEqual([], missing.structuredContent['tasks'])
        self.assertEqual([], missing.structuredContent['fields'])
        self.assertIn('未找到', missing.content[0].text)

    async def test_search_config_splits_contiguous_chinese_nl_and_multi_topic_queries(self):
        for task, group in (
            ('OpsiShop', 'OpsiShop'), ('Dorm', 'Dorm'), ('Commission', 'Commission'),
            ('Research', 'Research'), ('OpsiMeowfficerFarming', 'OpsiMeowfficerFarming'),
            ('OpsiObscure', 'OpsiObscure'), ('OpsiHazard1Leveling', 'OpsiHazard1Leveling'),
        ):
            self.configs.args[task] = {
                'Scheduler': {'Enable': {'type': 'checkbox', 'value': False}},
                group: {'Option': {'type': 'checkbox', 'value': True}},
            }
        self.configs.args['Dorm']['Dorm']['Emotion'] = {'type': 'input', 'value': 120}
        self.configs.translations = {
            'Task': {
                'OpsiShop': {'name': '大世界商店'},
                'Dorm': {'name': '后宅'},
                'Commission': {'name': '委托'},
                'Research': {'name': '科研'},
                'OpsiMeowfficerFarming': {'name': '短猫相接'},
                'OpsiObscure': {'name': '隐秘海域'},
                'OpsiHazard1Leveling': {'name': '侵蚀1练级'},
            },
            'Dorm': {'Emotion': {'name': '心情阈值'}},
        }
        cases = [
            ('怎么在哪里设置大世界买菜的选项？', {'OpsiShop'}),
            ('如何设置后宅心情', {'Dorm'}),
            ('怎么开启委托和科研', {'Commission', 'Research'}),
            ('怎样开启短猫侵蚀', {'OpsiMeowfficerFarming', 'OpsiHazard1Leveling'}),
            ('大世界 隐秘海域 侵蚀1练级', {'OpsiObscure', 'OpsiHazard1Leveling'}),
        ]
        for query, expected_tasks in cases:
            with self.subTest(query=query):
                res = await self.data('azurpilot_search_config', query=query)
                found_tasks = {item['task'] for item in res['tasks']}
                self.assertTrue(expected_tasks <= found_tasks, (query, found_tasks))

    async def test_get_config_four_modes_merged_metadata_and_dynamic_options(self):
        self.configs.translations = {
            'Task': {'Main': {'name': '主线出击'}},
            'Option': {
                '_info': {'name': '通用选项', 'help': '选项说明'},
                'Count': {'name': '次数', 'help': '出击次数'},
                'Choice': {'name': '模式', 'a': '普通', 'b': '困难'},
                'Flag': {'name': '开关', 'True': '启用', 'False': '停用'},
            },
        }
        overview = await self.data('azurpilot_get_config', instance='demo')
        self.assertEqual('overview', overview['kind'])
        main_item = next(item for item in overview['tasks'] if item['task'] == 'Main')
        self.assertEqual('主线出击', main_item['display_name'])

        task_mode = await self.data('azurpilot_get_config', instance='demo', task='Main')
        self.assertEqual('task', task_mode['kind'])
        self.assertNotIn('Locked', task_mode['groups']['Option']['arguments'])

        task_ro = await self.data('azurpilot_get_config', instance='demo', task='Main', include_readonly=True)
        self.assertIn('Locked', task_ro['groups']['Option']['arguments'])
        self.assertFalse(task_ro['groups']['Option']['arguments']['Locked']['writable'])

        with patch.object(self.configs, '_dynamic_options', return_value={'Main.Option.Choice': ['b', 'c']}):
            group_mode = await self.data('azurpilot_get_config', instance='demo', path='Main.Option')
        self.assertEqual('group', group_mode['kind'])
        option_args = group_mode['groups']['Option']['arguments']
        self.assertEqual('boolean', option_args['Flag']['type'])
        self.assertEqual([True, False], option_args['Flag']['options'])
        self.assertEqual({'True': '启用', 'False': '停用'}, option_args['Flag']['option_labels'])
        self.assertEqual(['b', 'c'], option_args['Choice']['options'])

        arg_mode = await self.data('azurpilot_get_config', instance='demo', path='Main.Option.Count')
        self.assertEqual('argument', arg_mode['kind'])
        self.assertEqual('Main.Option.Count', arg_mode['argument']['path'])
        self.assertEqual(2, arg_mode['argument']['value'])
        self.assertTrue(arg_mode['argument']['writable'])

        missing = await self.error('azurpilot_get_config', instance='demo', task='Missing')
        self.assertEqual('NOT_FOUND', missing['error']['code'])
        self.assertEqual('azurpilot_search_config', missing['next_step']['tool'])

    async def test_unknown_fields_and_invalid_values_are_correctable_without_writes(self):
        before = (self.root / 'config/demo.json').read_bytes()
        revision = self.configs.read('demo')[1]
        unknown = await self.error('azurpilot_patch_config', instance='demo', revision=revision,
                                   changes={'Main.Option.Count': 4}, typo=True)
        self.assertEqual('INVALID_PARAMS', unknown['error']['code'])
        self.assertEqual('additionalProperties', unknown['error']['details']['rule'])
        self.assertEqual('typo', unknown['error']['details']['field'])
        self.assertFalse(unknown['error']['retryable'])

        missing_req = await self.error('azurpilot_patch_config', instance='demo')
        self.assertEqual('INVALID_PARAMS', missing_req['error']['code'])
        self.assertEqual('required', missing_req['error']['details']['rule'])
        self.assertEqual('changes', missing_req['error']['details']['field'])

        for arg, value, code in [('Count', True, 'INVALID_PARAMS'), ('Count', 99, 'INVALID_PARAMS'),
                                 ('Locked', True, 'READ_ONLY'), ('Choice', 'invalid', 'INVALID_PARAMS'),
                                 ('Unknown', 1, 'NOT_FOUND')]:
            with self.subTest(arg=arg, value=value):
                result = await self.error('azurpilot_patch_config', instance='demo', revision=revision,
                                          changes={f'Main.Option.{arg}': value})
                self.assertEqual(code, result['error']['code'])
                if code in ('NOT_FOUND', 'READ_ONLY'):
                    self.assertEqual('azurpilot_get_config', result['next_step']['tool'])
                self.assertEqual(before, (self.root / 'config/demo.json').read_bytes())
        self.assertEqual('INVALID_PARAMS',
                         (await self.error('azurpilot_get_config', instance='../demo'))['error']['code'])

    async def test_patch_is_atomic_supports_dry_run_without_revision_and_returns_diff(self):
        revision = self.configs.read('demo')[1]
        before = (self.root / 'config/demo.json').read_bytes()
        preview = await self.invoke('azurpilot_patch_config', instance='demo', revision=revision, dry_run=True,
                                    changes={'Main.Option.Count': 4, 'Main.Option.Choice': 'b'})
        self.assertTrue(preview.structuredContent['dry_run'])
        self.assertEqual(4, preview.structuredContent['changes'][0]['after'])
        self.assertIn('2 → 4', preview.content[0].text)
        self.assertIn('未写入', preview.content[0].text)
        self.assertEqual(before, (self.root / 'config/demo.json').read_bytes())
        with patch.object(self.configs, 'patch', wraps=self.configs.patch) as patch_config:
            saved = await self.data('azurpilot_patch_config', instance='demo', revision=revision,
                                    changes={'Main.Option.Count': 4, 'Main.Option.Choice': 'b'})
            patch_config.assert_called_once()
        self.assertEqual(2, saved['changes'][0]['before'])
        self.assertEqual('b', saved['changes'][1]['after'])
        self.assertNotEqual(revision, saved['revision'])
        self.assertEqual(4, self.read_config()['Main']['Option']['Count'])

        # 省略 revision 时自动在事务锁内基于最新配置合并
        auto_saved = await self.data('azurpilot_patch_config', instance='demo',
                                     changes={'Main.Option.Count': 3})
        self.assertEqual(4, auto_saved['changes'][0]['before'])
        self.assertEqual(3, auto_saved['changes'][0]['after'])
        self.assertEqual(3, self.read_config()['Main']['Option']['Count'])

    async def test_stale_revision_is_rejected_before_any_field_writes(self):
        stale = self.configs.read('demo')[1]
        current = self.configs.read('demo')[0]
        current['Main']['Option']['Count'] = 3
        (self.root / 'config/demo.json').write_text(json.dumps(current), encoding='utf-8')
        before = (self.root / 'config/demo.json').read_bytes()
        error = await self.error('azurpilot_patch_config', instance='demo', revision=stale,
                                 changes={'Main.Option.Choice': 'b'})
        self.assertEqual('CONFLICT', error['error']['code'])
        self.assertEqual('azurpilot_get_config', error['next_step']['tool'])
        self.assertEqual(before, (self.root / 'config/demo.json').read_bytes())

    async def test_schedule_reports_scheduling_not_task_completion(self):
        with patch('module.mcp.tools.current_time', return_value=datetime.datetime(2026, 9, 19, 12, 30, 1)):
            result = await self.data('azurpilot_set_task_schedule', instance='demo', task='Main',
                                     enabled=True, next_run='2026-09-19 12:30:01')
        self.assertTrue(result['scheduled'])
        self.assertFalse(result['running'])
        self.assertEqual({'Enable': True, 'NextRun': '2026-09-19 12:30:01'},
                         self.read_config()['Main']['Scheduler'])
        disabled = await self.data('azurpilot_set_task_schedule', instance='demo', task='Main', enabled=False)
        self.assertFalse(disabled['scheduled'])
        self.assertEqual('2026-09-19 12:30:01', disabled['next_run'])

    async def test_schedule_requires_a_change_and_is_atomic(self):
        self.assertEqual('INVALID_PARAMS',
                         (await self.error('azurpilot_set_task_schedule', instance='demo', task='Main'))['error']['code'])
        self.configs.args['Main']['Scheduler']['NextRun']['display'] = 'readonly'
        before = (self.root / 'config/demo.json').read_bytes()
        result = await self.error('azurpilot_set_task_schedule', instance='demo', task='Main',
                                  enabled=True, next_run='2026-01-01 00:00:00')
        self.assertEqual('READ_ONLY', result['error']['code'])
        self.assertEqual(before, (self.root / 'config/demo.json').read_bytes())

    async def test_clear_queue_is_legacy_only_and_reports_readonly_tasks(self):
        self.assertEqual('UNKNOWN_TOOL',
                         (await self.error('clear_scheduler_queue', instance='demo'))['error']['code'])
        legacy = Tools(self.configs, self.runtime, allow_legacy=True)
        self.addAsyncCleanup(legacy.close)
        path = self.root / 'config/demo.json'
        data = json.loads(path.read_text())
        data['Main']['Scheduler']['Enable'] = True
        data['Restart'] = {'Scheduler': {'Enable': True}}
        path.write_text(json.dumps(data))
        self.configs.args['Restart'] = {'Scheduler': {'Enable': {'value': True, 'display': 'readonly'}}}
        result = await legacy.call('clear_scheduler_queue', {'instance': 'demo'})
        self.assertFalse(result.isError)
        self.assertEqual(['Main'], result.structuredContent['cleared'])
        self.assertEqual(['Restart'], result.structuredContent['retained'])
        self.assertFalse(self.read_config()['Main']['Scheduler']['Enable'])
        self.assertTrue(self.read_config()['Restart']['Scheduler']['Enable'])

    async def test_failed_device_cleanup_disables_calls_and_retries_on_close(self):
        process = Mock()
        with patch('module.mcp.tools.run_device', side_effect=DeviceCleanupError(process)) as device:
            self.assertEqual('DEVICE_CLEANUP_FAILED',
                             (await self.error('azurpilot_observe_device', instance='demo'))['error']['code'])
            self.assertEqual('SERVICE_STOPPING',
                             (await self.error('azurpilot_observe_device', instance='demo'))['error']['code'])
            self.assertEqual(1, device.call_count)
        with patch('module.mcp.tools.cleanup_device') as cleanup:
            await self.tools.close()
        cleanup.assert_called_once_with(process)

    async def test_initialization_is_shared_across_simultaneous_calls(self):
        tools = Tools()
        self.addAsyncCleanup(tools.close)
        with patch('module.mcp.tools.ConfigService', return_value=self.configs) as configs, \
                patch('module.mcp.tools.RuntimeService', return_value=self.runtime) as runtime:
            await asyncio.gather(*(tools.call('azurpilot_list_instances', {}) for _ in range(4)))
        configs.assert_called_once_with()
        runtime.assert_called_once_with(self.configs)

    async def test_runtime_start_and_stop_failures_do_not_report_success(self):
        manager = Mock(alive=False)
        manager.stop_by_user.return_value = False
        with patch.object(ProcessManager, 'get_manager', return_value=manager), \
                patch.dict(sys.modules, {'module.runtime.updater': SimpleNamespace(updater=SimpleNamespace(event=None))}):
            self.assertEqual('START_FAILED',
                             (await self.error('azurpilot_start_instance', instance='demo'))['error']['code'])
            self.assertEqual('STOP_FAILED',
                             (await self.error('azurpilot_stop_instance', instance='demo'))['error']['code'])
        manager.start.assert_called_once_with('alas', ev=None)
        manager.stop_by_user.assert_called_once_with()

    async def test_update_returns_pending_and_operation_is_queryable(self):
        with patch.object(State, 'restart_event', threading.Event()), \
                patch.object(State, 'dependency_sync_event', threading.Event()), \
                patch('module.mcp.tools.update_service.start', return_value={'accepted': True}) as start:
            result = await self.data('azurpilot_update_application', request_id='update-1')
            start.assert_called_once_with('apply')
            self.assertEqual('pending', result['status'])
            self.assertFalse(result['update_completed'])
            with patch('module.mcp.tools.update_service.status', return_value={'busy': True, 'error': ''}):
                operation = await self.data('azurpilot_get_operation', operation_id=result['operation_id'])
            self.assertEqual('pending', operation['operation']['status'])
            duplicate = await self.data('azurpilot_update_application', request_id='update-1')
            self.assertTrue(duplicate['deduplicated'])
            self.assertEqual(1, start.call_count)

    async def test_standalone_update_refuses_before_starting_work(self):
        with patch.object(State, 'restart_event', None), \
                patch('module.mcp.tools.update_service.start') as start:
            self.assertEqual('UPDATE_UNAVAILABLE',
                             (await self.error('azurpilot_update_application'))['error']['code'])
            start.assert_not_called()

    async def test_device_observation_has_structured_metadata_and_image(self):
        with patch('module.mcp.tools.run_device', return_value=screenshot_result()) as device:
            self.assertEqual('INVALID_PARAMS',
                             (await self.error('azurpilot_observe_device', instance='../demo'))['error']['code'])
            device.assert_not_called()
            result = await self.invoke('azurpilot_observe_device', instance='demo')
            self.assertEqual('image', result.content[1].type)
            self.assertEqual('image/jpeg', result.content[1].mimeType)
            self.assertEqual('YWJj', result.content[1].data)
            self.assertEqual((1280, 720, 'landscape', False),
                             (result.structuredContent['width'], result.structuredContent['height'],
                              result.structuredContent['orientation'], result.structuredContent['cached']))

    async def test_request_id_deduplicates_writes_and_rejects_different_payload(self):
        revision = self.configs.read('demo')[1]
        arguments = {'instance': 'demo', 'revision': revision,
                     'changes': {'Main.Option.Count': 4}, 'request_id': 'patch-1'}
        with patch.object(self.configs, 'patch', wraps=self.configs.patch) as apply:
            first_result = await self.invoke('azurpilot_patch_config', **arguments)
            second_result = await self.invoke('azurpilot_patch_config', **arguments)
        first, second = first_result.structuredContent, second_result.structuredContent
        self.assertFalse(first_result.isError, first_result.content[0].text)
        self.assertFalse(second_result.isError, second_result.content[0].text)
        self.assertEqual(first['operation_id'], second['operation_id'])
        self.assertTrue(second['deduplicated'])
        self.assertIn('请求去重', second_result.content[0].text)
        self.assertEqual(1, apply.call_count)
        conflict = await self.error('azurpilot_patch_config', **{**arguments, 'changes': {
            'Main.Option.Count': 5}})
        self.assertEqual('REQUEST_ID_CONFLICT', conflict['error']['code'])
        self.assertEqual(4, self.read_config()['Main']['Option']['Count'])

    async def test_timeout_is_uncertain_and_retry_queries_same_operation(self):
        with patch.object(self.tools.devices, 'run', side_effect=ApiError('TOOL_TIMEOUT', '等待超时')) as run:
            error = await self.error('azurpilot_restart_emulator', instance='demo', request_id='restart-1')
            self.assertFalse(error['error']['outcome_certain'])
            self.assertTrue(error['error']['retryable'])
            self.assertEqual('azurpilot_get_operation', error['next_step']['tool'])
            pending = await self.data('azurpilot_restart_emulator', instance='demo', request_id='restart-1')
            self.assertTrue(pending['deduplicated'])
            self.assertEqual(error['operation_id'], pending['operation_id'])
            operation = await self.data('azurpilot_get_operation', operation_id=error['operation_id'])
            self.assertEqual('pending', operation['operation']['status'])
            self.assertEqual(1, run.call_count)

    async def test_logs_tail_cursor_severity_disk_fallback_and_multiline_traceback(self):
        # 1) 内存日志：tail 默认返回尾部、level 按最低严重度过滤、after > 0 自动进入 cursor 模式
        self.runtime.logs = Mock(return_value={'cursor': 4, 'reset': False, 'entries': [
            {'id': 1, 'level': 'INFO', 'text': '启动'},
            {'id': 2, 'level': 'WARNING', 'text': '慢响应'},
            {'id': 3, 'level': 'ERROR', 'text': '截图失败'},
            {'id': 4, 'level': 'CRITICAL', 'text': '崩溃退出'},
        ]})
        tail = await self.data('azurpilot_get_logs', instance='demo', level='WARNING', limit=2)
        self.assertEqual('memory', tail['source'])
        self.assertEqual([3, 4], [entry['id'] for entry in tail['entries']])
        self.assertTrue(tail['has_more'])
        self.assertEqual(4, tail['next_cursor'])
        self.runtime.logs.assert_called_with('demo', after=0)

        auto_cursor = await self.data('azurpilot_get_logs', instance='demo', after=1, limit=2)
        self.assertEqual([1, 2], [entry['id'] for entry in auto_cursor['entries']])
        self.assertTrue(auto_cursor['has_more'])
        self.assertEqual(2, auto_cursor['next_cursor'])
        self.runtime.logs.assert_called_with('demo', after=1)

        # 2) 磁盘兜底（configs 无 .root 属性，走 directory.parent）+ 多行 traceback 合并
        from module.logger import get_log_file_path
        log_path = get_log_file_path('demo', root=self.root)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            '2026-12-21 10:00:00.000 | INFO | 正常启动\n'
            '2026-12-21 10:00:01.000 | ERROR | 发生异常\n'
            'Traceback (most recent call last):\n'
            '  File "app.py", line 1\n'
            'ValueError: boom\n'
            '2026-12-21 10:00:02.000 | WARNING | 恢复重试\n',
            encoding='utf-8',
        )
        no_root_configs = SimpleNamespace(directory=self.root / 'config')
        no_root_runtime = Mock()
        no_root_runtime.logs.return_value = {'cursor': 0, 'reset': False, 'entries': []}
        disk_tools = Tools(no_root_configs, no_root_runtime)
        try:
            disk_res = await disk_tools.call('azurpilot_get_logs', {'instance': 'demo', 'mode': 'tail', 'limit': 10})
            self.assertFalse(disk_res.isError, disk_res.content[0].text)
            payload = disk_res.structuredContent
            self.assertEqual('file', payload['source'])
            self.assertEqual(3, len(payload['entries']))
            self.assertIn('Traceback (most recent call last):', payload['entries'][1]['text'])
            self.assertIn('ValueError: boom', payload['entries'][1]['text'])

            cursor_res = await disk_tools.call('azurpilot_get_logs', {'instance': 'demo', 'mode': 'cursor', 'after': 1})
            self.assertEqual([2, 3], [e['id'] for e in cursor_res.structuredContent['entries']])
        finally:
            await disk_tools.close()

    async def test_set_task_schedule_rejects_non_schedulable_with_run_task_guidance(self):
        self.configs.args['Alas'] = {'Emulator': {'Serial': {'type': 'input', 'value': 'auto'}}}
        with patch('module.submodule.utils.get_available_func', return_value=['DockScan']):
            self.configs.args['DockScan'] = {'Option': {'Flag': {'type': 'checkbox', 'value': True}}}
            standalone_err = await self.error('azurpilot_set_task_schedule', instance='demo',
                                              task='DockScan', enabled=True)
        self.assertEqual('TASK_NOT_SCHEDULABLE', standalone_err['error']['code'])
        self.assertEqual('azurpilot_run_task', standalone_err['next_step']['tool'])

    async def test_run_task_scheduled_readonly_standalone_dual_and_updating(self):
        path = self.root / 'config/demo.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        data['Restart'] = {'Scheduler': {'Enable': True, 'NextRun': '2099-01-01 00:00:00'}}
        data['StorageStatistics'] = {'Scheduler': {'Enable': False, 'NextRun': '2099-01-01 00:00:00'}}
        data['Other'] = {'Scheduler': {'Enable': True, 'NextRun': '2020-01-01 00:00:00'}}
        path.write_text(json.dumps(data), encoding='utf-8')
        self.configs.args['Restart'] = {
            'Scheduler': {'Enable': {'type': 'checkbox', 'value': True, 'display': 'readonly'},
                          'NextRun': {'type': 'datetime', 'value': '2020-01-01 00:00:00'}},
        }
        self.configs.args['StorageStatistics'] = {
            'Scheduler': {'Enable': {'type': 'checkbox', 'value': False},
                          'NextRun': {'type': 'datetime', 'value': '2020-01-01 00:00:00'}},
        }

        with patch('module.submodule.utils.get_available_func', return_value=['DockScan', 'StorageStatistics']):
            # 1) updating 状态拒绝执行
            with patch.object(self.runtime, 'overview', return_value={'status': 'updating', 'tasks': []}):
                upd = await self.error('azurpilot_run_task', instance='demo', task='Main')
            self.assertEqual('UPDATE_BUSY', upd['error']['code'])

            # 2) 纯配置容器不可直接运行
            container_err = await self.error('azurpilot_run_task', instance='demo', task='Alas')
            self.assertEqual('INVALID_PARAMS', container_err['error']['code'])

            # 3) 调度任务（含 Restart 只读 Enable）+ start_if_stopped=False + other_pending_tasks
            ro_res = await self.data('azurpilot_run_task', instance='demo', task='Restart', start_if_stopped=False)
            self.assertEqual('scheduled_pending_start', ro_res['execution_mode'])
            self.assertEqual('2020-01-01 00:00:00', ro_res['next_run'])
            self.assertIn('Other', ro_res['other_pending_tasks'])

            # 4) 停止时立即启动调度器 (scheduled_and_started)
            with patch.object(self.runtime, 'start',
                              return_value={'status': 'running', 'tasks': [{'name': 'Main', 'state': 'running'}]}) as start_mock:
                started = await self.data('azurpilot_run_task', instance='demo', task='Main', start_if_stopped=True)
            self.assertEqual('scheduled_and_started', started['execution_mode'])
            start_mock.assert_called_once_with('demo')

            # 5) 独立辅助工具 DockScan：停止时 standalone 启动，运行中返回 INSTANCE_RUNNING
            with patch.object(self.runtime, 'start',
                              return_value={'status': 'running', 'tasks': [{'name': 'DockScan', 'state': 'running'}]}) as start_mock:
                standalone = await self.data('azurpilot_run_task', instance='demo', task='DockScan')
            self.assertEqual('standalone', standalone['execution_mode'])
            start_mock.assert_called_once_with('demo', 'DockScan')

            with patch.object(self.runtime, 'overview',
                              return_value={'status': 'running', 'tasks': [{'name': 'Main', 'state': 'running'}]}):
                running_err = await self.error('azurpilot_run_task', instance='demo', task='DockScan')
            self.assertEqual('INSTANCE_RUNNING', running_err['error']['code'])
            self.assertEqual('azurpilot_stop_instance', running_err['next_step']['tool'])

            # 6) StorageStatistics 双重行为：停止时 standalone，运行时 scheduled_next
            with patch.object(self.runtime, 'start',
                              return_value={'status': 'running', 'tasks': [{'name': 'StorageStatistics', 'state': 'running'}]}) as start_mock:
                ss_stopped = await self.data('azurpilot_run_task', instance='demo', task='StorageStatistics')
            self.assertEqual('standalone', ss_stopped['execution_mode'])
            start_mock.assert_called_once_with('demo', 'StorageStatistics')

            with patch.object(self.runtime, 'overview',
                              return_value={'status': 'running', 'tasks': [{'name': 'Main', 'state': 'running'}]}):
                ss_running = await self.data('azurpilot_run_task', instance='demo', task='StorageStatistics')
            self.assertEqual('scheduled_next', ss_running['execution_mode'])

    async def test_restart_instance_uses_non_closing_stop_and_handles_all_states(self):
        # 1) running -> 调用 manager.stop()（非 stop_by_user），再 start('alas')
        manager_running = Mock(state=1, alive=True, current_task='Main', renderables=[])
        def do_stop():
            manager_running.alive = False
            manager_running.state = 2
            return True
        def do_start(func, ev=None):
            manager_running.alive = True
            manager_running.state = 1
        manager_running.stop.side_effect = do_stop
        manager_running.start.side_effect = do_start
        with patch.dict(ProcessManager._processes, {'demo': manager_running}, clear=True), \
                patch.dict(sys.modules, {'module.runtime.updater': SimpleNamespace(updater=SimpleNamespace(event=None))}), \
                patch.object(self.runtime, '_record_running_now'):
            restarted = await self.data('azurpilot_restart_instance', instance='demo')
        self.assertTrue(restarted['was_running'])
        self.assertEqual('running', restarted['previous_status'])
        self.assertEqual('running', restarted['instance_status'])
        manager_running.stop.assert_called_once_with()
        manager_running.stop_by_user.assert_not_called()

        # 2) error / stopped -> 直接拉起，was_running=False
        for prev_state, expected_prev in ((3, 'error'), (2, 'stopped')):
            mgr = Mock(state=prev_state, alive=False, current_task=None, renderables=[])
            mgr.start.side_effect = lambda func, ev=None, m=mgr: setattr(m, 'alive', True) or setattr(m, 'state', 1)
            with patch.dict(ProcessManager._processes, {'demo': mgr}, clear=True), \
                    patch.dict(sys.modules, {'module.runtime.updater': SimpleNamespace(updater=SimpleNamespace(event=None))}), \
                    patch.object(self.runtime, '_record_running_now'):
                res = await self.data('azurpilot_restart_instance', instance='demo')
            self.assertFalse(res['was_running'])
            self.assertEqual(expected_prev, res['previous_status'])

        # 3) updating 状态拒绝重启
        mgr_upd = Mock(state=4, alive=False, current_task=None, renderables=[])
        with patch.dict(ProcessManager._processes, {'demo': mgr_upd}, clear=True):
            upd_err = await self.error('azurpilot_restart_instance', instance='demo')
        self.assertEqual('UPDATE_BUSY', upd_err['error']['code'])

        # 4) running 停止后启动失败 -> START_FAILED 且带 previous_status='running'
        mgr_fail = Mock(state=1, alive=True, current_task='Main', renderables=[])
        mgr_fail.stop.side_effect = lambda: setattr(mgr_fail, 'alive', False) or setattr(mgr_fail, 'state', 2) or True
        with patch.dict(ProcessManager._processes, {'demo': mgr_fail}, clear=True), \
                patch.dict(sys.modules, {'module.runtime.updater': SimpleNamespace(updater=SimpleNamespace(event=None))}), \
                patch.object(self.runtime, '_record_running_now'):
            fail_err = await self.error('azurpilot_restart_instance', instance='demo')
        self.assertEqual('START_FAILED', fail_err['error']['code'])
        self.assertEqual('running', fail_err['error']['details']['previous_status'])

    async def test_diagnose_with_and_without_device_probe(self):
        path = self.root / 'config/demo.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        data['Main']['Scheduler']['Enable'] = True
        data['Main']['Scheduler']['NextRun'] = '2020-01-01 00:00:00'
        data['Alas']['Error']['HandleError'] = False
        path.write_text(json.dumps(data), encoding='utf-8')
        self.runtime.logs = Mock(return_value={'cursor': 2, 'reset': False, 'entries': [
            {'id': 1, 'level': 'INFO', 'text': '正常'},
            {'id': 2, 'level': 'ERROR', 'text': '连接超时'},
        ]})

        with patch('module.mcp.tools.run_device') as probe_dev:
            basic = await self.data('azurpilot_diagnose', instance='demo', include_device=False)
        probe_dev.assert_not_called()
        self.assertIsNone(basic['device_probe'])
        finding_codes = {f['code'] for f in basic['findings']}
        self.assertIn('OVERDUE_PENDING_TASKS', finding_codes)
        self.assertIn('RECENT_LOG_ERRORS', finding_codes)
        self.assertIn('HANDLE_ERROR_DISABLED', finding_codes)

        ok_probe = {
            'ok': True, 'reachable': True, 'adb_devices': ['127.0.0.1:5555'],
            'display_size': '1280x720', 'foreground_window': 'com.bilibili.azurlane/.MainActivity',
            'screenshot_ok': True, 'backend': 'nemu_ipc', 'error': None,
        }
        with patch('module.mcp.tools.run_device', return_value=ok_probe):
            with_probe = await self.data('azurpilot_diagnose', instance='demo', include_device=True)
        self.assertTrue(with_probe['device_probe']['ok'])
        self.assertIn('DEVICE_PROBE_OK', {f['code'] for f in with_probe['findings']})

        # 设备探测抛出 ApiError 时应降级进 device_probe 与 findings，不导致整个 diagnose 失败
        with patch('module.mcp.tools.run_device', side_effect=ApiError('DEVICE_OFFLINE', '模拟器未运行')):
            offline = await self.data('azurpilot_diagnose', instance='demo', include_device=True)
        self.assertFalse(offline['device_probe']['ok'])
        self.assertEqual('DEVICE_OFFLINE', offline['device_probe']['error']['code'])
        self.assertIn('DEVICE_OFFLINE', {f['code'] for f in offline['findings']})

    async def test_long_device_work_keeps_other_tools_responsive(self):
        entered, release = threading.Event(), threading.Event()

        def device(*args):
            entered.set()
            release.wait(5)
            return {'text': '完成'}

        with patch('module.mcp.tools.run_device', side_effect=device):
            task = asyncio.create_task(self.invoke('azurpilot_restart_emulator', instance='demo'))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 2))
                result = await asyncio.wait_for(self.data('azurpilot_list_instances'), 0.5)
                self.assertEqual(['demo'], [item['name'] for item in result['instances']])
            finally:
                release.set()
                await task


if __name__ == '__main__':
    unittest.main()
