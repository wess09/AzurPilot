"""Run one registry project through the Android bridge, inside AP's existing scheduler.

Only the bridge owns the handoff and authenticates Maa's terminal broadcast. A
successful Activity launch, an idle UI, or a timeout is never a drain receipt.
"""

import json
import re
import shlex
import threading
import time
from pathlib import Path
from uuid import uuid4

from module.logger import logger

_PACKAGE = re.compile(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+')
_ACTIVITY = re.compile(r'\.?[A-Za-z_][A-Za-z0-9_.$]*')


def load_project(registry, project_id):
    """Load an enabled project; adding a project requires JSON and an icon only."""
    path = Path(registry)
    data = json.loads(path.read_text(encoding='utf-8'))
    if data.get('version') != 1 or not isinstance(data.get('projects'), list):
        raise ValueError('PhoneMaa registry must contain version=1 and projects[]')
    ids = [p['id'] for p in data['projects']]
    if len(set(ids)) != len(ids):
        raise ValueError('Duplicate PhoneMaa project id')
    project = next((p for p in data['projects'] if p['id'] == project_id), None)
    if project is None or project.get('enabled') is not True:
        raise ValueError(f'PhoneMaa project is missing or disabled: {project_id}')
    if not isinstance(project.get('display_name'), str) or not project['display_name']:
        raise ValueError('PhoneMaa display_name is required')
    icon = (path.parent / project['icon']).resolve()
    if not icon.is_relative_to(path.parent.resolve()) or not icon.is_file():
        raise ValueError('PhoneMaa icon must be a file inside the registry directory')
    game, host, run = project['game'], project['host'], project['run']
    for item in (game, host):
        if not _PACKAGE.fullmatch(item['package']):
            raise ValueError('Invalid Android package')
    if not _ACTIVITY.fullmatch(host['entry']):
        raise ValueError('Invalid host Activity')
    if game.get('activity') and not _ACTIVITY.fullmatch(game['activity']):
        raise ValueError('Invalid game Activity')
    if any(type(game.get(key)) is not bool for key in ('force_stop_before', 'force_stop_after')):
        raise ValueError('force_stop_before/after must be booleans')
    args = host['args']
    if set(args) - {'profile', 'tasks', 'options'} or not isinstance(args.get('profile'), str):
        raise ValueError('host.args accepts profile, tasks and options only')
    if 'tasks' in args and (not isinstance(args['tasks'], list) or not args['tasks']
                           or any(not isinstance(t, str) or not t for t in args['tasks'])
                           or len(set(args['tasks'])) != len(args['tasks'])):
        raise ValueError('tasks must contain unique, nonempty PI V2 task names')
    if 'options' in args and not isinstance(args['options'], dict):
        raise ValueError('options must be keyed by PI V2 task name')
    if run.get('mode') != 'activity' or run.get('wait_for') != 'broadcast':
        raise ValueError('Only activity + authenticated terminal broadcast is supported')
    if type(run.get('timeout_s')) is not int or not 1 <= run['timeout_s'] <= 86400:
        raise ValueError('timeout_s must be an integer in 1..86400')
    for phase in ('pre', 'post'):
        steps = project.get(phase, [])
        if not isinstance(steps, list) or len(steps) > 16:
            raise ValueError('pre/post must be bounded sequential lists')
        for step in steps:
            if set(step) - {'action', 'package', 'timeout_s'}:
                raise ValueError('Unknown pre/post argument')
            if step['action'] not in ('force_stop', 'wait_foreground'):
                raise ValueError('Only force_stop and wait_foreground primitives are supported')
            if step['package'] not in (game['package'], host['package']):
                raise ValueError('A primitive may address only the declared game or host')
            timeout = step.get('timeout_s', 15)
            if type(timeout) is not int or not 1 <= timeout <= 120:
                raise ValueError('Primitive timeout_s must be in 1..120')
    return project


class PhoneMaa:
    """One bounded handoff, not another scheduler or a background worker."""

    def __init__(self, config, bridge, stop_event=None):
        self.config = config
        self.bridge = bridge
        self.stop_event = stop_event or threading.Event()
        self.safe_to_resume = True
        self.error = ''
        self.run_id = uuid4().hex
        self._clock = time.monotonic
        self._user = None

    def _call(self, method, **kwargs):
        # Activity delivery may be ambiguous on disconnect; never replay it here.
        response = self.bridge._azurpilot_android_call(
            {'method': method, **kwargs}, retry=False)
        if not isinstance(response, dict):
            raise ValueError('Invalid Android bridge response')
        return response

    def _handoff(self, method, **kwargs):
        response = self._call(method, run_id=self.run_id, **kwargs)
        if response.get('run_id') != self.run_id:
            raise ValueError('Android bridge returned a different run_id')
        logger.attr('PhoneMaa', f'{self.run_id} {method} {response.get("stage", "unknown")}')
        return response

    def _shell(self, command, timeout=15):
        response = self._call('shell', cmd=command, timeout=timeout)
        if response.get('ok') is not True or response.get('code') != 0:
            raise RuntimeError('Android shell operation failed')
        return response.get('stdout', '')

    def _force_stop(self, package, timeout=15):
        if not _PACKAGE.fullmatch(package):
            raise ValueError('Invalid force-stop package')
        output = self._shell(
            f'am force-stop --user {self._user} {shlex.quote(package)}'
            f' && dumpsys package {shlex.quote(package)}', timeout)
        user = re.search(rf'^\s*User {self._user}:([^\n]*)', output, re.MULTILINE)
        if not user or not re.search(r'\bstopped=true\b', user[1]):
            raise RuntimeError('Package stopped state was not confirmed')

    def _steps(self, steps):
        for step in steps:
            timeout = step.get('timeout_s', 15)
            package = step['package']
            if step['action'] == 'force_stop':
                self._force_stop(package, timeout)
                continue
            deadline = self._clock() + timeout
            while self._clock() < deadline:
                output = self._shell('dumpsys window displays', min(timeout, 15))
                # Only a positive focused-window observation counts, never an absent package.
                focused = re.findall(r'mCurrentFocus=Window\{[^\n}]*\s([\w.]+)/[^\n}]+}', output)
                if package in focused:
                    break
                if self.stop_event.wait(min(0.5, max(0, deadline - self._clock()))):
                    raise RuntimeError('PhoneMaa interrupted while checking foreground')
            else:
                raise RuntimeError('Foreground confirmation timed out')

    def _wait_terminal(self, timeout_s):
        deadline = self._clock() + timeout_s
        while True:
            status = self._handoff('phone_maa_status')
            if status.get('ok') is not True and status.get('code') != 'launch_unknown':
                raise RuntimeError(status.get('code', 'status_failed'))
            if status.get('stage') == 'terminal':
                return status
            remaining = deadline - self._clock()
            if remaining <= 0:
                raise TimeoutError('Maa terminal broadcast timed out')
            if self.stop_event.wait(min(1, remaining)):
                raise RuntimeError('PhoneMaa interrupted; drain must still be confirmed')

    def run(self):
        """Return AP's True / 'recoverable' / False without changing its counters.

        Cleanup errors never replace the business outcome. safe_to_resume is a
        separate safety gate: the scheduler must stop rather than restart AL
        after an unconfirmed handoff or lost privilege.
        """
        result = False
        released = False
        release_attempted = False
        launch_attempted = False
        maa_drained = False
        restart_needed = False
        project = None
        stage = 'configuration'
        try:
            project = load_project(self.config.PhoneMaa_Registry, self.config.PhoneMaa_Project)
            if (not str(self.config.Emulator_Serial).startswith('azurpilot_android')
                    or self.config.Emulator_ScreenshotMethod != 'azurpilot_android'
                    or self.config.Emulator_ControlMethod != 'azurpilot_android'):
                raise ValueError('PhoneMaa requires the Android virtual-display bridge')
            logger.hr(f'PhoneMaa: {project["display_name"]}')
            stage = 'privilege'
            ping = self._call('ping')
            if ping.get('ok') is not True or ping.get('capabilities', {}).get('phoneMaa') != 1:
                raise RuntimeError('Android bridge lacks PhoneMaa v1 or privilege is unavailable')
            user = self._shell('am get-current-user').strip()
            if not user.isdecimal():
                raise ValueError('Current Android user was not confirmed')
            self._user = int(user)
            stage = 'configuration'
            game = project['game']
            resolved = self._shell(
                f'cmd package resolve-activity --brief --user {self._user} {shlex.quote(game["package"])}')
            components = [line.strip() for line in resolved.splitlines()
                          if line.strip().startswith(game['package'] + '/')]
            if len(components) != 1:
                raise ValueError('Game launch Activity was not resolved')
            actual = components[0].split('/', 1)[1]
            actual = game['package'] + actual if actual.startswith('.') else actual
            expected = game.get('activity', '')
            expected = game['package'] + expected if expected.startswith('.') else expected
            if expected and actual != expected:
                raise ValueError('Game launch Activity differs from registry')
            stage = 'release'
            release_attempted = True
            response = self._handoff('phone_maa_release')
            if (response.get('ok') is not True or response.get('stage') != 'released'
                    or response.get('ap_released') is not True):
                raise RuntimeError(response.get('code', 'release_failed'))
            released = True
            stage = 'switch'
            restart_needed = True
            from module.config.server import to_package
            package = self.config.Emulator_PackageName
            self._force_stop(package if _PACKAGE.fullmatch(package) else to_package(package))
            if project['game']['force_stop_before']:
                self._force_stop(project['game']['package'])
            self._steps(project.get('pre', []))
            stage = 'launch'
            launch_attempted = True
            response = self._handoff('phone_maa_run', host=project['host'],
                                     timeout_s=project['run']['timeout_s'])
            if response.get('ok') is not True and response.get('code') != 'launch_unknown':
                raise RuntimeError(response.get('code', 'launch_failed'))
            stage = 'wait'
            # The host enforces the same execution deadline and drains on timeout.
            # A short grace is exclusively for its teardown/result transport.
            terminal = self._wait_terminal(project['run']['timeout_s'] + 30)
            maa_drained = terminal.get('drained') is True
            result = terminal.get('success') is True
            if not result:
                self.error = terminal.get('error') or 'Maa execution failed'
            if terminal.get('drained') is not True:
                self.safe_to_resume = False
                self.error = self.error or 'Maa native teardown was not confirmed'
        except Exception as exc:
            self.error = f'{stage}: {type(exc).__name__}: {exc}'
            result = 'recoverable' if stage in ('release', 'switch') else False
            if stage == 'privilege':
                self.safe_to_resume = False
            logger.warning(f'PhoneMaa {self.run_id}: {self.error}')
        finally:
            # Never stop another game's process while an unconfirmed Maa controller still owns it.
            if released and (not launch_attempted or maa_drained):
                try:
                    if project['game']['force_stop_after']:
                        self._force_stop(project['game']['package'])
                    self._steps(project.get('post', []))
                except Exception as exc:
                    logger.warning(f'PhoneMaa cleanup failed ({type(exc).__name__}); result unchanged')
            if release_attempted:
                try:
                    restored = self._handoff('phone_maa_restore')
                    self.safe_to_resume = (restored.get('ok') is True
                                           and restored.get('stage') == 'restored')
                except Exception as exc:
                    self.safe_to_resume = False
                    logger.warning(f'PhoneMaa restore failed ({type(exc).__name__}); result unchanged')
                if not self.safe_to_resume:
                    logger.error('PhoneMaa handoff remains held; stop AP until drain/privilege is confirmed')
            try:
                if release_attempted and self.safe_to_resume and restart_needed:
                    if not self.config.task_call('Restart'):
                        raise RuntimeError('Restart request was rejected')
                self.config.task_delay(success=result is True)
            except Exception as exc:
                # A persistence/recovery error must not escape into generic AL device recovery.
                self.safe_to_resume = False
                self.error = self.error or f'Scheduler recovery could not be recorded: {type(exc).__name__}'
                logger.error(self.error)
        return result
