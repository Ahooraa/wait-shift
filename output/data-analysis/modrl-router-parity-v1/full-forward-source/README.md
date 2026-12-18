Exact source snapshots for the unshortened ExCamera zero-head parity run.

The run manifest's source hashes match the two archived files:

- `dfps/modrl_router.py`
- `testbed/diag/modrl_router_parity_excamera.py`

Every other code, configuration, profile, trace-cache and workflow-definition hash in that run's `parity-summary.json` matches the current project file. To reproduce the run, use these two snapshots in an isolated copy of the project and the settings in the recorded runner. Do not copy these older snapshots over the current implementation: the current scorer adds an opt-in exact zero-head shortcut.
