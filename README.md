![.NET PATH Guard — community plugin for Hermes Agent](assets/dotnet-path-guard.png)

# .NET PATH Guard

Keep repeated .NET SDK first runs from filling PATH with per-workspace tool directories in Hermes local terminals.

**Community plugin · Hermes Agent 1.0.7+ · no dependencies · no setup secrets**

## PATH Health in 1.1

**Before you enable it:** Review User and System PATH in Windows Environment Variables. The guard compares against what it sees at load, not a known-good copy. It does not protect a separate Windows installer or tell you whether to approve one. If a guard already owns the SDK setting, do not install a second provider alongside it.

One package contains the guard and the optional Desktop view. In a local Windows profile, enable the package in **Capabilities → Plugins**, open **PATH Health** from the sidebar (shield), or find **Open PATH Health** in the command palette. If you only use the CLI, the guard works without the view. The view requires the plugin RPC API and the active local gateway profile. It does not inspect remote machines or query a second copy of the plugin. If your selected chat uses another profile, switch to its own local gateway before relying on a result.

**Check now** samples the two registry values. The view also requests a reading every 30 seconds while open and active. The view stops waiting after five seconds; this does not cancel a pending gateway request. Readings expire within a minute. In-app notices report new warning states and pauses while the view is mounted. No background service or AI call is involved. The eight most recent observed changes are kept newest first in memory. Times are when the change was observed, not proof of when or by whom it was made. A reload forgets history and takes a new baseline; review both PATHs **before** enabling or reloading. There is no reset or repair button.

| State | Meaning |
|---|---|
| Healthy | Both values match this registration with no heuristic warning. Not verification of preexisting entries. |
| Changed | A value, type, presence, order or exact spelling changed. Legitimate installers can do this. |
| Danger | Duplicates, an empty value, missing machine PATH, growth of at least 256 characters, or an increase in the .NET tools path count to more than one. A warning can exist at load without a pause. |
| Paused | Values match again but a previous change or failed check still blocks new covered calls. |
| Unavailable | No reliable Windows reading. Check the connection, profile and permissions. This is not a pass or proof of a pause. |

The two cards show lengths and entry counts. Added and removed counts include repeated entries, not names. Comparison for counts ignores case, surrounding quotes, non-root trailing separators and slash direction, skips empty segments and does not expand variables. The tripwire itself always compares the exact values. An absent user PATH is allowed. The displayed pause is for this plugin instance, not for other processes or isolated workers.

## Choose a mode

Use `hermes plugins config dotnet-path-guard` in an interactive terminal to choose `mode`. Review PATH first and reload the plugin after a change. No setting is needed for the default.

- **protected** (default): supplies the SDK flag and installs the two hooks below. Both a dashboard sample and an authorized gateway health request can trip the same pause. The hooks continue sampling even while paused. Closing the view does not clear it.
- **monitor**: only the health RPC and view; no SDK setting, blocking hooks or background sampling. Nothing pauses based on this plugin. A different provider may independently set the same environment variable. This is not a second plugin. Only the exact value `monitor` selects this mode.

## What protected mode does

When a Hermes session starts a supported local terminal process, the plugin supplies `DOTNET_ADD_GLOBAL_TOOLS_TO_PATH` with the value `0`. The SDK can still build, test and discover tools. This setting opts out of SDK first-use changes to the global tools search path. It does not disable the SDK or remove existing entries. A newly installed global tool may need an explicit executable path; a project-local tool manifest is another option.

On Windows, the plugin also compares the user and machine PATH values before `terminal` and `execute_code` calls and when Hermes transforms terminal output. A change or a read failure pauses new calls to those two tools in the affected plugin instance. Where a terminal output hook runs, a generic notice precedes the original output. Other tools remain available for investigation. The plugin does not scan command text or reject prose about environment variables.

On Linux and macOS, it supplies the SDK setting on supported local terminals. There is no Windows registry monitor or shell profile watcher on those platforms.

## Install from reviewed source

1. Inspect the source and run `hermes plugins validate ./dotnet-path-guard` from the directory containing the extracted folder.
2. Put that folder in the **active Hermes profile's** `plugins` directory. The result must be `plugins/dotnet-path-guard/plugin.yaml` with `__init__.py` alongside it. Do not overwrite an existing plugin. Do not install into the core application tree.
3. Run `hermes plugins enable dotnet-path-guard --no-allow-tool-override` and check `hermes plugins show dotnet-path-guard`. If the current runtime does not reload plugins, open a fresh Hermes runtime before verifying.
4. In **protected mode**, in a **Hermes local terminal tool call**, not an independent operating system shell, run the check below. Use the Python interpreter available in that terminal.

```sh
python -c "import os; print(os.getenv('DOTNET_ADD_GLOBAL_TOOLS_TO_PATH'))"
```

Expected: `0`. A missing value means the route is not verified. Do not rely on it for an SDK first run. Verify each profile separately. Only one plugin may own this session variable. If another owner exists, choose one provider; do not disable existing safeguards just to run a test.

To turn it off, run `hermes plugins disable dotnet-path-guard` outside a paused agent and check status. Already-running children keep their environment. No system PATH rollback is involved.

## If a warning appears

Stop the affected work. In a trusted session outside the agent, review recent installers and differences against your own trusted PATH record. Never paste an entire environment into a public issue. Resolve unexplained changes or access problems before reloading the plugin. A reload accepts the then-current values as a new baseline; it is not a repair. A legitimate change can also trigger the warning.

## Privacy and boundaries

- No telemetry, third-party requests, credentials, subprocess launches, startup entries, plugin-owned files, scheduled jobs or automatic updates. The Desktop view uses the existing Hermes gateway. Hermes stores your own plugin settings. The plugin registers no model tools and never writes to the registry, startup files or parent environment.
- Windows reads only the two persistent Path values via read-only registry handles. The baseline and most recent sample store only types, presence, counts and digests in memory, not raw values. The gateway RPC `plugin.dotnet-path-guard.health` ignores its input and returns only status, mode, pause state, aggregate counts and timestamps to authorized clients. Clients with gateway session control may trigger a check even with the view closed. It cannot change the mode or clear a pause. The plugin does not retain session identifiers or log PATH values, fingerprints, command text or output. Hermes itself handles normal tool results. Any original terminal output is passed through, not redacted by this plugin.
- The baseline belongs to the plugin instance, not each chat. Sessions sharing it share a pause. This is point-in-time detection, not an operating-system policy. It cannot detect changes made before loading or changes reverted between checks. It cannot stop a running background job, attribute a change, undo it or guarantee delivery of an alert through other output filters.
- Requires the public `register_session_env` API, session context and a supporting local backend. Remote backends, independent shells, raw execution kernels, detached jobs, other profiles and scripts that explicitly replace or override the environment are not guaranteed coverage. Check the actual final process. Never rely on this plugin as a security sandbox or a substitute for reviewing persistent environment edits.

## Development

From the source root run `python -B -m unittest discover -s tests -v`, `node --test tests/desktop.test.cjs` (modern Node, tests only), and `hermes plugins validate .`. The Desktop tests use a simulated renderer and gateway. Tests use synthetic inputs; no SDK first run, real registry modification or external service is required. The Python runtime uses the standard library and public Hermes plugin registrations. The view imports only the Hermes desktop SDK and its React runtime.

[Microsoft .NET environment variables](https://learn.microsoft.com/dotnet/core/tools/dotnet-environment-variables) · [Hermes plugins](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins)

Independent community software. Not an official Microsoft or Nous Research product. MIT licensed.
