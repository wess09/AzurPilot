"""按掉落统计的中央裁剪约定匹配仓库物品。"""

import cv2
import numpy as np

from module.statistics.item import ItemGrid


class MaterialTemplates:
    """将画面统一到 96px 尺度，与已经裁好的中央模板匹配。"""

    def __init__(self, items):
        from module.storage_item import assets

        self.identifiers = [item['id'] for item in items]
        self.index = {identifier: index for index, identifier in enumerate(self.identifiers)}
        self.templates = [getattr(assets, item['warehouse_template']) for item in items]
        self.images = [template.image for template in self.templates]
        self.backgrounds = np.array([item['background'] for item in items])
        self.grids = {}
        groups = {}
        for item, template in zip(items, self.templates):
            area = tuple(item.get('match_area', (40, 21, 89, 70)))
            groups.setdefault(area, {})[item['id']] = template
        for area, templates in groups.items():
            self.grids[area] = self._grid(templates, area)

        self.detail_grids = {}
        self.detail_families = {}
        groups = {}
        for item, template in zip(items, self.templates):
            if 'detail_area' in item:
                family = template.name.rsplit('_', 1)[0]
                self.detail_families[item['id']] = family
                area = tuple(item['detail_area'])
                groups.setdefault((family, area), {})[item['id']] = getattr(assets, item['detail_template'])
        for (family, area), templates in groups.items():
            self.detail_grids[family] = self._grid(templates, area)

    @staticmethod
    def _grid(templates, area):
        grid = ItemGrid(grids=None, templates={}, template_area=area)
        for name, template in templates.items():
            grid.templates[name] = template.image
            grid.colors[name] = cv2.mean(template.image)[:3]
            grid.templates_hit[name] = 0
        grid.next_template_index = len(templates)
        return grid

    @staticmethod
    def _scores(grid, image, names=None):
        x1, y1, x2, y2 = grid.template_area
        return grid.match_scores(image, names, search_area=(x1 - 2, y1 - 2, x2 + 2, y2 + 2))

    def scores(self, icon, identifier=None, *, context=None):
        if context is not None:
            icon = context[2:130, 2:130]
        image = cv2.resize(icon, (96, 96), interpolation=cv2.INTER_CUBIC)
        color = image[5:13, 5:13].mean(axis=(0, 1))
        names = {self.identifiers[i] for i in np.flatnonzero(np.max(np.abs(self.backgrounds - color), axis=1) <= 45)}
        if identifier is not None:
            names.intersection_update((identifier,))
        scores = {}
        for grid in self.grids.values():
            scores.update(self._scores(grid, image, names.intersection(grid.templates)))
        details = {}
        for name, score in scores.items():
            family = self.detail_families.get(name)
            if score < .90 or family is None:
                continue
            if family not in details:
                fields = self._scores(self.detail_grids[family], image)
                details[family] = max(fields, key=fields.get) if fields else None
            if details[family] != name:
                scores[name] = 0.
        if identifier is not None:
            scores.setdefault(identifier, 0.)
        return scores
