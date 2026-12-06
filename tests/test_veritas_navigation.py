from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from module.campaign.campaign_event import CampaignEvent
from module.coalition.assets import VERITAS_FROM_MAIN, VERITAS_FROM_MAIN_WHITE, VERITAS_MAIN_ENTRANCE
from module.eventstory.eventstory_20261124 import EventStory20261124
from module.exception import GameStuckError
from module.ui.assets import CAMPAIGN_MENU_GOTO_EVENT
from module.ui.page import page_campaign_menu, page_coalition_veritas, page_event, page_main, page_main_white


def make_navigation(server, pages, white=False, clickable=None):
    ui = Mock()
    ui.config = SimpleNamespace(SERVER=server, Campaign_Event='coalition_20261124')
    ui.ui_goto_veritas = lambda: CampaignEvent.ui_goto_veritas(ui)
    ui.ui_current = page_event
    ui.ui_get_current_page.return_value = page_event
    ui.ui_additional.return_value = False
    ui.ui_page_appear.side_effect = lambda page, **_: page == ui.ui_current
    ui.appear.side_effect = lambda button, **_: button is page_main_white.check_button and white
    ui.appear_then_click.side_effect = lambda button, **_: button is clickable
    ui.is_event_entrance_available.return_value = True

    def frames(**_):
        for page in pages:
            ui.ui_current = page
            yield None

    ui.loop.side_effect = frames
    return ui


@pytest.mark.parametrize(('server', 'white', 'source', 'button', 'offset'), [
    ('cn', True, page_main, VERITAS_FROM_MAIN_WHITE, (20, 20)),
    ('cn', False, page_main, VERITAS_FROM_MAIN, (120, 20)),
    ('tw', False, page_campaign_menu, CAMPAIGN_MENU_GOTO_EVENT, (20, 20)),
])
def test_veritas_selects_the_expected_entrance(server, white, source, button, offset):
    ui = make_navigation(server, [source, page_coalition_veritas], white=white, clickable=button)

    assert CampaignEvent.ui_goto_coalition(ui) is True
    ui.appear_then_click.assert_called_once_with(button, offset=offset)
    if server == 'tw':
        ui.ui_goto.assert_called_once_with(page_campaign_menu)
    else:
        ui.ui_goto_main.assert_called_once_with()
        ui.ui_goto.assert_not_called()
    assert ui.ui_current == page_coalition_veritas


def test_legacy_white_template_remains_a_fallback():
    ui = make_navigation('cn', [page_main, page_coalition_veritas], white=True, clickable=VERITAS_MAIN_ENTRANCE)

    assert ui.ui_goto_veritas() is True
    assert ui.appear_then_click.call_args_list == [
        call(VERITAS_FROM_MAIN_WHITE, offset=(20, 20)),
        call(VERITAS_MAIN_ENTRANCE, offset=(20, 20)),
    ]


def test_veritas_timeout_does_not_reenter_the_shared_rerun():
    ui = make_navigation('cn', [page_main, page_event], clickable=VERITAS_FROM_MAIN)

    with pytest.raises(GameStuckError, match='真理学院'):
        ui.ui_goto_veritas()

    ui.loop.assert_called_once_with(timeout=12)
    ui.appear_then_click.assert_called_once_with(VERITAS_FROM_MAIN, offset=(120, 20))
    ui.ui_goto.assert_not_called()


def test_selected_story_uses_veritas_navigation_before_changing_mode():
    ui = Mock(event_name='coalition_20261124')
    ui._wait_event_story_state.return_value = 'story'
    assert EventStory20261124.ui_goto_event_story(ui) == 'story'
    assert ui.method_calls[:2] == [
        call.ui_goto_veritas(),
        call.coalition_ensure_mode(event='coalition_20261124', mode='story'),
    ]
