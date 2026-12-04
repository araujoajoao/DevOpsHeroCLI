"""Simulados: multiple-choice practice exams (AWS Cloud Practitioner, Datadog).

The question banks live in data/simulados and are copied here by
scripts/sync_simulados.py. The same rules apply on the mobile apps:

* full mode: every question, in file order; quick mode: QUICK_SIZE random questions;
* a question counts as right only when the chosen letters equal the answer key
  (questions with two answers need both);
* PASS_PCT or more passes; only full runs update the best score.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple


def pct(part: int, total: int) -> int:
    """Percentage rounded half up, like Math.round in the Expo app and the SwiftUI app."""
    return int(100 * part / total + 0.5) if total else 0


DATA_DIR = Path(__file__).resolve().parent / "data"
PASS_PCT = 70
QUICK_SIZE = 10


@dataclass(frozen=True)
class ExamInfo:
    id: str
    name: str
    code: str
    icon: str
    color: str


EXAMS: List[ExamInfo] = [
    ExamInfo("aws-cloud-practitioner", "AWS Cloud Practitioner", "CLF-C02", "☁️", "#fbbf24"),
    ExamInfo("datadog-fundamentals", "Datadog Fundamentals", "FUNDAMENTALS", "🐶", "#9e85ff"),
    ExamInfo("datadog-apm", "Datadog APM & Tracing", "APM", "🔭", "#38bdf8"),
]
EXAMS_MAP: Dict[str, ExamInfo] = {e.id: e for e in EXAMS}


@dataclass(frozen=True)
class Question:
    id: int
    part: int
    domain: Dict[str, str]
    text: Dict[str, str]
    options: Dict[str, Dict[str, str]]     # lang -> letter -> text
    answer: Tuple[str, ...]                # sorted letters
    explanation: Dict[str, str]

    @property
    def letters(self) -> List[str]:
        return sorted(self.options["pt"])

    @property
    def needed(self) -> int:
        return len(self.answer)

    def is_right(self, chosen: Sequence[str]) -> bool:
        return tuple(sorted(set(chosen))) == self.answer


def _question(raw: dict) -> Question:
    correct = raw["correct"]
    letters = correct if isinstance(correct, list) else [correct]
    return Question(
        id=int(raw["id"]),
        part=int(raw["part_id"]),
        domain={"pt": raw["part_pt"], "en": raw["part_en"]},
        text={"pt": raw["question_pt"], "en": raw["question_en"]},
        options={"pt": dict(raw["options_pt"]), "en": dict(raw["options_en"])},
        answer=tuple(sorted(letters)),
        explanation={"pt": raw["explanation_pt"], "en": raw["explanation_en"]},
    )


_CACHE: Dict[str, List[Question]] = {}


def load_questions(exam_id: str) -> List[Question]:
    if exam_id not in _CACHE:
        raw = json.loads((DATA_DIR / f"{exam_id}.json").read_text(encoding="utf-8"))
        _CACHE[exam_id] = sorted((_question(q) for q in raw), key=lambda q: q.id)
    return _CACHE[exam_id]


@dataclass
class ExamSession:
    """One run through a simulado. ``answers`` maps question index -> chosen letters."""

    exam: ExamInfo
    questions: List[Question]
    full: bool
    answers: Dict[int, Tuple[str, ...]] = field(default_factory=dict)

    @classmethod
    def start(cls, exam_id: str, full: bool = True, rng: Optional[random.Random] = None) -> "ExamSession":
        questions = list(load_questions(exam_id))
        if not full:
            questions = (rng or random).sample(questions, min(QUICK_SIZE, len(questions)))
        return cls(EXAMS_MAP[exam_id], questions, full)

    @property
    def total(self) -> int:
        return len(self.questions)

    @property
    def correct(self) -> int:
        return sum(1 for i, chosen in self.answers.items() if self.questions[i].is_right(chosen))

    @property
    def score_pct(self) -> int:
        return pct(self.correct, self.total)

    @property
    def passed(self) -> bool:
        return self.score_pct >= PASS_PCT

    def answer(self, index: int, chosen: Sequence[str]) -> bool:
        self.answers[index] = tuple(sorted(set(chosen)))
        return self.questions[index].is_right(chosen)

    def by_domain(self, lang: str = "pt") -> List[Tuple[str, int, int]]:
        """(domain, right, total) for the questions in this run, by domain number."""
        stats: Dict[int, List] = {}
        for i, q in enumerate(self.questions):
            row = stats.setdefault(q.part, [q.domain[lang], 0, 0])
            row[2] += 1
            if i in self.answers and q.is_right(self.answers[i]):
                row[1] += 1
        return [tuple(stats[part]) for part in sorted(stats)]
