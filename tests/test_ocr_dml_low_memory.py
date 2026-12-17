from types import SimpleNamespace
from unittest.mock import Mock

from module.ocr import windows_ml as ml


def adapter(vendor):
    hardware = SimpleNamespace(vendor=vendor, metadata={}, type=SimpleNamespace(name='GPU'))
    return SimpleNamespace(ep_name=ml.DML_EP, device=hardware)


def test_opt_in_is_nvidia_directml_only(monkeypatch):
    monkeypatch.delenv(ml.DML_LOW_MEMORY_ENV, raising=False)
    assert list(ml._dml_provider_variants(adapter('NVIDIA'))) == [{}]
    monkeypatch.setenv(ml.DML_LOW_MEMORY_ENV, '1')
    assert list(ml._dml_provider_variants(adapter('NVIDIA'))) == [
        {'disable_metacommands': 'true'}, {},
    ]
    assert list(ml._dml_provider_variants(adapter('AMD'))) == [{}]


def test_opt_in_retries_same_gpu_before_cpu_fallback(monkeypatch):
    selected = adapter('NVIDIA')
    monkeypatch.setattr(ml, 'os', SimpleNamespace(
        name='nt', environ={ml.DML_LOW_MEMORY_ENV: '1'},
    ))
    monkeypatch.setattr(ml, '_iter_preferred_devices', lambda *a, **kw: [selected])
    monkeypatch.setattr(ml, '_vendor_execution_provider_names', lambda *a: [])
    first, second = Mock(), Mock()
    wrong, gpu = Mock(), Mock()
    wrong.get_providers.return_value = ['CPUExecutionProvider']
    gpu.get_providers.return_value = [ml.DML_EP]
    ort = SimpleNamespace(
        SessionOptions=Mock(side_effect=[first, second]),
        ExecutionMode=SimpleNamespace(ORT_SEQUENTIAL=0),
        InferenceSession=Mock(side_effect=[wrong, gpu]),
    )

    assert ml.create_onnx_session(ort, 'model.onnx', device_preference='gpu') == (gpu, ml.DML_EP)
    first.add_provider_for_devices.assert_called_once_with([selected], {'disable_metacommands': 'true'})
    second.add_provider_for_devices.assert_called_once_with([selected], {})
    assert ort.InferenceSession.call_count == 2


def test_opt_in_disables_silent_runtime_fallback(monkeypatch):
    selected = adapter('NVIDIA')
    monkeypatch.setattr(ml, 'os', SimpleNamespace(
        name='nt', environ={ml.DML_LOW_MEMORY_ENV: '1'},
    ))
    monkeypatch.setattr(ml, '_iter_preferred_devices', lambda *a, **kw: [selected])
    monkeypatch.setattr(ml, '_vendor_execution_provider_names', lambda *a: [])
    gpu = Mock()
    gpu.get_providers.return_value = [ml.DML_EP]
    ort = SimpleNamespace(
        SessionOptions=Mock(),
        ExecutionMode=SimpleNamespace(ORT_SEQUENTIAL=0),
        InferenceSession=Mock(return_value=gpu),
    )
    assert ml.create_onnx_session(ort, 'model.onnx', device_preference='gpu') == (gpu, ml.DML_EP)
    gpu.disable_fallback.assert_called_once_with()
    assert ort.InferenceSession.call_count == 1
