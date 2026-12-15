"""全局公告服务模块。

负责从远端获取公告，支持缓存与并发保护。
"""

import threading
import time
from typing import Any, Dict, Optional

from module.base.api_client import ApiClient
from module.logger import logger


class AnnouncementService:
    """提供公告缓存与获取能力的服务类。

    Attributes:
        _ttl (int): 缓存过期时间（秒）。
        _lock (threading.Lock): 线程安全锁。
        _cached (Optional[Dict[str, Any]]): 缓存的公告数据。
        _last_fetch (float): 上次成功请求的时间戳。
    """

    def __init__(self, ttl: int = 90, fetch_wait_timeout: float = 3.0):
        """初始化公告服务。

        Args:
            ttl (int, optional): 缓存生存时间（秒）。默认为 90。
            fetch_wait_timeout (float, optional): 单次拉取最多等待秒数，超时返回缓存而不阻塞。默认为 3.0。
        """
        self._ttl = ttl
        self._fetch_wait_timeout = fetch_wait_timeout
        self._lock = threading.Lock()
        self._cached: Optional[Dict[str, Any]] = None
        self._last_fetch: Optional[float] = None
        self._fetching = False

    def get(self, force: bool = False) -> Optional[Dict[str, Any]]:
        """获取当前最新公告（带硬超时保护，解析失败或超时绝不长期阻塞）。

        Args:
            force (bool, optional): 为 True 时跳过缓存 TTL 强制重新拉取。默认为 False。

        Returns:
            Optional[Dict[str, Any]]: 公告数据字典，包含 announcementId, title, content, url 等；无公告时返回 None。
        """
        with self._lock:
            # A failed or empty response also needs a cooldown on reconnect.
            if self._fetching or (not force and self._last_fetch is not None
                                  and time.monotonic() - self._last_fetch < self._ttl):
                return self._cached
            self._fetching = True
            cached_id = self._cached.get('announcementId') if self._cached else None
            fallback = self._cached

        done = threading.Event()

        def _fetch() -> None:
            data = None
            try:
                data = ApiClient.get_announcement(timeout=5, current_id=cached_id)
            except Exception as exc:
                logger.warning(f'[API] 拉取公告失败: {type(exc).__name__}')
            finally:
                with self._lock:
                    if data is not None:
                        self._cached = data or None
                    self._last_fetch = time.monotonic()
                    self._fetching = False
                done.set()

        try:
            threading.Thread(target=_fetch, name='AzurPilot-Announcement', daemon=True).start()
        except Exception:
            with self._lock:
                self._last_fetch = time.monotonic()
                self._fetching = False
            raise

        if not done.wait(timeout=self._fetch_wait_timeout):
            logger.debug('[API] 拉取公告超时未返回，先返回缓存结果')
            return fallback

        with self._lock:
            return self._cached


announcement_service = AnnouncementService()
