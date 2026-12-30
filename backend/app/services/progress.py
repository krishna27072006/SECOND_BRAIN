"""Small persisted stage snapshots for the existing single-process worker."""

from time import perf_counter, time

from ..models import Document


class Progress:
    def __init__(self, sessions, key):
        self.sessions = sessions
        self.key = key
        self.started_at = time()
        self.start = self.changed = perf_counter()
        self.stage = None
        self.timings = {}

    def snapshot(self, stage, processed=0, total=None):
        now = perf_counter()
        if stage != self.stage:
            if self.stage:
                self.timings[self.stage] = round(now - self.changed, 3)
            self.changed = now
            self.stage = stage
        return {
            "stage": stage,
            "started_at": self.started_at,
            "elapsed": round(now - self.start, 3),
            "processed": processed,
            "total": total,
            "timings": self.timings.copy(),
        }

    def __call__(self, stage, processed=0, total=None):
        snapshot = self.snapshot(stage, processed, total)
        with self.sessions.begin() as db:
            doc = db.get(Document, self.key, with_for_update=True)
            if not doc or doc.status != "processing":
                raise RuntimeError("Job ended")
            doc.source_info = {**(doc.source_info or {}), "progress": snapshot}
