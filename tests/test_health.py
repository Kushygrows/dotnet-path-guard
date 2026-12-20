"""Synthetic Windows samples; no settings, network or SDK calls."""
import json
import unittest
from test_guard import Context, guard


class Host(Context):
    def __init__(self, mode='protected'):
        super().__init__()
        self.mode = mode
        self.rpc = {}

    def register_rpc(self, name, fn):
        self.rpc[name] = fn

    def get_config(self, key, default=None):
        return self.mode if key == 'mode' else default


class Health(unittest.TestCase):
    def setUp(self):
        self.data = [(2, 'private;beta'), (1, 'gamma')]
        self.ctx = Host()
        guard.bind(self.ctx, lambda: guard.fingerprint(self.data))

    def status(self, ctx=None):
        host = ctx or self.ctx
        self.assertIn('health', host.rpc)
        return host.rpc['health']({}, session_id=None)

    def test_one_baseline_and_sticky_pause(self):
        self.assertEqual(self.status()['state'], 'Healthy')
        self.data[0] = (2, 'Private;beta')
        reading = self.status()
        self.assertEqual(reading['state'], 'Changed')
        self.assertTrue(reading['paused'])
        self.data[0] = (2, 'private;beta')
        self.assertEqual(self.ctx.hooks['pre_tool_call'](tool_name='terminal')['action'], 'block')
        reading = self.status()
        self.assertEqual(reading['state'], 'Paused')
        self.assertTrue(reading['paused'])
        self.assertNotIn('private', json.dumps(reading).lower())

    def test_monitor_only_is_explicit_and_read_only(self):
        ctx = Host('monitor')
        guard.bind(ctx, lambda: guard.fingerprint(self.data))
        self.assertFalse(ctx.hooks)
        self.assertFalse(hasattr(ctx, 'resolve'))
        self.data[0] = None
        reading = self.status(ctx)
        self.assertEqual(reading['mode'], 'monitor')
        self.assertEqual(reading['state'], 'Changed')
        self.assertFalse(reading['paused'])
        self.assertEqual(set(ctx.rpc), {'health'})

    def test_no_remote_toggle_or_silent_downgrade(self):
        ctx = Host('unexpected')
        guard.bind(ctx, lambda: guard.fingerprint(self.data))
        self.assertIn('health', ctx.rpc)
        r = ctx.rpc['health']({'mode': 'monitor', 'reset': True}, session_id='s')
        self.assertEqual(r.get('mode'), 'protected')
        self.assertEqual(ctx.resolve('s'), {guard.FLAG: '0'})

    def test_delta_is_multiset_not_an_index_diff(self):
        self.data[0] = (2, 'beta;new;NEW\\')
        x = self.status()
        self.assertEqual(x['state'], 'Danger')
        row = x['rows'][0]
        self.assertEqual((row['added'], row['removed'], row['duplicates']), (2, 1, 1))
        self.assertEqual(row['baseline'], len('private;beta'))
        self.assertEqual(row['entries'], 3)
        self.assertEqual(row['tools'], 0)
        self.assertNotIn('private', repr(x))
        self.assertNotIn('NEW', repr(x))
        self.assertNotIn('private', repr(self.ctx.rpc['health'].__self__.baseline))

    def test_suspicious_growth_and_distinct_sdk_roots(self):
        for raw in ('beta;' + 'x'*256 + ';private', r'a\.dotnet\tools;b/.dotnet/tools', ''):
            self.data[0] = (2, raw)
            self.assertEqual(self.status()['state'], 'Danger')

    def test_initial_risk_not_a_clean_bill_of_health(self):
        ctx = Host()
        self.data[0] = None
        guard.bind(ctx, lambda: guard.fingerprint(self.data))
        self.assertEqual(self.status(ctx)['state'], 'Healthy')
        self.data[1] = None
        self.assertEqual(self.status(ctx)['state'], 'Danger')
        self.data[1] = (1, 'a;A')
        guard.bind(ctx, lambda: guard.fingerprint(self.data))
        self.assertEqual(self.status(ctx)['state'], 'Danger')
        self.assertFalse(self.status(ctx)['paused'])

    def test_unreadable_is_not_absence_and_never_recaptures(self):
        def fail():
            raise PermissionError('sensitive')
        ctx = Host()
        guard.bind(ctx, fail)
        x = self.status(ctx)
        self.assertEqual(x['state'], 'Unavailable')
        self.assertTrue(x['paused'])
        self.assertNotIn('sensitive', repr(x))
        self.assertEqual(x.get('rows'), [])
        ctx.rpc['health'].__self__.reader = lambda: guard.fingerprint(self.data)
        self.assertEqual(self.status(ctx)['state'], 'Unavailable')

    def test_non_windows_is_not_healthy(self):
        ctx = Host()
        guard.bind(ctx, None)
        x = self.status(ctx)
        self.assertEqual(x['state'], 'Unavailable')
        self.assertFalse(x['paused'])

    def test_history_tracks_transitions_not_polls(self):
        self.assertEqual(self.status().get('history'), [])
        self.data[0] = (2, 'private;beta;new')
        self.ctx.hooks['transform_terminal_output'](output='sensitive')
        self.status()
        record = self.status()['history']
        self.assertEqual(len(record), 1)
        self.assertEqual(record[0]['state'], 'Changed')
        self.assertEqual(record[0]['lengths'], [len('private;beta;new'), len('gamma')])
        for i in range(14):
            self.data[0] = (2, str(i))
            self.status()
        record = self.status()['history']
        self.assertEqual(len(record), 8)
        self.assertEqual(set(record[0]), {'at', 'state', 'lengths'})
        self.assertNotIn('sensitive', repr(record))

    def test_hook_and_rpc_failures_do_not_clear_pause(self):
        self.data[1] = (2, object())
        self.assertTrue(self.status()['paused'])
        self.data[1] = (1, 'gamma')
        reading = self.ctx.rpc['health']({'reset': True}, session_id=None)
        self.assertEqual(reading.get('state'), 'Paused')
        self.assertEqual([e['state'] for e in reading.get('history', [])], ['Paused', 'Unavailable'])

    def test_supported_hosts_expose_explicit_mode_setting(self):
        from pathlib import Path
        manifest = (Path(__file__).resolve().parents[1] / 'plugin.yaml').read_text(encoding='utf8')
        self.assertIn('choices: [protected, monitor]', manifest)
        self.assertIn('default: protected', manifest)

    def test_monitor_refuses_an_invisible_registration(self):
        ctx = Host('monitor')
        ctx.register_rpc = None
        with self.assertRaisesRegex(RuntimeError, 'register_rpc'):
            guard.bind(ctx, None)

    def test_paused_hooks_keep_observing_without_desktop(self):
        pre = self.ctx.hooks['pre_tool_call']
        for text in ('new', 'private;beta', 'newer'):
            self.data[0] = (2, text)
            self.assertEqual(pre(tool_name='terminal')['action'], 'block')
        self.assertEqual([e['state'] for e in self.status()['history']],
                         ['Changed', 'Paused', 'Changed'])

    def test_reader_failure_stays_generic(self):
        for mode in ('protected', 'monitor'):
            for initial in (False, True):
                for error in (RuntimeError, TypeError, PermissionError):
                    broken = initial
                    def read():
                        if broken:
                            raise error('private canary')
                        return guard.fingerprint(self.data)
                    ctx = Host(mode)
                    guard.bind(ctx, read)
                    broken = True
                    x = self.status(ctx)
                    self.assertNotIn('private', repr(x))
                    self.assertEqual(x['state'], 'Unavailable')
                    self.assertEqual(x['paused'], mode == 'protected')
                    if initial:
                        broken = False
                        self.assertEqual(self.status(ctx)['state'], 'Unavailable')

    def test_rpc_accepts_no_params_and_never_takes_a_reset(self):
        self.data[0] = (2, 'change')
        self.assertTrue(self.ctx.rpc['health'](session_id=None, extra='x')['paused'])
        self.assertTrue(self.ctx.rpc['health']({'reset': True})['paused'])
        self.assertNotIn('session_id', self.status())

    def test_empty_segments_and_drive_roots(self):
        self.data[1] = (2, ' "" ; "   " ; ; ')
        row = self.status()['rows'][1]
        self.assertEqual((row['state'], row['entries']), ('Danger', 0))
        self.data[1] = (2, 'X:;X:/;X:/path/;x:\\PATH;\\')
        row = self.status()['rows'][1]
        self.assertEqual((row['entries'], row['duplicates']), (5, 1))
