"""ATX/UiAutomator2 兼容初始化。仅在实际使用 U2 或安装 ATX 时加载。

此模块由 Python 导入锁保证一次性完成补丁，再把同一客户端实现交给各调用方；
普通 ADB 截图、输入和 XML 层级解析不需要加载它。
"""

import os
import tarfile
import tempfile
import zlib

from module.device.pkg_resources import get_distribution  # noqa: F401

import adbutils
import requests
import uiautomator2 as u2
import uiautomator2cache
from uiautomator2 import _Service
from urllib3.exceptions import HTTPError as Urllib3HTTPError

from module.logger import logger


# Patch uiautomator2 appdir
u2.init.appdir = os.path.dirname(uiautomator2cache.__file__)

# Patch uiautomator2 logger
u2_logger = u2.logger
u2_logger.debug = logger.info
u2_logger.info = logger.info
u2_logger.warning = logger.warning
u2_logger.error = logger.error
u2_logger.critical = logger.critical


def setup_logger(*args, **kwargs):
    return u2_logger


u2.setup_logger = setup_logger
u2.init.setup_logger = setup_logger


_u2_mirror_download = u2.init.mirror_download


def mirror_download(url, filename=None, logger=u2_logger):
    """优先下载 ATX 镜像，失败时使用同版本、同架构的 GitHub 发布包。"""
    if not url.startswith('https://atx.azurpilot.com/'):
        return _u2_mirror_download(url, filename, logger=logger)

    from module.base import http

    storepath = u2.init.gen_cachepath(url)
    try:
        return http.download_file(url, storepath)
    except (http.RequestException, requests.RequestException, Urllib3HTTPError,
            FileNotFoundError, AssertionError, TypeError, ValueError) as exc:
        logger.warning('ATX Agent 镜像下载失败，回退 GitHub：%s', exc)

    github_url = u2.init.GITHUB_BASEURL + '/atx-agent/releases/download/%s/%s' % (
        u2.version.__atx_agent_version__, os.path.basename(url))
    return u2.init.cache_download(github_url, filename, storepath=storepath, logger=logger)


u2.init.mirror_download = mirror_download


# Patch Initer
class PatchedIniter(u2.init.Initer):
    @property
    def atx_agent_url(self):
        files = {
            'armeabi-v7a': 'atx-agent_{v}_linux_armv7.tar.gz',
            # 'arm64-v8a': 'atx-agent_{v}_linux_armv7.tar.gz',
            'arm64-v8a': 'atx-agent_{v}_linux_arm64.tar.gz',
            'armeabi': 'atx-agent_{v}_linux_armv6.tar.gz',
            'x86': 'atx-agent_{v}_linux_386.tar.gz',
            'x86_64': 'atx-agent_{v}_linux_386.tar.gz',
        }
        name = None
        for abi in self.abis:
            name = files.get(abi)
            if name:
                break
        if not name:
            raise Exception(
                "arch(%s) need to be supported yet, please report an issue in github"
                % self.abis)
        return 'https://atx.azurpilot.com/%s' % (
            name.format(v=u2.version.__atx_agent_version__))

    @staticmethod
    def _atx_archive_valid(path):
        """确认缓存是包含完整 agent 文件的 gzip 归档，排除错误页和下载残片。"""
        try:
            with tarfile.open(path, 'r:gz') as archive:
                member = archive.getmember('atx-agent')
                if not member.isfile() or member.size <= 0:
                    return False
                with archive.extractfile(member) as binary:
                    while binary.read(64 * 1024):
                        pass
            return True
        except (OSError, EOFError, tarfile.TarError, KeyError, zlib.error):
            return False

    def _cache_atx_agent(self, url):
        """预填上游缓存，避免下载器的固定 Origin 触发 CNB 跨域拒绝。"""
        path = u2.init.gen_cachepath(url)
        if self._atx_archive_valid(path):
            return

        from module.base import http

        os.makedirs(os.path.dirname(path), exist_ok=True)
        version = u2.version.__atx_agent_version__
        official = f'https://github.com/openatx/atx-agent/releases/download/{version}/{os.path.basename(url)}'
        last_error = None
        for source in (url, official):
            partial = None
            try:
                self.logger.info(f'[设备-ATX] 下载 {source}')
                # 上游固定发送 Origin: https://github.com，重定向到 CNB 后会得到 403。
                with http.get(source, download=True, stream=True, headers={'Accept-Encoding': 'identity'},
                              timeout=(5, 30)) as response:
                    response.raise_for_status()
                    with tempfile.NamedTemporaryFile(dir=os.path.dirname(path), suffix='.part',
                                                     delete=False) as output:
                        partial = output.name
                        for chunk in response.iter_content(64 * 1024):
                            output.write(chunk)
                    expected = response.headers.get('Content-Length')
                    if expected is not None and os.path.getsize(partial) != int(expected):
                        raise ValueError('atx-agent 下载长度不完整')
                if not self._atx_archive_valid(partial):
                    raise ValueError('atx-agent 下载内容不是有效的 agent 归档')
                os.replace(partial, path)
                return
            except (http.RequestException, ValueError) as error:
                self.logger.warning(f'[设备-ATX] 下载失败 {source}: {error}')
                last_error = error
            finally:
                if partial is not None and os.path.exists(partial):
                    os.unlink(partial)
        raise last_error

    def push_url(self, url, dest=None, mode=0o755, tgz=False, extract_name=None):
        """仅修正 agent 下载，解包、推送及其他资源沿用上游安装流程。"""
        if tgz and extract_name == 'atx-agent' and url == self.atx_agent_url:
            self._cache_atx_agent(url)
        return super().push_url(url, dest=dest, mode=mode, tgz=tgz, extract_name=extract_name)

    @property
    def minicap_urls(self):
        return []


u2.init.Initer = PatchedIniter


class IniterNoMinicap(u2.init.Initer):
    """禁止在模拟器上安装 minicap 的 Initer。"""

    @property
    def minicap_urls(self):
        """返回空 URL 列表，禁止在模拟器上下载安装 minicap。"""
        return []


class Device(u2.Device):
    """继承 u2.Device，兼容辅助 APK 检查并禁用悬浮窗。"""

    def _is_apk_required(self) -> bool:
        """按安装路径检查辅助 APK，避免解析测试包未声明的 versionName。

        uiautomator2 旧实现用版本解析判断存在性；新版 packaging 拒绝空版本，
        但随库分发的测试 APK 本身没有 versionName，不能据此要求重新安装。
        """
        for package in ('com.github.uiautomator', 'com.github.uiautomator.test'):
            result = self.shell(['pm', 'path', package])
            if result.exit_code != 0 or not any(
                    line.strip().startswith('package:/') for line in result.output.splitlines()):
                return True
        return False

    def show_float_window(self, show=True):
        """禁止弹出悬浮窗。"""
        pass


# 猴子补丁
u2.init.Initer = IniterNoMinicap
u2.Device = Device


class PrivateAdbDevice(u2.Device):
    """让 uiautomator2 的端口转发和 agent 初始化使用本设备的 ADB 客户端。"""

    def __init__(self, client, serial):
        super().__init__(serial)
        self.client = client

    @property
    def _adb_device(self):
        return self.client.device(self._serial)

    def _wait_for_device(self, timeout=None):
        try:
            self.client.wait_for(self._serial, timeout=timeout or 3)
        except adbutils.AdbTimeout:
            return None
        return self._adb_device


class U2Service(_Service):
    def __init__(self, name, u2obj):
        self.name = name
        self.u2obj = u2obj
        self.service_url = self.u2obj.path2url("/services/" + name)
