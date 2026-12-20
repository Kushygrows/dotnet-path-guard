"""Offline regression tests. No registry, shell, network, or real SDK needed."""
import importlib.util
import os
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('guard', Path(__file__).resolve().parents[1] / '__init__.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


class Context:
    def __init__(self):
        self.hooks = {}

    def register_session_env(self, names, resolver):
        self.names, self.resolve = names, resolver

    def register_hook(self, name, callback):
        self.hooks[name] = callback


class Tests(unittest.TestCase):
    def setUp(self):
        self.values = [(2, 'alpha;beta'), (1, 'gamma')]
        self.ctx = Context()
        guard.bind(self.ctx, lambda: guard.fingerprint(self.values))
        self.pre = self.ctx.hooks['pre_tool_call']
        self.post = self.ctx.hooks['transform_terminal_output']

    def test_environment_is_scoped_and_fresh(self):
        flag = 'DOTNET_ADD_GLOBAL_TOOLS_TO_PATH'
        before = dict(os.environ)
        ctx = Context()
        guard.bind(ctx, None)
        self.assertEqual(list(ctx.names), [flag])
        first = ctx.resolve('one')
        self.assertEqual(first, {flag: '0'})
        first.clear()
        self.assertEqual(ctx.resolve('two'), {flag: '0'})
        self.assertEqual(before, dict(os.environ))
        self.assertIsNone(ctx.hooks['pre_tool_call'](tool_name='terminal', args={}))
        self.assertIsNone(ctx.hooks['transform_terminal_output'](output='ok'))

    def test_text_is_not_a_command_policy(self):
        doc = 'DOTNET_ADD_GLOBAL_TOOLS_TO_PATH' + '=0. End of sentence.'
        self.assertIsNone(self.pre(tool_name='terminal', args={'command': doc}))
        self.assertIsNone(self.pre(tool_name='execute_code', args={'code': doc}))
        self.assertIsNone(self.post(output=doc, command='unread', returncode=0))

    def test_equal_length_change_and_latch(self):
        self.values[0] = (2, 'Alpha;beta')
        reply = self.pre(tool_name='terminal', args={})
        self.assertEqual(reply['action'], 'block')
        self.assertNotIn('Alpha', str(reply))
        self.values[0] = (2, 'alpha;beta')
        self.assertEqual(self.pre(tool_name='execute_code', args={}), reply)
        self.assertIsNone(self.pre(tool_name='read_file', args={}))

    def test_machine_type_change_and_preserved_output(self):
        self.values[1] = (2, 'gamma')
        value = self.post(output='normal output', returncode=0, env_type='local')
        self.assertIn('PATH', value)
        self.assertTrue(value.endswith('normal output'))
        self.assertNotIn('gamma', value)
        self.assertEqual(self.pre(tool_name='terminal', args={})['action'], 'block')

    def test_missing_empty_and_scope_are_distinct(self):
        a = guard.fingerprint([None, (1, '')])
        self.assertNotEqual(a, guard.fingerprint([(1, ''), None]))
        self.assertNotEqual(a, guard.fingerprint([(1, ''), (1, '')]))
        self.assertNotIn('alpha', repr(guard.fingerprint(self.values)))

    def test_unreadable_initial_state(self):
        def bad():
            raise PermissionError('sensitive text')
        ctx = Context()
        guard.bind(ctx, bad)
        answer = ctx.hooks['pre_tool_call'](tool_name='terminal', args={})
        self.assertEqual(answer['action'], 'block')
        self.assertNotIn('sensitive', str(answer))

    def test_unreadable_after_load(self):
        self.values[0] = (1, object())
        self.assertEqual(self.pre(tool_name='terminal', args={})['action'], 'block')

    def test_new_registration_does_not_share_latch(self):
        self.values[0] = None
        self.assertEqual(self.pre(tool_name='terminal', args={})['action'], 'block')
        clean = Context()
        guard.bind(clean, lambda: guard.fingerprint(self.values))
        self.assertIsNone(clean.hooks['pre_tool_call'](tool_name='terminal', args={}))

    def test_unsupported_runtime_fails_explicitly(self):
        with self.assertRaisesRegex(RuntimeError, 'register_session_env'):
            guard.register(object())

    def test_registration_conflict_is_not_hidden(self):
        class Conflict(Context):
            def register_session_env(self, names, resolver):
                raise ValueError('name already owned')
        ctx = Conflict()
        with self.assertRaises(ValueError):
            guard.bind(ctx, None)
        self.assertFalse(ctx.hooks)


if __name__ == '__main__':
    unittest.main()
