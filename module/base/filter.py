"""正则过滤系统模块。

提供基于正则表达式的 Filter 类，用于解析和匹配游戏物品（舰船、装备等）的过滤规则。
支持预设字符串和 ">" 分隔的优先级排序语法。
"""

from functools import reduce
import re

from module.logger import logger


class Filter:
    """正则过滤系统类。

    用于解析和匹配游戏物品（舰船、装备等）的过滤规则，
    支持预设字符串和 ">" 分隔的优先级排序语法。

    Attributes:
        regex (re.Pattern): 用于解析过滤字符串的正则表达式。
        attr (list[str]): 对象属性名列表，与正则捕获组一一对应。
        preset (tuple[str]): 内置的预设字符串元组。
        filter_raw (list[str]): 原始过滤字符串拆分列表。
        filter (list[list]): 解析后的过滤条件列表。
    """

    def __init__(self, regex, attr, preset=()):
        """初始化过滤器。

        Args:
            regex (str | re.Pattern): 正则表达式，用于解析过滤字符串。
            attr (list[str]): 对象属性名列表，与正则捕获组一一对应。
            preset (tuple | list): 内置的预设字符串列表，匹配时直接输出而不需要正则解析。
        """
        if isinstance(regex, str):
            regex = re.compile(regex)
        self.regex = regex
        self.attr = attr
        self.preset = tuple(list(p.lower() for p in preset))
        self.filter_raw = []
        self.filter = []

    def load(self, string):
        """加载过滤字符串，多个过滤条件之间用 ">" 连接。

        同时会将各种 Unicode 类 ">" 和 "-" 字符统一替换为标准 ASCII 字符。

        Args:
            string (str): 过滤规则字符串。
        """
        string = str(string)
        string = re.sub(r'[ \t\r\n]', '', string)
        string = re.sub(r'[＞﹥›˃ᐳ❯]', '>', string)
        string = re.sub(r'[‐‑‒–—―−－﹣﹘⁃]', '-', string)
        self.filter_raw = string.split('>')
        self.filter = [self.parse_filter(f) for f in self.filter_raw]

    def is_preset(self, filter):
        """判断过滤项是否属于预设字符串。

        Args:
            filter (str): 过滤项字符串。

        Returns:
            bool: 是否属于预设。
        """
        return len(filter) and filter.lower() in self.preset

    def apply(self, objs, func=None):
        """将过滤条件应用到对象列表上，返回匹配的结果。

        Args:
            objs (list): 对象和预设字符串的混合列表。
            func (Callable | None): 可选的额外过滤函数，接收一个对象，返回 True 表示保留。

        Returns:
            list: 匹配的对象和预设字符串列表，如 [object, object, object, 'reset']。
        """
        out = []
        for raw, filter in zip(self.filter_raw, self.filter):
            if self.is_preset(raw):
                raw = raw.lower()
                if raw not in out:
                    out.append(raw)
            else:
                for index, obj in enumerate(objs):
                    if self.apply_filter_to_obj(obj=obj, filter=filter) and obj not in out:
                        out.append(obj)

        if func is not None:
            objs, out = out, []
            for obj in objs:
                if isinstance(obj, str):
                    out.append(obj)
                elif func(obj):
                    out.append(obj)
                else:
                    # 丢弃该对象
                    pass

        return out

    def applys(self, objs, funcs):
        """将多个过滤函数依次应用到对象列表上。

        Args:
            objs (list): 对象和预设字符串的混合列表。
            funcs (list[Callable]): 过滤函数列表，每个函数接收一个对象并返回 True 表示保留。
                所有函数都返回 True 时对象才会被保留。

        Returns:
            list: 匹配的对象和预设字符串列表，如 [object, object, object, 'reset']。
        """
        return self.apply(objs, func=lambda x: all(func(x)for func in funcs))

    def apply_filter_to_obj(self, obj, filter):
        """检查对象是否满足过滤条件。

        Args:
            obj: 待检查的对象。
            filter (list): 过滤条件列表，与 self.attr 一一对应。

        Returns:
            bool: 对象是否满足过滤条件。
        """

        for attr, value in zip(self.attr, filter):
            if not value:
                continue

            obj_val = obj.__getattribute__(attr)
            
            # 允许通用物品（如没有特定 sub_genre 的 PlateT3）
            # 匹配带有特定 sub_genre 的过滤规则
            if attr == 'sub_genre' and obj_val is None:
                continue

            if str(obj_val).lower() != str(value):
                return False

        return True

    def parse_filter(self, string):
        """解析单个过滤条件字符串。

        Args:
            string (str): 过滤条件字符串。

        Returns:
            list: 解析后的属性值列表，无效过滤条件返回 ['1nVa1d', None, ...]。
        """
        string = string.replace(' ', '').lower()
        result = re.search(self.regex, string)

        if self.is_preset(string):
            return [string]

        if result and len(string) and result.span()[1]:
            return [result.group(index + 1) for index, attr in enumerate(self.attr)]
        else:
            logger.warning(f'[过滤器] 无效的过滤器: "{string}"。此选择器不匹配正则表达式，也不是预设。')
            # 无效的过滤条件将被忽略
            # 返回不可能匹配的值以确保被跳过
            return ['1nVa1d'] + [None] * (len(self.attr) - 1)
