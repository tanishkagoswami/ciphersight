"""Block queries that could single out people when compared with earlier ones."""
import json
import threading
from pathlib import Path

from pipeline.query import MINIMUM_COUNT, cohort

REFUSAL = {"refused": True, "reason": "This result cannot be released to protect privacy"}


class Auditor:
    def __init__(self, population, path="output/audit_history.json"):
        """Remember every released patient group, starting with everyone."""
        self.path = Path(path) if path else None
        self.lock = threading.Lock()  # one check at a time
        self.history = [set(population)]
        if self.path and self.path.exists():
            saved = json.loads(self.path.read_text())
            self.history += [set(group) for group in saved]

    def release(self, ids):
        """Return True and remember the group only if it is safe to release."""
        with self.lock:
            if len(ids) < MINIMUM_COUNT:
                return False
            # ^ gives people who are in one group but not the other
            if any(0 < len(ids ^ old) < MINIMUM_COUNT for old in self.history):
                return False
            if ids not in self.history:
                self.history.append(set(ids))
                self._save()
            return True

    def _save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            saved = [sorted(group) for group in self.history[1:]]
            self.path.write_text(json.dumps(saved))


def answer(data, query, auditor):
    """The only function researcher-facing code should call."""
    ids = cohort(data, query)
    if not auditor.release(ids):
        return REFUSAL
    return {"refused": False, "count": len(ids)}


if __name__ == "__main__":
    everyone = {f"P{i}" for i in range(100)}
    auditor = Auditor(everyone, path=None)
    group = {f"P{i}" for i in range(50)}

    print("50 people:", auditor.release(group))
    print("Same query again:", auditor.release(group))
    print("49 of those people:", auditor.release(group - {"P0"}))
    print("Everyone except 3:", auditor.release(everyone - {"P1", "P2", "P3"}))
    print("Only 5 people:", auditor.release({f"P{i}" for i in range(60, 65)}))