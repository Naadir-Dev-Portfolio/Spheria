# FitnessSyncer Agent

Manual trigger for FitnessSyncer refresh flow:
1. List cloud sources and refresh each one.
2. After that, list destination tasks and execute each one.

This is intentionally non-AI and deterministic.

## One-time setup

```bash
python agents/fitnesssyncer_agent/setup/auth.py
```

This stores tokens in:

`<ESO_CREDS_DIR>/fitnesssyncer.json`

(`ESO_CREDS_DIR` comes from `config.json` or environment variable.)

## Run

```bash
# Live run (default)
python agents/fitnesssyncer_agent/agent.py

# Preview targets without triggering API actions
python agents/fitnesssyncer_agent/agent.py --dry-run
```

## Optional flags

```bash
# Include disabled sources/destinations too
python agents/fitnesssyncer_agent/agent.py --include-disabled

# Slow down between requests if needed
python agents/fitnesssyncer_agent/agent.py --pause-seconds 0.5
```
