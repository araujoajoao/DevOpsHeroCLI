"""Simulado mode for the TUI: exam picker (F7 / `simulado`) and the question screen.

Keyboard-first, like the rest of the console (AGENTS.md §9):
  picker   ↑/↓ move · Enter full run · R quick run (10) · 1-3 shortcut · Esc close
  question ↑/↓ + Enter or A-E choose · Enter/→ next · L PT/EN · Esc leave
  result   R retake · Esc back to the console
"""
from __future__ import annotations

from typing import Optional, Set

from rich.markup import escape
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import Label, OptionList, ProgressBar, Static
from textual.widgets.option_list import Option

from devopsherocli.exams import EXAMS, EXAMS_MAP, PASS_PCT, QUICK_SIZE, ExamSession, load_questions, pct
from devopsherocli.models import UserProgress

LETTERS = "abcde"


class ExamPickerModal(ModalScreen):
    """List of simulados. Dismisses with ``(exam_id, full)`` or ``None``."""

    BINDINGS = [
        Binding("escape", "close", "Fechar", show=False),
        Binding("r", "quick", "Treino rápido", show=False),
    ] + [Binding(str(n), f"pick_number({n})", show=False) for n in range(1, len(EXAMS) + 1)]

    def __init__(self, progress: UserProgress):
        super().__init__()
        self.progress = progress

    def _option_for(self, num: int, exam) -> Option:
        questions = load_questions(exam.id)
        domains = len({q.part for q in questions})
        best = self.progress.exam_best.get(exam.id)
        if best is None:
            status = "[#94a3b8]○ não iniciado[/]"
        elif best >= PASS_PCT:
            status = f"[bold #10b981]✓ melhor {best}%[/]"
        else:
            status = f"[bold #fbbf24]▶ melhor {best}%[/]"
        prompt = (
            f" [bold #fbbf24]{num}[/]  {exam.icon} [bold white]{escape(exam.name)}[/]   [{exam.color}]{exam.code}[/]   {status}"
            f"\n     [#64748b]{len(questions)} questões · {domains} domínios · aprovação com {PASS_PCT}%[/]"
        )
        return Option(prompt, id=exam.id)

    def compose(self) -> ComposeResult:
        with Vertical(id="exams-dialog"):
            yield Label("📝 Simulados", classes="track-modal-header")
            yield Static(
                "Questões de múltipla escolha com gabarito comentado, em português ou inglês. "
                "O simulado completo segue a ordem do banco; o treino rápido sorteia "
                f"{QUICK_SIZE} questões.",
                classes="track-modal-sub",
            )
            yield OptionList(*[self._option_for(i + 1, e) for i, e in enumerate(EXAMS)], id="exams-list")
            yield Static(
                "[bold #fbbf24]↑/↓[/] mover   [bold #fbbf24]Enter[/] simulado completo   "
                f"[bold #fbbf24]R[/] treino rápido ({QUICK_SIZE})   [bold #fbbf24]1-{len(EXAMS)}[/] atalho   "
                "[bold #fbbf24]Esc[/] fechar   [#64748b](reabra com[/] [bold #fbbf24]F7[/] "
                "[#64748b]ou o comando[/] [bold #fbbf24]simulado[/][#64748b])[/]",
                id="exams-modal-help",
            )

    def on_mount(self) -> None:
        opts = self.query_one("#exams-list", OptionList)
        opts.highlighted = 0
        opts.focus()

    @on(OptionList.OptionSelected, "#exams-list")
    def on_exam_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        if event.option.id:
            self.dismiss((event.option.id, True))

    def action_quick(self) -> None:
        opts = self.query_one("#exams-list", OptionList)
        if opts.highlighted is not None:
            self.dismiss((EXAMS[opts.highlighted].id, False))

    def action_pick_number(self, number: int) -> None:
        if 1 <= number <= len(EXAMS):
            self.dismiss((EXAMS[number - 1].id, True))

    def action_close(self) -> None:
        self.dismiss(None)


