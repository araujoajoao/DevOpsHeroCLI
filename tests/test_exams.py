"""Simulado mode: grading rules (shared by CLI, Expo and SwiftUI) and the TUI flow."""
from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path

from devopsherocli.app import DevOpsHeroApp
from devopsherocli.exam_screens import ExamPickerModal, ExamScreen
from devopsherocli.exams import EXAMS, PASS_PCT, QUICK_SIZE, ExamSession, load_questions
from devopsherocli.models import UserProgress


class TestExamEngine(unittest.TestCase):

    def test_every_exam_loads_with_its_answer_key(self):
        sizes = {e.id: len(load_questions(e.id)) for e in EXAMS}
        self.assertEqual(sizes, {"aws-cloud-practitioner": 65, "datadog-fundamentals": 90, "datadog-apm": 90})
        multi = [q for q in load_questions("aws-cloud-practitioner") if q.needed > 1]
        self.assertEqual(len(multi), 8)

    def test_multi_answer_needs_every_letter(self):
        q = next(q for q in load_questions("aws-cloud-practitioner") if q.needed == 2)
        a, b = q.answer
        self.assertTrue(q.is_right([b, a]))
        self.assertFalse(q.is_right([a]))
        wrong = next(letter for letter in q.letters if letter not in q.answer)
        self.assertFalse(q.is_right([a, wrong]))

    def test_full_run_keeps_file_order_and_quick_run_samples(self):
        full = ExamSession.start("datadog-apm", full=True)
        self.assertEqual([q.id for q in full.questions], list(range(1, 91)))
        quick = ExamSession.start("datadog-apm", full=False, rng=random.Random(7))
        self.assertEqual(quick.total, QUICK_SIZE)
        self.assertEqual(len({q.id for q in quick.questions}), QUICK_SIZE)

    def test_score_pass_mark_and_domains(self):
        s = ExamSession.start("datadog-fundamentals", full=False, rng=random.Random(1))
        for i, q in enumerate(s.questions):
            right = i < 7
            s.answer(i, q.answer if right else [next(x for x in q.letters if x not in q.answer)])
        self.assertEqual((s.correct, s.score_pct), (7, 70))
        self.assertTrue(s.passed)
        self.assertEqual(PASS_PCT, 70)
        domains = s.by_domain()
        self.assertEqual(sum(t for _, _, t in domains), QUICK_SIZE)
        self.assertEqual(sum(r for _, r, _ in domains), 7)


class TestExamScreens(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.storage_file = Path(self.tmp_dir.name) / "progress.json"

    async def asyncTearDown(self):
        self.tmp_dir.cleanup()

    def _app(self) -> DevOpsHeroApp:
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.show_start_picker = False
        return app

    async def test_f7_opens_picker_and_enter_starts_full_run(self):
        app = self._app()
        async with app.run_test(size=(140, 42)) as pilot:
            await pilot.pause()
            await pilot.press("f7")
            await pilot.pause()
            self.assertIsInstance(app.screen, ExamPickerModal)
            await pilot.press("enter")
            await pilot.pause()
            self.assertIsInstance(app.screen, ExamScreen)
            self.assertEqual(app.screen.session.exam.id, "aws-cloud-practitioner")
            self.assertTrue(app.screen.session.full)

    async def test_command_and_quick_mode(self):
        app = self._app()
        async with app.run_test(size=(140, 42)) as pilot:
            await pilot.pause()
            await pilot.press(*"simulado", "enter")
            await pilot.pause()
            self.assertIsInstance(app.screen, ExamPickerModal)
            await pilot.press("down", "r")
            await pilot.pause()
            self.assertEqual(app.screen.session.exam.id, "datadog-fundamentals")
            self.assertEqual(app.screen.session.total, QUICK_SIZE)

    async def test_answer_feedback_and_language_toggle(self):
        app = self._app()
        async with app.run_test(size=(140, 42)) as pilot:
            await pilot.pause()
            await pilot.press("f7", "3")
            await pilot.pause()
            screen = app.screen
            q = screen.question
            await pilot.press(q.answer[0].lower())
            await pilot.pause()
            self.assertTrue(screen.answered)
            self.assertEqual(screen.session.correct, 1)
            self.assertIn("Excelente", str(screen.query_one("#exam-feedback").render()))
            await pilot.press("l")
            await pilot.pause()
            self.assertIn(q.text["en"].split()[0], str(screen.query_one("#exam-question").render()))
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(screen.index, 1)
            self.assertFalse(screen.answered)

    async def test_two_answer_question_waits_for_both_letters(self):
        app = self._app()
        async with app.run_test(size=(140, 42)) as pilot:
            await pilot.pause()
            await pilot.press("f7", "1")
            await pilot.pause()
            screen = app.screen
            screen.index = next(i for i, q in enumerate(screen.session.questions) if q.needed == 2)
            screen.show_question()
            first, second = screen.question.answer
            await pilot.press(first.lower())
            await pilot.pause()
            self.assertFalse(screen.answered)
            await pilot.press(first.lower())   # toggles it off again
            await pilot.press(first.lower(), second.lower())
            await pilot.pause()
            self.assertTrue(screen.answered)
            self.assertEqual(screen.session.correct, 1)

    async def test_finishing_full_run_saves_best_score_and_esc_returns(self):
        app = self._app()
        async with app.run_test(size=(140, 42)) as pilot:
            await pilot.pause()
            await pilot.press("f7", "2")
            await pilot.pause()
            screen = app.screen
            for _ in range(screen.session.total):
                for letter in screen.question.answer:
                    screen.choose(letter)
                screen.action_next()
            await pilot.pause()
            self.assertTrue(screen.finished)
            self.assertEqual(app.progress.exam_best["datadog-fundamentals"], 100)
            self.assertEqual(UserProgress(storage_path=self.storage_file).exam_best["datadog-fundamentals"], 100)
            await pilot.press("escape")
            await pilot.pause()
            self.assertNotIsInstance(app.screen, (ExamScreen, ExamPickerModal))

    async def test_quick_run_does_not_touch_best_score(self):
        app = self._app()
        async with app.run_test(size=(140, 42)) as pilot:
            await pilot.pause()
            await pilot.press("f7", "r")
            await pilot.pause()
            screen = app.screen
            for _ in range(screen.session.total):
                for letter in screen.question.answer:
                    screen.choose(letter)
                screen.action_next()
            await pilot.pause()
            self.assertTrue(screen.finished)
            self.assertEqual(app.progress.exam_best, {})


if __name__ == "__main__":
    unittest.main()
