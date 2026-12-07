# Synthetic Task Tracker

A small, dependency-free Python project. All task data is synthetic.

## Files

- `cli.py` - command-line parsing and output.
- `formatting.py` - the display line for one task.
- `service.py` - the public task-listing service.
- `store.py` - in-memory task records.
- `models.py` - a small record type for task data.
- `sample_data.py` - display labels for priorities.
- `notes.md` - short fixture notes.

## Usage

From this directory:

```text
python cli.py
```

The command prints one line per task in stored order:

```text
[medium] 1: Draft project plan
[high] 2: Fix login bug
[low] 3: Update documentation
[high] 4: Review pull request
[low] 5: Archive old notes
[medium] 6: Prepare demo
```

The project has no third-party dependencies. It is intentionally a small,
single-entry-point fixture.
