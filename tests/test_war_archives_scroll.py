"""作战档案翻页时，短滚动条或短暂遮挡不能中断搜索。"""

from types import SimpleNamespace
from unittest import mock

import numpy as np
import pytest

from campaign.campaign_war_archives import campaign_base as archives
from alas import AzurLaneAutoScript
from module.exception import EmulatorNotRunningError
from module.ui.scroll import Scroll


def make_thumb(*rows):
    image = np.zeros((565, 7, 3), dtype=np.uint8)
    for start, end in rows:
        image[start:end, :] = (247, 211, 66)
    return image


def test_war_archives_short_thumb_requires_a_contiguous_run():
    scroll = archives.WAR_ARCHIVES_SCROLL
    image = make_thumb((43, 50), (83, 119))
    main = SimpleNamespace(image_crop=lambda *args, **kwargs: image)

    # Same mask lengths as the screenshot after the reported first swipe.
    assert not Scroll.appear(scroll, main)
    assert scroll.appear(main)
    assert scroll.length == 43

    image = make_thumb(*((row, row + 1) for row in range(43, 119, 2)))
    assert not scroll.appear(main)


def test_war_archives_search_continues_after_first_swipe():
    frames = [
        make_thumb((0, 77)),
        make_thumb(),  # A frame while the swipe effect obscures the thumb.
        make_thumb((43, 50), (83, 119)),
        make_thumb((118, 195)),
    ]
    target = object()
    frames = iter(frames)
    device = SimpleNamespace(image=next(frames), click_record=[])
    main = SimpleNamespace(
        device=device, appear=lambda _: True,
        image_crop=lambda *args, **kwargs: device.image,
        _archives_loading_complete=lambda: True,
        _get_archives_entrance=lambda _: target if device.image[150, 0, 0] else None,
    )

    def screenshot():
        device.image = next(frames)

    device.screenshot = mock.Mock(side_effect=screenshot)
    with mock.patch.object(archives.WAR_ARCHIVES_SCROLL, 'next_page') as swipe:
        assert archives.CampaignBase._search_archives_entrance(main, 'war_archives_20210325_cn') is target
    assert swipe.call_count == 2
    assert device.screenshot.call_count == 3


def test_missing_archive_delays_only_its_task():
    main = mock.Mock()
    main.first_run = True
    main._search_archives_entrance.return_value = None
    main.config.Campaign_Event = 'war_archives_20210325_cn'
    runner = SimpleNamespace(
        config_name='archive-scroll-test',
        _channel_float_done=True,
        config=main.config,
        war_archives=lambda: archives.CampaignBase.ui_goto_archives_campaign(main),
    )
    runner._run = lambda *args: AzurLaneAutoScript._run(runner, *args)
    with mock.patch.object(archives.WAR_ARCHIVES_SWITCH, 'set'), mock.patch('module.runtime.preview.set_task'):
        assert AzurLaneAutoScript.run(runner, 'war_archives', skip_first_screenshot=True) is False

    assert runner._war_archives_entrance_failed
    main.config.task_delay.assert_called_once_with(minute=30)
    main.config.task_call.assert_not_called()
    main.ui_click.assert_not_called()


def test_disconnect_still_reaches_normal_recovery():
    main = mock.Mock()
    main.first_run = True
    main._search_archives_entrance.side_effect = EmulatorNotRunningError

    with mock.patch.object(archives.WAR_ARCHIVES_SWITCH, 'set'), pytest.raises(EmulatorNotRunningError):
        archives.CampaignBase.ui_goto_archives_campaign(main)

    main.config.task_delay.assert_not_called()
    main.config.task_stop.assert_not_called()
