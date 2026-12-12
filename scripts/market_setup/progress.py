"""The progress file of a market setup script (the --progress option).

The script writes a small JSON as it works: action, market, step, done, total,
current_day, started, finished, exit_code, and when it ends loaded, skipped and
failed (date lists) and a one-line message. Each write goes to a temporary file
that is renamed over the progress file, so a reader always sees a whole file.
Without a path nothing is written.
"""

import json
import os
from pathlib import Path


class Progress:
    def __init__(self, path, action, name, clock):
        """name is the market's name; clock stamps the times (the market's own, or the
        home market's for a market with no source)."""
        self.path = None if path is None else Path(path)
        self.clock = clock
        self.message = None  # the last line the script said
        self.state = {
            "action": action,
            "market": name,
            "step": None,
            "done": 0,
            "total": 0,
            "current_day": None,
            "started": self._now(),
            "finished": None,
            "exit_code": None,
            "loaded": [],
            "skipped": [],
            "failed": [],
            "message": None,
        }
        self._write()

    def _now(self):
        return self.clock.now().replace(microsecond=0, tzinfo=None).isoformat()

    def _write(self):
        if self.path is None:
            return
        partial = self.path.with_name(self.path.name + ".tmp")
        try:
            partial.write_text(json.dumps(self.state), encoding="utf-8")
            os.replace(partial, self.path)
        except OSError:  # progress is only a view; it never stops the work
            pass

    def say(self, text):
        """Print a line and keep it as the message."""
        print(text, flush=True)
        self.message = text

    def step(self, step, done=0, total=0, current_day=None):
        self.state.update(step=step, done=done, total=total, current_day=current_day)
        self._write()

    def advance(self, done, current_day=None):
        self.state.update(done=done, current_day=current_day)
        self._write()

    def finish(self, exit_code, loaded=(), skipped=(), failed=(), message=None):
        self.state.update(
            finished=self._now(),
            exit_code=exit_code,
            loaded=list(loaded),
            skipped=list(skipped),
            failed=list(failed),
            message=message if message is not None else self.message,
            current_day=None,
        )
        self._write()