class ExamScreen(Screen):
    """One simulado run: a question at a time, feedback with explanation, then the result."""

    BINDINGS = [
        Binding("escape", "leave", "Sair", show=False),
        Binding("l", "toggle_lang", "PT/EN", show=False),
        Binding("right", "next", "Próxima", show=False),
        Binding("r", "retake", "Refazer", show=False),
    ] + [Binding(ch, f"choose('{ch.upper()}')", show=False) for ch in LETTERS]

    def __init__(self, progress: UserProgress, exam_id: str, full: bool = True):
        super().__init__()
        self.progress = progress
        self.session = ExamSession.start(exam_id, full)
        self.index = 0
        self.lang = "pt"
        self.chosen: Set[str] = set()
        self.finished = False

    # ---------- layout ----------
    def compose(self) -> ComposeResult:
        exam = self.session.exam
        with Vertical(id="exam-root"):
            with Horizontal(id="exam-header"):
                yield Label(f"📝 [bold white]{escape(exam.name)}[/]  [{exam.color}]{exam.code}[/]", id="exam-title")
                yield Static("", classes="exam-spacer")
                yield Label("COMPLETO" if self.session.full else f"RÁPIDO · {QUICK_SIZE}", id="exam-mode", classes="exam-pill")
                yield Label("", id="exam-lang", classes="exam-pill")
            with Horizontal(id="exam-progress-row"):
                yield Label("", id="exam-counter")
                yield ProgressBar(total=self.session.total, show_eta=False, show_percentage=False, id="exam-progress")
                yield Label("", id="exam-score")
            with VerticalScroll(id="exam-body"):
                yield Label("", id="exam-domain")
                yield Static("", id="exam-question")
                yield Label("", id="exam-need")
                yield OptionList(id="exam-options")
                yield Static("", id="exam-feedback")
            with VerticalScroll(id="exam-result"):
                yield Static("", id="exam-result-body")
            yield Static("", id="exam-help")

    def on_mount(self) -> None:
        self.query_one("#exam-result").display = False
        self.show_question()

    # ---------- helpers ----------
    @property
    def question(self):
        return self.session.questions[self.index]

    @property
    def answered(self) -> bool:
        return self.index in self.session.answers

    def _option_prompt(self, letter: str) -> str:
        q = self.question
        text = escape(q.options[self.lang][letter])
        multi = q.needed > 1
        if not self.answered:
            picked = letter in self.chosen
            mark = ("☑" if picked else "☐") if multi else ("◉" if picked else "○")
            color = "#9e85ff" if picked else "#64748b"
            return f" [{color}]{mark}[/]  [bold #fbbf24]{letter}[/]  [#e2e8f0]{text}[/]"
        chosen = self.session.answers[self.index]
        if letter in q.answer:
            return f" [bold #00df89]✓[/]  [bold #00df89]{letter}[/]  [#e2e8f0]{text}[/]"
        if letter in chosen:
            return f" [bold #fb7185]✕[/]  [bold #fb7185]{letter}[/]  [#94a3b8]{text}[/]"
        return f"    [#64748b]{letter}  {text}[/]"

    def _refresh_options(self, keep_highlight: bool = True) -> None:
        opts = self.query_one("#exam-options", OptionList)
        highlighted = opts.highlighted if keep_highlight else 0
        opts.clear_options()
        opts.add_options([Option(self._option_prompt(letter), id=letter) for letter in self.question.letters])
        opts.highlighted = highlighted if highlighted is not None else 0

    def _refresh_header(self) -> None:
        s = self.session
        self.query_one("#exam-lang", Label).update("PT · en" if self.lang == "pt" else "pt · EN")
        self.query_one("#exam-counter", Label).update(f"QUESTÃO [bold white]{self.index + 1}/{s.total}[/]")
        self.query_one("#exam-progress", ProgressBar).update(progress=len(s.answers))
        self.query_one("#exam-score", Label).update(f"[#00df89]✓ {s.correct}[/]  [#64748b]de {len(s.answers)}[/]")

    def _help(self, text: str) -> None:
        self.query_one("#exam-help", Static).update(text)

    # ---------- question flow ----------
    def show_question(self) -> None:
        q = self.question
        self.chosen = set()
        self._refresh_header()
        self.query_one("#exam-domain", Label).update(f"[#9e85ff]{escape(q.domain[self.lang])}[/]")
        self.query_one("#exam-question", Static).update(f"[bold white]{escape(q.text[self.lang])}[/]")
        need = q.needed
        self.query_one("#exam-need", Label).update(
            f"[bold #fbbf24]Escolha {need} alternativas[/]" if need > 1 else "[#94a3b8]Escolha 1 alternativa[/]"
        )
        feedback = self.query_one("#exam-feedback", Static)
        feedback.update("")
        feedback.display = False
        self._refresh_options(keep_highlight=False)
        self.query_one("#exam-body", VerticalScroll).scroll_home(animate=False)
        self.query_one("#exam-options", OptionList).focus()
        self._help(
            "[bold #fbbf24]↑/↓[/] mover   [bold #fbbf24]Enter[/] ou [bold #fbbf24]A-"
            f"{q.letters[-1]}[/] escolher   [bold #fbbf24]L[/] PT/EN   [bold #fbbf24]Esc[/] sair do simulado"
        )

    def choose(self, letter: str) -> None:
        if self.finished or self.answered or letter not in self.question.options["pt"]:
            return
        q = self.question
        if q.needed == 1:
            self.chosen = {letter}
        elif letter in self.chosen:
            self.chosen.discard(letter)
        elif len(self.chosen) < q.needed:
            self.chosen.add(letter)
        if len(self.chosen) == q.needed:
            self.confirm()
        else:
            self._refresh_options()

    def confirm(self) -> None:
        q = self.question
        right = self.session.answer(self.index, sorted(self.chosen))
        self._refresh_header()
        self._refresh_options()
        if right:
            head = "[bold #00df89]✓ Excelente![/]"
        else:
            head = f"[bold #fb7185]✕ Almost there..[/]  [#94a3b8]resposta:[/] [bold #00df89]{', '.join(q.answer)}[/]"
        feedback = self.query_one("#exam-feedback", Static)
        feedback.update(f"{head}\n[#cbd5e1]{escape(q.explanation[self.lang])}[/]")
        feedback.display = True
        feedback.set_class(right, "exam-feedback-right")
        feedback.set_class(not right, "exam-feedback-wrong")
        self.query_one("#exam-body", VerticalScroll).scroll_end(animate=False)
        last = self.index + 1 >= self.session.total
        self._help(
            f"[bold #fbbf24]Enter[/] ou [bold #fbbf24]→[/] {'ver resultado' if last else 'próxima questão'}   "
            "[bold #fbbf24]L[/] PT/EN   [bold #fbbf24]Esc[/] sair do simulado"
        )

    def show_result(self) -> None:
        self.finished = True
        s = self.session
        best_before: Optional[int] = self.progress.exam_best.get(s.exam.id)
        record = ""
        if s.full and (best_before is None or s.score_pct > best_before):
            self.progress.exam_best[s.exam.id] = s.score_pct
            self.progress.save()
            record = "  [bold #fbbf24]★ novo recorde[/]"
        verdict = "[bold #00df89]APROVADO[/]" if s.passed else "[bold #fb7185]REPROVADO[/]"
        lines = [
            f"[bold #9e85ff]RESULTADO[/]  [#64748b]{'simulado completo' if s.full else 'treino rápido'}[/]",
            "",
            f"[bold white]{s.score_pct}%[/]  {verdict}  [#94a3b8]{s.correct} de {s.total} certas · aprovação com {PASS_PCT}%[/]{record}",
            "",
            "[#64748b]ACERTOS POR DOMÍNIO[/]",
        ]
        for name, right, total in s.by_domain(self.lang):
            p = pct(right, total)
            color = "#00df89" if p >= PASS_PCT else "#fbbf24" if p >= 50 else "#fb7185"
            filled = int(p / 10 + 0.5)
            bar = "█" * filled + "░" * (10 - filled)
            lines.append(f"[{color}]{bar}[/] [bold {color}]{p:>3}%[/]  [#cbd5e1]{escape(name)}[/] [#64748b]({right}/{total})[/]")
        if not s.full:
            lines += ["", "[#64748b]O treino rápido não altera o seu melhor resultado; ele conta só no simulado completo.[/]"]
        self.query_one("#exam-result-body", Static).update("\n".join(lines))
        self.query_one("#exam-body").display = False
        self.query_one("#exam-result").display = True
        self.query_one("#exam-result").focus()
        self._refresh_header()
        self._help("[bold #fbbf24]R[/] refazer   [bold #fbbf24]Esc[/] voltar ao console")

    # ---------- events & actions ----------
    @on(OptionList.OptionSelected, "#exam-options")
    def on_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        if self.answered:
            self.action_next()
        elif event.option.id:
            self.choose(event.option.id)

    def action_choose(self, letter: str) -> None:
        self.choose(letter)

    def action_next(self) -> None:
        if self.finished or not self.answered:
            return
        if self.index + 1 >= self.session.total:
            self.show_result()
        else:
            self.index += 1
            self.show_question()

    def action_toggle_lang(self) -> None:
        self.lang = "en" if self.lang == "pt" else "pt"
        if self.finished:
            self.show_result()
            return
        q = self.question
        self._refresh_header()
        self.query_one("#exam-domain", Label).update(f"[#9e85ff]{escape(q.domain[self.lang])}[/]")
        self.query_one("#exam-question", Static).update(f"[bold white]{escape(q.text[self.lang])}[/]")
        self._refresh_options()
        if self.answered:
            right = q.is_right(self.session.answers[self.index])
            head = "[bold #00df89]✓ Excelente![/]" if right else (
                f"[bold #fb7185]✕ Almost there..[/]  [#94a3b8]resposta:[/] [bold #00df89]{', '.join(q.answer)}[/]")
            self.query_one("#exam-feedback", Static).update(f"{head}\n[#cbd5e1]{escape(q.explanation[self.lang])}[/]")

    def action_retake(self) -> None:
        if not self.finished:
            return
        exam_id, full = self.session.exam.id, self.session.full
        self.session = ExamSession.start(exam_id, full)
        self.index = 0
        self.finished = False
        self.query_one("#exam-progress", ProgressBar).update(total=self.session.total, progress=0)
        self.query_one("#exam-result").display = False
        self.query_one("#exam-body").display = True
        self.show_question()

    def action_leave(self) -> None:
        s = self.session
        if not self.finished and s.answers:
            self.notify(f"{len(s.answers)} de {s.total} respondidas, {s.correct} certas.", title="Simulado encerrado")
        self.dismiss(None)


__all__ = ["ExamPickerModal", "ExamScreen", "EXAMS_MAP"]
