"""Integrity checks for the practice exam datasets in data/simulados."""
from __future__ import annotations

import csv
import importlib.util
import json
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "simulados"
BASE_FIELDS = {
    "id", "part_id", "part_en", "part_pt", "question_en", "question_pt",
    "options_en", "options_pt", "correct", "explanation_en", "explanation_pt", "tags",
}
# exam path -> (question count, extra fields)
EXAMS = {
    "aws/cloud-practitioner": (65, {"is_multiple", "tags_en"}),
    "datadog/fundamentals": (90, set()),
    "datadog/apm": (90, set()),
}


def answer_letters(question: dict) -> list:
    correct = question["correct"]
    return list(correct) if isinstance(correct, list) else [correct]


class TestPracticeExams(unittest.TestCase):

    def _load(self, name: str) -> list:
        return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))

    def test_schema_ids_and_answers(self):
        for name, (count, extra) in EXAMS.items():
            with self.subTest(exam=name):
                questions = self._load(name)
                self.assertEqual(len(questions), count)
                self.assertEqual(sorted(q["id"] for q in questions), list(range(1, count + 1)))
                for q in questions:
                    where = f"{name} #{q['id']}"
                    self.assertEqual(set(q), BASE_FIELDS | extra, where)
                    self.assertEqual(set(q["options_en"]), set(q["options_pt"]), where)
                    letters = answer_letters(q)
                    self.assertTrue(letters, where)
                    for letter in letters:
                        self.assertIn(letter, q["options_en"], where)
                    if "is_multiple" in q:
                        self.assertEqual(q["is_multiple"], len(letters) > 1, where)
                    else:
                        self.assertEqual(len(letters), 1, where)
                    for field in ("question_en", "question_pt", "explanation_en", "explanation_pt"):
                        self.assertTrue(q[field].strip(), f"{where} {field}")

    def test_no_duplicate_questions(self):
        for name in EXAMS:
            with self.subTest(exam=name):
                texts = [q["question_en"].strip().lower() for q in self._load(name)]
                self.assertEqual(len(texts), len(set(texts)))

    def test_flashcards_match_questions(self):
        for name, (count, _) in EXAMS.items():
            with self.subTest(exam=name):
                with (DATA / f"{name}-flashcards.csv").open(encoding="utf-8", newline="") as fh:
                    rows = list(csv.reader(fh))
                self.assertEqual(rows[0], ["Front", "Back", "Tags"])
                self.assertEqual(len(rows) - 1, count)
                self.assertTrue(all(len(r) == 3 for r in rows))

    def test_platform_copies_match_source(self):
        """Each app bundles data/simulados; run `make simulados` after editing it."""
        root = DATA.parent.parent
        spec = importlib.util.spec_from_file_location("sync_simulados", root / "scripts" / "sync_simulados.py")
        sync = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sync)
        self.assertEqual(set(sync.EXAMS.values()), {f"{name}.json" for name in EXAMS})
        for target in sync.TARGETS:
            for exam_id in sync.EXAMS:
                with self.subTest(copy=str((target / exam_id).relative_to(root))):
                    copy = target / f"{exam_id}.json"
                    self.assertTrue(copy.exists(), "missing: run make simulados")
                    self.assertEqual(copy.read_text(encoding="utf-8"), sync.bundled(exam_id),
                                     "out of date: run make simulados")


if __name__ == "__main__":
    unittest.main()
