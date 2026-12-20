# .NET PATH Guard

Keep repeated .NET SDK first runs from filling PATH with per-workspace tool directories in Hermes local terminals.

**Community plugin · Hermes Agent 1.0.7+ · no dependencies · no setup secrets**

## What it does

When a Hermes session starts a supported local terminal process, the plugin supplies `DOTNET_ADD_GLOBAL_TOOLS_TO_PATH` with the value `0`. The SDK can still build, test and discover tools. This setting opts out of SDK first-use changes to the global tools search path. It does not disable the SDK or remove existing entries. A newly installed global tool may need an explicit executable path; a project-local tool manifest is another option.

On Windows, the plugin also compares the user and machine PATH values before `terminal` and `execute_code` calls and when Hermes transforms terminal output. A change or a read failure pauses new calls to those two tools in the affected plugin instance. Where a terminal output hook runs, a generic notice precedes the original output. Other tools remain available for investigation. The plugin does not scan command text or reject prose about environment variables.

On Linux and macOS, it supplies the SDK setting on supported local terminals. There is no Windows registry monitor or shell profile watcher on those platforms.

## Install from reviewed source

1. Inspect the source and run `hermes plugins validate ./dotnet-path-guard` from the directory containing the extracted folder.
2. Put that folder in the **active Hermes profile's** `plugins` directory. The result must be `plugins/dotnet-path-guard/plugin.yaml` with `__init__.py` alongside it. Do not overwrite an existing plugin. Do not install into the core application tree.
3. Run `hermes plugins enable dotnet-path-guard --no-allow-tool-override` and check `hermes plugins show dotnet-path-guard`. If the current runtime does not reload plugins, open a fresh Hermes runtime before verifying.
4. In a **Hermes local terminal tool call**, not an independent operating system shell, run the check below. Use the Python interpreter available in that terminal.

```sh
python -c "import os; print(os.getenv('DOTNET_ADD_GLOBAL_TOOLS_TO_PATH'))"
```

Expected: `0`. A missing value means the route is not verified. Do not rely on it for an SDK first run. Verify each profile separately. Only one plugin may own this session variable. If another owner exists, choose one provider; do not disable existing safeguards just to run a test.

To turn it off, run `hermes plugins disable dotnet-path-guard` outside a paused agent and check status. Already-running children keep their environment. No system PATH rollback is involved.

## If a warning appears

Stop the affected work. In a trusted session outside the agent, review recent installers and differences against your own trusted PATH record. Never paste an entire environment into a public issue. Resolve unexplained changes or access problems before reloading the plugin. A reload accepts the then-current values as a new baseline; it is not a repair. A legitimate change can also trigger the warning.

## Privacy and boundaries

- No telemetry, network requests, credentials, subprocess launches, startup entries, disk state, scheduled work or automatic updates. The plugin registers no model tools and never writes to the registry, startup files or parent environment.
- Windows reads only the two persistent Path values via read-only registry handles. The baseline contains types, presence and digests in memory, not raw values. The plugin does not retain session identifiers or log PATH values, fingerprints, command text or output. Hermes itself handles normal tool results. Any original terminal output is passed through, not redacted by this plugin.
- The baseline belongs to the plugin instance, not each chat. Sessions sharing it share a pause. This is point-in-time detection, not an operating-system policy. It cannot detect changes made before loading or changes reverted between checks. It cannot stop a running background job, attribute a change, undo it or guarantee delivery of an alert through other output filters.
- Requires the public `register_session_env` API, session context and a supporting local backend. Remote backends, independent shells, raw execution kernels, detached jobs, other profiles and scripts that explicitly replace or override the environment are not guaranteed coverage. Check the actual final process. Never rely on this plugin as a security sandbox or a substitute for reviewing persistent environment edits.

## Development

From the source root run `python -B -m unittest discover -s tests -v` and `hermes plugins validate .`. Tests use synthetic inputs; no SDK first run, real registry modification or external service is required. The runtime uses only Python standard-library modules and public Hermes plugin registrations.

[Microsoft .NET environment variables](https://learn.microsoft.com/dotnet/core/tools/dotnet-environment-variables) · [Hermes plugins](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins)

Independent community software. Not an official Microsoft or Nous Research product. MIT licensed.
