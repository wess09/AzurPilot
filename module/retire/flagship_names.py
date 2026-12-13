"""三油国服普通模式的换船与清仓共用一份有序名单。"""

from module.exception import RequestHumanTakeover

CV_NAMES = {'bogue': '博格', 'ranger': '突击者', 'langley': '兰利', 'hermes': '竞技神'}


def three_oil(config):
    return (getattr(getattr(config, 'task', None), 'command', None) == 'ThreeOilLowCost'
            and config.SERVER == 'cn' and config.Campaign_Mode == 'normal'
            and config.GemsFarming_ChangeFlagship in ('ship', 'ship_equip'))


def flagship_names(config):
    preset = config.GemsFarming_CommonCV
    if preset == 'name_search':
        values = (config.GemsFarming_FlagshipShipNames or '').splitlines()
    elif preset == 'custom':
        values = (config.GemsFarming_CommonCVFilter or '').split('>')
    elif preset in ('any', 'eagle'):
        values = config.COMMON_CV_FILTER.split('>')
    else:
        values = [preset]

    names = []
    for value in values:
        value = value.strip()
        if not value:
            continue
        name = CV_NAMES.get(value.lower(), value)
        if name not in CV_NAMES.values():
            raise RequestHumanTakeover(f'三油旗舰不支持 {value!r}，请检查指定航母、过滤器或舰名')
        if preset == 'eagle' and name == CV_NAMES['hermes']:
            continue
        if name not in names:
            names.append(name)
    if not names:
        raise RequestHumanTakeover('三油旗舰名单为空，请指定旗舰航母或配置过滤器')
    return names
