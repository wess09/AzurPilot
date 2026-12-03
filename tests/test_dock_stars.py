"""Real star strips and scan-pass selection through DockScan's entry point."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pytest
from PIL import Image

from module.retire.dock_card_grid import CardBox
from module.retire.dock_scan import DockScan
from module.retire.dock_stars import read_stars
from module.runtime.fleet_tech import full_star_state

FIXTURES = Path(__file__).parent / 'fixtures/dock_attributes'


@pytest.mark.parametrize(('fixture', 'stars', 'maximum'), [('full', 6, 6), ('partial', 2, 5)])
def test_star_templates_with_small_card_offsets(fixture, stars, maximum):
    strip = np.asarray(Image.open(FIXTURES / f'stars-{fixture}.png').convert('RGB'))
    pixels = np.zeros((220, 146, 3), dtype=np.uint8)
    for dx, dy in ((0, 0), (-2, -2), (2, 2)):
        pixels.fill(0)
        pixels[179 + dy:215 + dy, 20 + dx:125 + dx] = strip
        actual = read_stars(pixels, CardBox(0, 0, (0, 0, 146, 208)))
        assert actual == dict(stars=stars, max_stars=maximum, full_star=stars == maximum)


def test_no_star_evidence_marks_only_the_card_for_review():
    pixels = np.zeros((220, 146, 3), dtype=np.uint8)
    actual = read_stars(pixels, CardBox(0, 0, (0, 0, 146, 208)))
    assert actual['review'] is True
    assert 'stars' not in actual and 'full_star' not in actual


@pytest.mark.parametrize(('attributes', 'skills', 'pages'), [
    (True, True, [0, 1, 2, 3]), (True, False, [0, 1, 2]),
    (False, True, [0, 3]), (False, False, [0]),
])
def test_selected_passes_are_the_only_pages_captured(attributes, skills, pages):
    scanner = DockScan.__new__(DockScan)
    scanner.config = SimpleNamespace(Dock_ScanAttributes=attributes, Dock_ScanSkills=skills)
    scanner.device = Mock()
    scanner._attribute_set = Mock()
    recorded = []
    pixels = np.zeros((220, 146, 3), dtype=np.uint8)
    box = CardBox(0, 0, (0, 0, 146, 208))

    def capture():
        recorded.append(scanner._attribute_set.call_args.args[0])
        return pixels

    def identity(*_):
        scanner._scan_slots = [{'name': '拉菲', 'review': False}]

    scanner._capture_dock, scanner._scan_panorama = capture, identity
    with patch('module.retire.dock_scan.find_card_boxes', return_value=[box]), \
            patch('module.retire.dock_scan.find_detail_boxes', return_value=[box]), \
            patch('module.retire.dock_scan.read_stars', return_value=dict(stars=2, max_stars=5, full_star=False)), \
            patch('module.retire.dock_scan.read_attributes', return_value=[dict(base_stats={'cannon': 6})]), \
            patch('module.retire.dock_scan.read_skills', return_value=[dict(skills=[3])]):
        scanner._scan_continuous(Mock(), Mock(), 1)
    assert recorded == pages
    [ship] = scanner._scan_slots
    assert (ship['stars'], ship['max_stars'], ship['full_star']) == (2, 5, False)
    assert ('base_stats' in ship) is attributes
    assert ('skills' in ship) is skills


def test_measured_full_star_is_kept_even_when_a_level_rule_would_guess_differently():
    assert full_star_state(dict(level=1, stars=6, max_stars=6, full_star=True)) is True
    assert full_star_state(dict(level=125, group_type=10117, stars=2, max_stars=5, full_star=False)) is False
    assert full_star_state(dict(level=1, full_star=True)) is False
