"""使用临时目录验证完整实例名的日志写入与 MCP 读取归属。"""
from contextlib import contextmanager
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import module.logger as logging_module
from module.mcp.tools import Tools
from module.api.runtime_service import RuntimeService
from module.runtime.process_manager import ProcessManager


class InstanceLogPathTests(unittest.TestCase):
    def test_rotating_logger_does_not_create_or_delete_shared_placeholder(self):
        with self.windows_logging('gui') as root:
            logging_module.set_file_logger('fresh')
            self.assertFalse((root / 'log' / 'fresh.txt').exists())
            self.assertIsNone(logging_module.logger.handlers[0].stream)
            existing = root / 'log' / 'existing.txt'
            existing.write_text('旧日志', encoding='utf-8')
            logging_module.set_file_logger('existing')
            logging_module.logger.info('写入带日期文件')
            self.assertEqual(existing.read_text(encoding='utf-8'), '旧日志')
            self.assertIn('写入带日期文件', logging_module.get_log_file_path('existing').read_text(encoding='utf-8'))

    def test_log_writers_keep_full_instance_names(self):
        original = Path.cwd()
        with tempfile.TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                for writer in (logging_module.set_file_logger, logging_module._set_file_logger):
                    for name in ('account_a', 'account_b', '账号 一.二'):
                        with self.subTest(writer=writer.__name__, name=name), \
                                patch.object(logging_module.logger, 'handlers', []), \
                                patch.object(logging_module.logger, 'log_file', None):
                            try:
                                writer(name)
                                logging_module.logger.info('实例标识: %s', name)
                                path = logging_module.get_log_file_path(name)
                                self.assertEqual(Path(logging_module.logger.log_file).resolve(), path.resolve())
                                self.assertIn(name, path.read_text(encoding='utf-8'))
                            finally:
                                for handler in logging_module.logger.handlers:
                                    if isinstance(handler, logging_module.RichTimedRotatingHandler):
                                        handler.richd.console.file.close()
                                    handler.close()
                self.assertFalse(logging_module.get_log_file_path('account').exists())
            finally:
                os.chdir(original)

    def test_missing_instance_log_never_uses_another_instance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            default = logging_module.get_log_file_path('alas', root)
            default.parent.mkdir()
            default.write_text('2026-12-21 09:00:00.000 | ERROR | 默认实例私有日志\n', encoding='utf-8')
            account_full = logging_module.get_log_file_path('account_a', root)
            account_full.write_text(
                '2026-12-21 09:01:00.000 | INFO | account_a 磁盘日志\n'
                'Traceback line 2\n',
                encoding='utf-8',
            )
            configs = SimpleNamespace(directory=root / 'config', path=lambda name: root / 'config' / f'{name}.json')
            runtime = RuntimeService(configs)
            tools = Tools(configs=configs, runtime=runtime)
            with patch.object(ProcessManager, '_processes', {
                'alas': SimpleNamespace(renderables=['默认实例私有日志']),
            }):
                missing = tools.tool_get_logs({'instance': 'account_b'}).payload
                self.assertEqual(missing['source'], 'none')
                self.assertEqual(missing['entries'], [])

                # account 不可读取 account_a 或 alas 的磁盘日志
                prefix_missing = tools.tool_get_logs({'instance': 'account'}).payload
                self.assertEqual(prefix_missing['source'], 'none')
                self.assertEqual(prefix_missing['entries'], [])

                own_disk = tools.tool_get_logs({'instance': 'account_a'}).payload
                self.assertEqual(own_disk['source'], 'file')
                self.assertEqual(1, len(own_disk['entries']))
                self.assertIn('account_a 磁盘日志\nTraceback line 2', own_disk['entries'][0]['text'])

                ProcessManager._processes['account_b'] = SimpleNamespace(renderables=['B 的日志'])
                own = tools.tool_get_logs({'instance': 'account_b'}).payload
                self.assertEqual([entry['text'] for entry in own['entries']], ['B 的日志'])
                self.assertNotIn('默认实例私有日志', str(own))


    @contextmanager
    def windows_logging(self, process_name='MainProcess'):
        """只替换待测模块的 os 引用，保留 pathlib 使用的宿主平台。"""
        original = Path.cwd()
        fake_os = SimpleNamespace(**{**vars(os), 'name': 'nt'})
        with tempfile.TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                with patch.object(logging_module, 'os', fake_os), \
                        patch.object(logging_module, 'pyw_name', 'gui'), \
                        patch.object(logging_module.multiprocessing, 'current_process',
                                     return_value=SimpleNamespace(name=process_name)), \
                        patch.object(logging_module.logger, 'handlers', []), \
                        patch.object(logging_module.logger, 'log_file', None):
                    try:
                        yield Path(directory)
                    finally:
                        for handler in logging_module.logger.handlers:
                            if isinstance(handler, logging_module.RichTimedRotatingHandler):
                                handler.richd.console.file.close()
                            handler.close()
            finally:
                os.chdir(original)

    def test_windows_explicit_instance_names_are_not_filtered_as_process_names(self):
        with self.windows_logging():
            for name in ('account_MainProcess', 'account_Process-1', 'account_SyncManager-1', 'gui'):
                with self.subTest(name=name):
                    logging_module.set_file_logger(name)
                    logging_module.logger.info('实例标识: %s', name)
                    path = logging_module.get_log_file_path(name)
                    self.assertEqual(Path(logging_module.logger.log_file), path.resolve())
                    self.assertIn(name, path.read_text(encoding='utf-8'))
                    self.assertEqual(len(logging_module.logger.handlers), 1)

    def test_windows_automatic_gui_skips_only_background_processes(self):
        for process_name in ('MainProcess', 'Process-1', 'SyncManager-1:2', 'dependency-sync'):
            with self.subTest(process=process_name), self.windows_logging(process_name):
                logging_module.set_file_logger()
                self.assertEqual(logging_module.logger.handlers, [])
                self.assertIsNone(logging_module.logger.log_file)
                logging_module.set_file_logger('account_a')
                logging_module.logger.info('实例日志')
                self.assertIn('实例日志', logging_module.get_log_file_path('account_a').read_text(encoding='utf-8'))
        with self.windows_logging('gui'):
            logging_module.set_file_logger()
            logging_module.logger.info('自动界面日志')
            self.assertIn('自动界面日志', logging_module.get_log_file_path('gui').read_text(encoding='utf-8'))

    def test_windows_can_switch_an_existing_automatic_handler_to_an_instance(self):
        with self.windows_logging('gui'):
            logging_module.set_file_logger()
            logging_module.logger.info('仅属于界面')
            old_handler = logging_module.logger.handlers[0]
            old_stream = old_handler.richd.console.file
            logging_module.set_file_logger('account_a')
            logging_module.logger.info('仅属于实例')
            self.assertTrue(old_stream.closed)
            self.assertNotIn('仅属于实例', logging_module.get_log_file_path('gui').read_text(encoding='utf-8'))
            self.assertIn('仅属于实例', logging_module.get_log_file_path('account_a').read_text(encoding='utf-8'))
            handler = logging_module.logger.handlers[0]
            logging_module.set_file_logger('account_a')
            self.assertEqual(logging_module.logger.handlers, [handler])
