import builtins
import importlib.util
import io
from pathlib import Path
import pickle
import sys
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from module.ocr import rpc


class OcrRpcLazyTests(unittest.TestCase):
    def test_managed_windows_health_keeps_heavy_imports_out_until_first_ocr(self):
        path = Path(rpc.__file__)
        spec = importlib.util.spec_from_file_location("_ocr_rpc_managed_test", path)
        sidecar = importlib.util.module_from_spec(spec)
        imported = []
        original_import = builtins.__import__
        heavy = {"module.logger", "module.runtime.setting", "module.ocr.models"}

        def record_import(name, *args, **kwargs):
            if name in heavy:
                imported.append(name)
            return original_import(name, *args, **kwargs)

        payload = {"test": [1, 2, 3]}
        model = SimpleNamespace(ocr=Mock(return_value="recognized"))
        models = ModuleType("module.ocr.models")
        models.OcrModel = Mock(return_value=SimpleNamespace(azur_lane=model))

        def make_server(service):
            def run():
                for key in dir(service):
                    getattr(service, key)
                self.assertEqual(service.hello(), "hello")
                self.assertEqual(imported, [])
                self.assertEqual(service.ocr("azur_lane", pickle.dumps(payload)), "recognized")
                self.assertEqual(imported, ["module.ocr.models"])
                models.OcrModel.assert_called_once_with()
                model.ocr.assert_called_once_with(payload)

            return SimpleNamespace(bind=Mock(), run=run)

        with (
            patch("builtins.__import__", side_effect=record_import),
            patch.dict(sys.modules, {
                "module.ocr.models": models,
                "zerorpc": SimpleNamespace(Server=make_server),
            }),
        ):
            spec.loader.exec_module(sidecar)
            with (
                patch.object(sidecar, "sys", SimpleNamespace(
                    platform="win32", argv=["gui.py"], stdout=io.StringIO())),
                patch.object(sidecar.multiprocessing, "parent_process", return_value=object()),
                patch.object(sidecar.multiprocessing, "current_process",
                             return_value=SimpleNamespace(name="Process-1")),
                patch.object(sidecar.signal, "signal"),
            ):
                sidecar.start_ocr_server(port=45678)

    def test_health_does_not_load_models_and_first_request_is_dispatched(self):
        models = ModuleType('module.ocr.models')
        local_model = SimpleNamespace(set_cand_alphabet=Mock(return_value='ok'))
        models.OcrModel = Mock(return_value=SimpleNamespace(azur_lane=local_model))

        def make_server(service):
            # zerorpc checks every attribute at startup, including properties.
            for key in dir(service):
                getattr(service, key)
            models.OcrModel.assert_not_called()

            def run():
                self.assertEqual(service.hello(), 'hello')
                models.OcrModel.assert_not_called()
                self.assertEqual(service.set_cand_alphabet('azur_lane', '01'), 'ok')
                self.assertEqual(service.set_cand_alphabet('azur_lane', '23'), 'ok')
                models.OcrModel.assert_called_once_with()
                self.assertEqual(
                    [args.args for args in local_model.set_cand_alphabet.call_args_list],
                    [('01',), ('23',)],
                )

            return SimpleNamespace(bind=Mock(), run=run)

        with patch.dict(sys.modules, {
            'module.ocr.models': models,
            'zerorpc': SimpleNamespace(Server=make_server),
        }):
            rpc.start_ocr_server(port=45678)
