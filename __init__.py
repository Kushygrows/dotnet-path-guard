"""Session-local .NET SDK opt-out and a read-only Windows PATH tripwire."""
import hashlib
import os
import time
from collections import Counter, namedtuple
from threading import Lock

FLAG = 'DOTNET_ADD_GLOBAL_TOOLS_TO_PATH'
NOTICE = (
    'PATH Guard: persistent Windows PATH changed or could not be checked. '
    'New terminal and execute_code calls are paused for this plugin instance. '
    'Review the change outside the agent before reloading the plugin. '
    'No settings were restored.'
)


Sample = namedtuple('Sample', 'kind exact length entries tools')


def _digest(text):
    return hashlib.sha256(text.encode('utf-16le', 'surrogatepass')).digest()


def fingerprint(values):
    """Keep registry type, absence and exact text distinct; discard all names."""
    def measure(item):
        if item is None:
            return Sample(None, None, 0, Counter(), 0)
        kind, text = item
        if kind not in (1, 2) or not isinstance(text, str):
            raise ValueError('Expected a string PATH')
        parts = []
        for part in text.split(';'):
            path = part.strip().strip('"').strip().replace('/', '\\').casefold()
            if not path:
                continue
            base = path.rstrip('\\')
            # Rooted paths are not relative to the drive's current directory.
            if path != base and (not base or (len(base) == 2 and base.endswith(':'))):
                base += '\\'
            parts.append(base)
        tools = sum(p.endswith(r'\.dotnet\tools') for p in parts)
        return Sample(kind, _digest(text), len(text), Counter(map(_digest, parts)), tools)
    user, machine = values
    return measure(user), measure(machine)


def compare(before, after, machine):
    count = sum(after.entries.values())
    duplicates = count - len(after.entries)
    risk = (bool(duplicates) or after.length >= before.length + 256 or
            after.tools > max(1, before.tools) or (not count and (machine or after.kind is not None)))
    state = 'Danger' if risk else 'Changed' if before != after else 'Healthy'
    return dict(state=state, present=after.kind is not None, changed=before != after,
                length=after.length, baseline=before.length, entries=count, tools=after.tools,
                duplicates=duplicates, added=sum((after.entries - before.entries).values()),
                removed=sum((before.entries - after.entries).values()))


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
    def __init__(self, reader, monitor=False):
        self.monitor = monitor
        self.reader = reader
        self.lock = Lock()
        self.paused = False
        self.baseline = self.sample()
        self.previous = self.baseline
        self.history = []

    def sample(self):
        if self.reader is None:
            return None
        try:
            return self.reader()
        except Exception:  # Only the registry reader; never hide hook or setup errors.
            # Do not format exception messages: they may contain system details.
            self.paused = not self.monitor
            return None

    def observe(self):
        # The UI and the hooks sample the same registration under its lock.
        current = self.sample()
        changed = current is None or self.baseline is None or current != self.baseline
        if changed and not self.monitor and self.reader is not None:
            self.paused = True
        rows = []
        state = 'Unavailable'
        if current is not None and self.baseline is not None:
            rows = [compare(b, a, i == 1) for i, (b, a) in enumerate(zip(self.baseline, current))]
            if any(row['state'] == 'Danger' for row in rows):
                state = 'Danger'
            elif changed:
                state = 'Changed'
            else:
                state = 'Paused' if self.paused else 'Healthy'
        now = int(time.time() * 1000)
        if current != self.previous:
            self.previous = current
            self.history.insert(0, dict(at=now, state=state, lengths=[r['length'] for r in rows]))
            self.history = self.history[:8]
        return dict(state=state, paused=self.paused, checked=now, history=list(self.history),
                    rows=rows, mode='monitor' if self.monitor else 'protected')

    def health(self, params=None, **kwargs):
        with self.lock:
            return self.observe()

    def tripped(self):
        with self.lock:
            if self.reader is not None:
                self.observe()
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
    monitor = (callable(getattr(ctx, 'get_config', None)) and
               ctx.get_config('mode', 'protected') == 'monitor')
    if not monitor:
        if not callable(getattr(ctx, 'register_session_env', None)):
            raise RuntimeError('This plugin requires Hermes register_session_env support.')
        # Preserve conflict detection: never replace another plugin's flag.
        ctx.register_session_env([FLAG], lambda session_id: {FLAG: '0'})
    wire = Tripwire(reader, monitor)
    if not monitor:
        ctx.register_hook('pre_tool_call', wire.before)
        ctx.register_hook('transform_terminal_output', wire.terminal_output)
    if callable(getattr(ctx, 'register_rpc', None)):
        ctx.register_rpc('health', wire.health)
    elif monitor:
        raise RuntimeError('Monitor mode requires Hermes register_rpc support.')


def register(ctx):
    bind(ctx, windows_snapshot if os.name == 'nt' else None)
