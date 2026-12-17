from unittest.mock import Mock, patch
from weakref import ref

from module.ocr import al_ocr


class Session:
    def __init__(self, provider):
        self.provider = provider

    def get_providers(self):
        return [self.provider]


class EngineConfig(dict):
    enable_cpu_mem_arena = False


def test_directml_sessions_are_shared_while_owned_only(tmp_path):
    path = tmp_path / 'model.onnx'
    path.write_bytes(b'model')
    ort, make_options = object(), Mock()
    config = EngineConfig(intra_op_num_threads=2, inter_op_num_threads=1)
    provider = al_ocr.DML_EP

    def open_model(device='gpu'):
        return al_ocr._create_windows_ocr_session(
            ort, str(path), config, make_options, device, False,
        )

    with patch.object(al_ocr, 'create_onnx_session', side_effect=lambda *a, **kw: (
        Session(provider), provider,
    )) as create:
        model = open_model()
        assert model is open_model()
        assert create.call_count == 1
        assert model is not open_model('auto')
        config['intra_op_num_threads'] = 4
        assert model is not open_model()
        config['intra_op_num_threads'] = 2
        model_ref = ref(model)
        del model
        assert model_ref() is None
        assert open_model().get_providers() == [provider]
        assert create.call_count == 4


def test_directml_pool_does_not_reuse_cpu_fallback(tmp_path):
    path = tmp_path / 'model.onnx'
    path.touch()
    ort, make_options = object(), Mock()
    cpu = Session('CPUExecutionProvider')
    gpu = Session(al_ocr.DML_EP)
    config = EngineConfig()

    def open_model():
        return al_ocr._create_windows_ocr_session(
            ort, str(path), config, make_options, 'gpu', False,
        )

    with patch.object(al_ocr, 'create_onnx_session', side_effect=[
        (cpu, al_ocr.DML_EP), (gpu, al_ocr.DML_EP), (cpu, 'CPUExecutionProvider'),
    ]) as create:
        assert open_model() is cpu
        assert open_model() is gpu
        assert open_model() is gpu
        assert create.call_count == 2
        gpu.provider = 'CPUExecutionProvider'
        assert open_model() is cpu
        assert create.call_count == 3
