# Spheria

AI desktop operating system with multi-agent orchestration and persistent memory

Built by [Naadir](https://github.com/Naadir-Dev-Portfolio)

## Overview

Spheria is an intelligent desktop OS layer that coordinates multiple AI agents to handle diverse tasks—from scheduling and fitness tracking to food logging and email intelligence. Each agent operates autonomously with its own tools and knowledge base, orchestrated through a central control layer with persistent memory.

## Features

- Multi-agent orchestration framework for task automation
- Persistent memory and state management across agent interactions
- Tool calling and dynamic integration with external APIs
- Desktop overlay widgets (PyQt6) for system monitoring
- Specialized agents for finance, food tracking, scheduling, and more

## Tech Stack

Python · PyQt6 · Multi-Agent AI · JSON state management

## Setup

```
pip install -r requirements.txt
python main.py
```

## Notes

Hardcoded paths have been replaced with `[LOCAL_PATH]` placeholders. Update credential paths in agent auth modules to match your system configuration.
