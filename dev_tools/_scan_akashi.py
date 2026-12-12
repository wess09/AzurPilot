import module.config.server as server

server.server = 'cn'

import sys

import cv2
import numpy as np

from module.logger import logger
logger.setLevel('WARNING')

from module.config.config import AzurLaneConfig
from module.device.device import Device
from module.map_detection.os_grid import OSGrid
from module.map_detection.view import View
from module.os.config import OSConfig
from module.base.utils import rgb2gray
from module.template.assets import TEMPLATE_SIREN_Akashi
cfg = AzurLaneConfig('alas').merge(OSConfig())
# alas.json 中存的是小写 'droidcast_raw'，无效值会被重置为 auto，这里用正确大小写
cfg.Emulator_ScreenshotMethod = 'DroidCast_raw'
device = Device(config=cfg, initialize_runtime=False)
device.screenshot_interval_set(0.3)

view = View(cfg, mode='os', grid_class=OSGrid)
view.detector_set_backend('homography')
storage = ((10, 7), [(110.307, 103.657), (1012.311, 103.657), (-32.959, 600.567), (1113.057, 600.567)])
view.backend.load_homography(storage=storage)

# 明石模板：main = 已装主模板, A/B = 备用模板
AKASHI_TPLS = [
    ('main', list(TEMPLATE_SIREN_Akashi.image) if TEMPLATE_SIREN_Akashi.is_gif else [TEMPLATE_SIREN_Akashi.image])
]


def best_match(image):
    """对格子图像匹配全部明石模板（含水平镜像），返回 (最高相似度, 命中模板标识)。"""
    best, which = 0.0, None
    for name, frames in AKASHI_TPLS:
        for fi, t in enumerate(frames):
            for j, tt in enumerate((t, cv2.flip(t, 1))):
                res = cv2.matchTemplate(image, tt, cv2.TM_CCOEFF_NORMED)
                _, sim, _, _ = cv2.minMaxLoc(res)
                if sim > best:
                    best = sim
                    which = f'{name}#{fi}{"-flip" if j else ""}'
    return best, which


def scan_once():
    """对当前画面全格跑明石匹配，按相似度降序返回 (格子, 相似度, 模板) 列表。"""
    view.load(device.screenshot())
    results = []
    for grid in view:
        image = rgb2gray(grid.relative_crop((-0.5, -1, 0.5, 0), shape=(60, 60)))
        best, which = best_match(image)
        results.append((grid.location, best, which))
    results.sort(key=lambda r: -r[1])
    return results


if '--once' in sys.argv:
    results = scan_once()
    for loca, sim, which in results[:5]:
        print(f'{loca}  sim={sim:.4f}  tpl={which}')
    print('AKASHI HIT:', [r[0] for r in results if r[1] > 0.8])
    sys.exit(0)

print('实时扫描中，移动舰队观察；Ctrl+C 退出')
while True:
    results = scan_once()
    hits = [(l, s, w) for l, s, w in results if s > 0.8]
    if hits:
        print('HIT: ' + ', '.join(f'{l} {s:.3f} {w}' for l, s, w in hits))
