"""台服大世界海域名称 OCR 误识别的回归测试。

台服 OCR 会把「NA海域西南B」的「域」识别成「或」，导致 name_to_zone() 找不到区域并触发 MapDetectionError。
"""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from module.os.operation_siren import OperationSiren


class TestTwZoneNameOcr(unittest.TestCase):
    def build_runner(self):
        runner = OperationSiren.__new__(OperationSiren)
        runner.config = SimpleNamespace(SERVER='tw')
        runner.device = SimpleNamespace(image=None)
        return runner

    def zone_name(self, ocr_text):
        with patch('module.os.map_operation.Ocr') as ocr:
            ocr.return_value.ocr.return_value = ocr_text
            return self.build_runner().get_zone_name()

    def test_domain_misread_as_or(self):
        self.assertEqual(self.zone_name('NA海或西南B'), 'NA海域西南B')

    def test_zone_can_be_resolved(self):
        name = self.zone_name('NA海或西南B')
        zone = self.build_runner().name_to_zone(name)
        self.assertEqual(zone.zone_id, 22)


if __name__ == '__main__':
    unittest.main()
