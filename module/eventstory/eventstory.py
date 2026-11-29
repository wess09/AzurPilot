from module.eventstory.eventstory_base import EventStoryBase


class EventStory(EventStoryBase):
    def run(self):
        if (self.config.SERVER != 'tw'
                and self.config.cross_get('Coalition.Campaign.Event') == 'coalition_20261124'):
            from module.eventstory.eventstory_20261124 import EventStory20261124

            EventStory20261124(config=self.config, device=self.device).run()
            return

        super().run()


if __name__ == '__main__':
    EventStory('alas').run()
