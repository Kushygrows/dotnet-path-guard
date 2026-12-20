"""Session-local .NET SDK opt-out and a read-only Windows PATH tripwire."""
import hashlib
import os
from threading import Lock

FLAG = 'DOTNET_ADD_GLOBAL_TOOLS_TO_PATH'
NOTICE = (
    'PATH Guard: persistent Windows PATH changed or could not be checked. '
    'New terminal and execute_code calls are paused for this plugin instance. '
    'Review the change outside the agent before reloading the plugin. '
    'No settings were restored.'
)


def fingerprint(values):
    """Keep scope, absence and registry type distinct. Never retain raw PATHs."""
    def digest(item):
        if item is None:
            return None
        kind, text = item
        if not isinstance(text, str):
            raise ValueError('Expected a string PATH')
        return kind, hashlib.sha256(text.encode('utf-16le', 'surrogatepass')).digest()
    return tuple(digest(item) for item in values)


def windows_snapshot():
    import winreg

    def read(root, subkey):
        try:
            with winreg.OpenKey(root, subkey, 0, winreg.KEY_QUERY_VALUE) as key:
                raw, kind = winreg.QueryValueEx(key, 'Path')
        except FileNotFoundError:
            # Some installations have no per-user Environment key or Path value.
            return None
        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
            raise ValueError('Unexpected PATH registry type')
        return kind, raw

    return fingerprint((
        read(winreg.HKEY_CURRENT_USER, 'Environment'),
        read(winreg.HKEY_LOCAL_MACHINE,
             r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment'),
    ))


class Tripwire:
    """One baseline per registration, shared by sessions using that instance."""
    def __init__(self, reader):
        self.reader = reader
        self.lock = Lock()
        self.paused = False
        self.baseline = self.sample()

    def sample(self):
        if self.reader is None:
            return None
        try:
            return self.reader()
        except (OSError, ValueError, OverflowError):
            # Do not format exception messages: they may contain system details.
            self.paused = True
            return None

    def tripped(self):
        if self.reader is None:
            return False
        with self.lock:
            if not self.paused and self.sample() != self.baseline:
                self.paused = True
            return self.paused

    def before(self, tool_name, **kwargs):
        if tool_name in ('terminal', 'execute_code') and self.tripped():
            return {'action': 'block', 'message': NOTICE}
        return None

    def terminal_output(self, output, **kwargs):
        if self.tripped():
            return NOTICE + '\n' + output
        return None


def bind(ctx, reader):
    supply = getattr(ctx, 'register_session_env', None)
    if not callable(supply):
        raise RuntimeError('This plugin requires Hermes register_session_env support.')
    # Let Hermes reject duplicate ownership rather than overriding another plugin.
    supply([FLAG], lambda session_id: {FLAG: '0'})
    wire = Tripwire(reader)
    ctx.register_hook('pre_tool_call', wire.before)
    ctx.register_hook('transform_terminal_output', wire.terminal_output)


def register(ctx):
    bind(ctx, windows_snapshot if os.name == 'nt' else None)
