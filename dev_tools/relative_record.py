import os
import sys

from PIL import Image
from tqdm import tqdm

import module.config.server as server

server.server = 'cn'  # 无需修改，用于避免服务器配置未初始化的异常。

from module.base.utils import *
from module.config.config import AzurLaneConfig
from module.device.device import Device
from module.map_detection.os_grid import OSGrid
from module.map_detection.view import View
from module.os.config import OSConfig

CONFIG = 'alas'
FOLDER = './screenshots/record'
NAME = 'Akashi'
NODE = (5, 5)

if __name__ == '__main__':
    for folder in [FOLDER, os.path.join(FOLDER, NAME)]:
        if not os.path.exists(folder):
            os.mkdir(folder)

    cfg = AzurLaneConfig(CONFIG).merge(OSConfig())
    # alas.json 中存的是小写 'droidcast_raw'，无效值会被重置为 auto，这里用正确大小写
    cfg.Emulator_ScreenshotMethod = 'DroidCast_raw'
    device = Device(config=cfg, initialize_runtime=False)
    device.disable_stuck_detection()
    device.screenshot_interval_set(0.013)  # ~75fps

    view = View(cfg, mode='os', grid_class=OSGrid)
    view.detector_set_backend('homography')
    storage = ((10, 7), [(110.307, 103.657), (1012.311, 103.657), (-32.959, 600.567), (1113.057, 600.567)])
    view.backend.load_homography(storage=storage)

    image = device.screenshot()
    view.load(image)
    # 网格对齐在两次运行间会漂移，按舰队位置动态取正下方一格
    cx, cy = view.center_loca
    NODE = (cx, cy + 1)
    print('center:', (cx, cy), '-> NODE:', NODE)
    grid = view[NODE]

    crop = rgb2gray(grid.relative_crop((-0.5, -1, 0.5, 0), shape=(60, 60)))
    Image.fromarray(crop, mode='L').save('./screenshots/record_preview.png')

    if '--preview' in sys.argv:
        print('预览图: ./screenshots/record_preview.png')
        print('格子:', NODE)
        sys.exit(0)

    print('请检查预览图 ./screenshots/record_preview.png 是否裁剪了正确的目标区域')
    print('录制参数: 10000 帧 @ ~75fps')

    # 边截边存，避免 10000 帧全量缓存占满内存
    for n in tqdm(range(10000)):
        image = device.screenshot()
        grid.image = np.array(image)
        image = rgb2gray(grid.relative_crop((-0.5, -1, 0.5, 0), shape=(60, 60)))
        Image.fromarray(image, mode='L').save(os.path.join(FOLDER, NAME, f'{n}.png'))

    print('relative_record 录制完成')
