from module.base.timer import Timer
from module.campaign.campaign_base import CampaignBase as BaseCampaign
from module.exception import CampaignNameError, ScriptEnd
from module.logger import logger
from module.ui.page import page_event


class CampaignBase(BaseCampaign):
    def refresh_entrance_after_retirement(self, button):
        # 入口判断与 enter_map 的 appear_then_click 保持同一颜色容差（30），
        # 避免把仍可点击的旧入口误判为需要重新识别。
        if not self.ui_page_appear(page_event) or self.appear(button, threshold=30):
            return button
        limit = Timer(3, count=2).start()
        while True:
            try:
                self._get_stage_name(self.device.image)
                refreshed = self.campaign_get_entrance(button.name.lower())
                if self.appear(refreshed, threshold=30):
                    logger.info(f'[战役] 退役返回后已重新定位关卡入口：{refreshed}')
                    return refreshed
            except (CampaignNameError, IndexError):
                pass
            if limit.reached():
                self.config.Scheduler_Enable = False
                raise ScriptEnd('退役返回后无法重新识别活动关卡入口')
            self.device.screenshot()
