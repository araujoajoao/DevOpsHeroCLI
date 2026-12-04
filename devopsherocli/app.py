"""Main Textual TUI Application for DevOpsHeroCLI"""
from __future__ import annotations

import functools
import time
from typing import Optional

from rich.markup import escape
from rich.panel import Panel
from rich.text import Text
from textual import events, on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Input,
    Label,
    OptionList,
    ProgressBar,
    RichLog,
    Static,
)
from textual.widgets.option_list import Option

from devopsherocli import __version__
from devopsherocli.compat import (
    ensure_utf8_encoding,
    get_powershell_humor_message,
    is_powershell,
)
from devopsherocli.engine.executor import CommandExecutor, EnvironmentState
from devopsherocli.exam_screens import ExamPickerModal, ExamScreen
from devopsherocli.models import Mission, Track, UserProgress
from devopsherocli.tracks import (
    ALL_TRACKS,
    TRACKS_MAP,
    first_uncompleted_mission,
    get_mission,
    get_next_mission,
)

ensure_utf8_encoding()


def _parse_version(ver: str) -> tuple[int, ...]:
    """Parses 'v1.2.3' / '1.2.3' into (1, 2, 3); non-numeric suffixes are ignored."""
    import re

    parts = []
    for chunk in ver.strip().lstrip("vV").split("."):
        m = re.match(r"\d+", chunk)
        if not m:
            break
        parts.append(int(m.group(0)))
    return tuple(parts)


def _extract_pyproject_version(content: str) -> str:
    import re

    match = re.search(r'^version\s*=\s*["\']([^"\']+)["\']', content, re.MULTILINE)
    return match.group(1) if match else ""


def check_update_available() -> tuple[bool, str]:
    """Checks whether a newer version exists upstream.

    Returns (has_update, latest_version). Only reports an update when the local
    copy is *behind* the remote (never when it is ahead with unpushed commits).
    Works for git checkouts (Linux/macOS/WSL) and for packaged installs
    (.deb / .app), which fall back to comparing versions over HTTPS.
    """
    import shutil
    import subprocess
    import urllib.request
    from pathlib import Path

    from devopsherocli import __version__ as local_ver

    repo_dir = Path(__file__).resolve().parent.parent

    # 1. Git checkout: count commits on origin/main that are not in HEAD.
    if (repo_dir / ".git").exists() and shutil.which("git"):
        try:
            behind = subprocess.run(
                ["git", "-C", str(repo_dir), "rev-list", "--count", "HEAD..origin/main"],
                capture_output=True, text=True, timeout=3, check=True,
            ).stdout.strip()
            if behind.isdigit() and int(behind) > 0:
                remote_toml = subprocess.run(
                    ["git", "-C", str(repo_dir), "show", "origin/main:pyproject.toml"],
                    capture_output=True, text=True, timeout=3, check=False,
                ).stdout
                remote_ver = _extract_pyproject_version(remote_toml)
                if remote_ver and _parse_version(remote_ver) > _parse_version(local_ver):
                    return True, f"v{remote_ver}"
                return True, f"+{behind} commit{'s' if int(behind) > 1 else ''}"
        except (OSError, subprocess.SubprocessError):
            pass

    # 2. Published version on GitHub (covers .deb / .app installs without .git).
    try:
        url = "https://raw.githubusercontent.com/araujoajoao/DevOpsHeroCLI/main/pyproject.toml"
        req = urllib.request.Request(url, headers={"User-Agent": "DevOpsHeroCLI-Checker"})
        with urllib.request.urlopen(req, timeout=1.5) as resp:  # nosec B310 - fixed https URL
            remote_ver = _extract_pyproject_version(resp.read().decode("utf-8", errors="ignore"))
        if remote_ver and _parse_version(remote_ver) > _parse_version(local_ver):
            return True, f"v{remote_ver}"
    except Exception:
        pass

    return False, ""


class TracksModal(ModalScreen):
    """Start screen: one keyboard-driven list of tracks ("Por onde começar").

    Up/Down + Enter, or the track number, picks a track; Esc closes. The first
    entry is always the track to continue, so a single Enter resumes practice.
    Dismisses with ``(track_id, mission_id)`` or ``None``.
    """

    BINDINGS = [
        Binding("escape", "close", "Fechar", show=False),
    ] + [Binding(str(n), f"pick_number({n})", show=False) for n in range(1, min(len(ALL_TRACKS), 9) + 1)]

    def __init__(self, progress: UserProgress):
        super().__init__()
        self.progress = progress

    def _get_entry_mission(self, track: Track) -> Optional[Mission]:
        return first_uncompleted_mission(track, self.progress.completed_missions)

    def _option_for(self, num: int, track: Track) -> Option:
        done = sum(1 for m in track.missions if m.id in self.progress.completed_missions)
        total = len(track.missions)
        unlocked = self.progress.is_track_unlocked(track)
        is_curr = track.id == self.progress.current_track_id
        if not unlocked:
            status = f"[#64748b]🔒 requer {track.required_xp} XP[/]"
        elif total and done == total:
            status = f"[bold #10b981]✓ concluída {done}/{total}[/]"
        elif done:
            status = f"[bold #9e85ff]▶ continuar {done}/{total}[/]"
        elif is_curr:
            status = f"[bold #9e85ff]▶ começar 0/{total}[/]"
        else:
            status = f"[#94a3b8]○ nova 0/{total}[/]"
        name_style = "bold white" if unlocked else "#64748b"
        entry = self._get_entry_mission(track)
        next_line = (
            f"\n     [#64748b]próxima missão:[/] [#cbd5e1]{escape(entry.title)}[/]"
            if unlocked and entry
            else f"\n     [#64748b]{escape(track.required_seniority)}[/]"
        )
        prompt = (
            f" [bold #fbbf24]{num}[/]  {track.icon} [{name_style}]{escape(track.name)}[/]   {status}"
            f"{next_line}"
        )
        return Option(prompt, id=track.id, disabled=not unlocked)

    def compose(self) -> ComposeResult:
        with Vertical(id="tracks-dialog"):
            yield Label("▶ Por onde começar", classes="track-modal-header")
            yield Static(
                "Escolha uma trilha. Cada trilha é uma sequência de missões: você lê o objetivo "
                "e digita o comando no terminal.",
                classes="track-modal-sub",
            )
            yield OptionList(
                *[self._option_for(i + 1, t) for i, t in enumerate(ALL_TRACKS)],
                id="tracks-list",
            )
            yield Static(
                "[bold #fbbf24]↑/↓[/] mover   [bold #fbbf24]Enter[/] começar   "
                f"[bold #fbbf24]1-{min(len(ALL_TRACKS), 9)}[/] atalho   [bold #fbbf24]Esc[/] fechar   "
                "[#64748b](reabra a qualquer momento com[/] [bold #fbbf24]Ctrl+T[/] [#64748b]ou o comando[/] [bold #fbbf24]trilhas[/][#64748b])[/]",
                id="tracks-modal-help",
            )

    def on_mount(self) -> None:
        opts = self.query_one("#tracks-list", OptionList)
        for idx, track in enumerate(ALL_TRACKS):
            if track.id == self.progress.current_track_id and self.progress.is_track_unlocked(track):
                opts.highlighted = idx
                break
        else:
            opts.highlighted = 0
        opts.focus()

    def _choose(self, track_id: str) -> None:
        track = TRACKS_MAP.get(track_id)
        if not track:
            return
        if not self.progress.is_track_unlocked(track):
            self.app.bell()
            self.notify(
                f"{track.name} requer {track.required_seniority} ({track.required_xp} XP). "
                f"Você tem {self.progress.xp} XP.",
                title="🔒 Trilha bloqueada",
                severity="warning",
            )
            return
        entry = self._get_entry_mission(track)
        self.dismiss((track_id, entry.id if entry else ""))

    @on(OptionList.OptionSelected, "#tracks-list")
    def on_track_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        if event.option.id:
            self._choose(event.option.id)

    def action_pick_number(self, number: int) -> None:
        if 1 <= number <= len(ALL_TRACKS):
            self._choose(ALL_TRACKS[number - 1].id)

    def action_close(self) -> None:
        self.dismiss(None)


class AppUpdateModal(ModalScreen):
    """Modern Desktop-style Update Card with App Icon, Version, Spinner, What's New & Dismiss."""

    BINDINGS = [
        Binding("escape", "dismiss_modal", "Fechar", show=False),
    ]

    def __init__(self, target_version: str = ""):
        super().__init__()
        self.current_version = f"v{__version__}"
        self.target_version = target_version or "latest"
        self.progress_val: float = 0.0
        self.is_done: bool = False
        self.showing_whats_new: bool = False
        self._timer = None

    def compose(self) -> ComposeResult:
        with Vertical(id="update-card"):
            with Horizontal(id="update-top-row"):
                yield Static("⚡", id="update-icon-box")
                with Vertical(id="update-title-col"):
                    with Horizontal(id="update-title-row"):
                        yield Label("DevOpsHero", classes="update-app-title")
                        yield Label("by @araujoajoao", classes="update-by-author")
                        yield Label("UPDATE", classes="update-pill-badge")
                    yield Label(f"{self.current_version} to {self.target_version}", classes="update-version-label")
                yield Button("✕", id="btn-update-close")

            with Vertical(id="update-progress-row"):
                with Horizontal(classes="update-status-line"):
                    yield Label("⠋", id="lbl-update-spinner")
                    yield Label("Buscando e aplicando atualização...", id="lbl-update-status", classes="update-status-msg")
                yield ProgressBar(total=100, show_eta=False, id="update-progress-bar")

            with VerticalScroll(id="update-whats-new-box"):
                yield Label(f"[bold #38bdf8]Novidades da versão {__version__}:[/]\n", classes="whats-new-heading")
                yield Label("• Interface DevOpsHero Cloud Console (Console Home & Terminal Lab)", classes="whats-new-item")
                yield Label("• 8 Trilhas alinhadas com documentação oficial (Linux, Git, Docker, K8s, AWS, Terraform, Datadog)", classes="whats-new-item")
                yield Label("• Bloqueio estrito de trilhas por Senioridade e XP (Recruta, Júnior, Pleno, Sênior, Staff)", classes="whats-new-item")
                yield Label("• Novo comando nativo 'dh update' para sincronizar com o GitHub em 1 clique", classes="whats-new-item")

            yield Static(id="update-divider-line")

            with Horizontal(id="update-footer-row"):
                yield Button("What's new", id="btn-whats-new")
                yield Button("DISMISS", id="btn-update-dismiss")

    def on_mount(self) -> None:
        whats_new = self.query_one("#update-whats-new-box")
        whats_new.display = False
        self._timer = self.set_interval(0.08, self._step_progress)
        self.run_worker(self._run_update, thread=True, exclusive=True)

    def _step_progress(self) -> None:
        """Spinner + indeterminate progress until the real update finishes."""
        if self.is_done:
            return
        self.progress_val = min(90.0, self.progress_val + 1.5)
        spinner_chars = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        idx = int(self.progress_val // 1.5) % len(spinner_chars)
        self.query_one("#lbl-update-spinner", Label).update(spinner_chars[idx])
        self.query_one("#update-progress-bar", ProgressBar).progress = self.progress_val

    def _run_update(self) -> None:
        from devopsherocli.updater import perform_update

        result = perform_update()
        self.app.call_from_thread(self._finish_update, result)

    def _finish_update(self, result) -> None:
        from rich.markup import escape

        self.is_done = True
        if self._timer:
            self._timer.stop()
        self.query_one("#update-progress-bar", ProgressBar).progress = 100.0
        spinner = self.query_one("#lbl-update-spinner", Label)
        status = self.query_one("#lbl-update-status", Label)
        if result.ok:
            spinner.update("✓")
            status.update(f"[bold #10b981]{escape(result.message)}[/]")
        else:
            spinner.update("!")
            detail = f"\n[#94a3b8]{escape(result.details)}[/]" if result.details else ""
            status.update(f"[bold #fbbf24]{escape(result.message)}[/]{detail}")
        self.query_one("#btn-update-dismiss", Button).label = "CONCLUIR"

    @on(Button.Pressed, "#btn-whats-new")
    def toggle_whats_new(self) -> None:
        self.showing_whats_new = not self.showing_whats_new
        box = self.query_one("#update-whats-new-box")
        box.display = self.showing_whats_new

    @on(Button.Pressed, "#btn-update-close")
    @on(Button.Pressed, "#btn-update-dismiss")
    def on_close(self) -> None:
        self.dismiss(None)

    def action_dismiss_modal(self) -> None:
        self.dismiss(None)


SIDEBAR_ITEMS = [
    ("nav-console-home", "view", "console_home", "⊞ Console Home"),
    ("nav-terminal-lab", "view", "terminal_lab", "⚡ Terminal Lab"),
    ("nav-simulados", "action", "open_exams", "📝 Simulados"),
    ("nav-track-linux", "track", "linux", "🐧 Linux Shell"),
    ("nav-track-docker", "track", "docker", "🐳 Docker"),
    ("nav-track-k8s", "track", "k8s", "☸️ Kubernetes"),
    ("nav-track-git", "track", "git", "🔀 Git VCS"),
    ("nav-track-aws", "track", "aws", "☁️ AWS Storage"),
    ("nav-track-terraform", "track", "terraform", "🏗️ Terraform"),
    ("nav-track-datadog", "track", "datadog", "🐶 Datadog"),
]


class SidebarPanel(Vertical):
    """Left sidebar panel with keyboard and mouse navigation."""
    can_focus = True

    def on_key(self, event: events.Key) -> None:
        if event.key in ("up", "k"):
            self.app.cursor_prev_sidebar()
            event.stop()
        elif event.key in ("down", "j"):
            self.app.cursor_next_sidebar()
            event.stop()
        elif event.key in ("enter", "space"):
            self.app.select_cursor_sidebar()
            event.stop()

    def on_click(self, event: events.Click) -> None:
        widget = getattr(event, "widget", None) or getattr(event, "control", None)
        curr = widget
        while curr and curr != self:
            c_id = getattr(curr, "id", "") or ""
            if any(item[0] == c_id for item in SIDEBAR_ITEMS):
                self.app.activate_sidebar_item(c_id)
                event.stop()
                return
            if c_id == "btn-sidebar-tip":
                self.app.action_toggle_tip()
                event.stop()
                return
            if c_id == "btn-sidebar-solution":
                self.app.action_solution()
                event.stop()
                return
            if c_id in ("tab-sub-tracks", "tab-sub-system"):
                self.app.switch_view("console_home")
                event.stop()
                return
            if c_id == "tab-sub-explorer":
                self.app.switch_view("terminal_lab")
                event.stop()
                return
            curr = getattr(curr, "parent", None)


class MissionPanel(Vertical):
    """Missions directory browser panel with keyboard and mouse navigation."""
    can_focus = True

    def on_key(self, event: events.Key) -> None:
        if event.key in ("up", "k"):
            self.app.cursor_prev_mission()
            event.stop()
        elif event.key in ("down", "j"):
            self.app.cursor_next_mission()
            event.stop()
        elif event.key in ("enter", "space"):
            self.app.select_cursor_mission()
            event.stop()

    def on_click(self, event: events.Click) -> None:
        widget = getattr(event, "widget", None) or getattr(event, "control", None)
        curr = widget
        while curr and curr != self:
            m_id = getattr(curr, "mission_id", None)
            if m_id:
                self.app.select_mission_by_id(m_id)
                event.stop()
                return
            c_id = getattr(curr, "id", "") or ""
            if c_id.startswith("btn-m-") and not c_id.startswith("btn-m-slot-"):
                m_id = c_id.replace("btn-m-", "")
                self.app.select_mission_by_id(m_id)
                event.stop()
                return
            curr = getattr(curr, "parent", None)


class ProcessesPanel(Vertical):
    """Processes tray panel."""
    can_focus = True


class MetadataPanel(VerticalScroll):
    """Metadata tray panel."""
    can_focus = True


class ClipboardPanel(Vertical):
    """Clipboard tray panel."""
    can_focus = True


class DevOpsHeroApp(App):
    """Full-featured Terminal User Interface for DevOpsHeroCLI."""

    CSS_PATH = "styles/devopshero.tcss"

    BINDINGS = [
        Binding("f1", "help", "Ajuda", show=True),
        Binding("f2", "tracks", "Console Home (F2)", show=True),
        Binding("ctrl+t", "open_tracks", "Trilhas (Ctrl+T)", show=True),
        Binding("f3", "toggle_tip", "Dica (F3)", show=True),
        Binding("f4", "solution", "Gabarito (F4)", show=True),
        Binding("f5", "reset_lab", "Reset Lab (F5)", show=True),
        Binding("f6", "check_update", "Update (F6)", show=True),
        Binding("f7", "open_exams", "Simulados (F7)", show=True),
        Binding("ctrl+p", "command_palette", "Paleta (Ctrl+P)", show=False),
        Binding("ctrl+l", "clear_screen", "Limpar", show=False),
        Binding("ctrl+q", "quit", "Sair", show=True),
    ]

    def __init__(self):
        super().__init__()
        self.progress = UserProgress()
        self.state = EnvironmentState()
        self.executor = CommandExecutor(self.state)
        self.current_mission: Optional[Mission] = None
        self.show_tip: bool = False
        self.show_solution: bool = False
        self.mission_start_time: float = time.time()
        self.tips_used: int = 0
        self.solution_used: bool = False
        self.last_command_success: bool = True
        self.current_view: str = "terminal_lab"
        self.cursor_mission_idx: int = 0
        self.cursor_sidebar_idx: int = 1
        # Open the "Por onde começar" track picker on launch (tests turn it off).
        self.show_start_picker: bool = True
        self._awaiting_start: bool = False
        self._ps_notice_pending: bool = is_powershell()
        self._advance_timer = None

    def compose(self) -> ComposeResult:
        with Horizontal(id="dh-root"):
            # 1. Left Sidebar Navigation (Cloud IDE Explorer)
            with SidebarPanel(id="dh-sidebar"):
                # Sub-Tabs Row (Explorer, Tracks, System)
                with Horizontal(id="sidebar-subtabs-row"):
                    yield Label("Explorer", id="tab-sub-explorer", classes="subtab-pill subtab-active")
                    yield Label("Tracks", id="tab-sub-tracks", classes="subtab-pill")
                    yield Label("System", id="tab-sub-system", classes="subtab-pill")

                # Workspace Section Header
                with Horizontal(id="sidebar-workspace-header"):
                    yield Label("WORKSPACE", classes="workspace-section-title")
                    yield Static("", classes="workspace-spacer")
                    yield Label("+", classes="workspace-icon-btn")
                    yield Label("⋮", classes="workspace-icon-btn")

                with VerticalScroll(id="sidebar-scroll"):
                    yield Label("GENERAL", classes="sidebar-category")
                    yield Label("⊞ Console Home", id="nav-console-home", classes="sidebar-nav-item")
                    yield Label("⚡ Terminal Lab", id="nav-terminal-lab", classes="sidebar-nav-item sidebar-active")
                    yield Label("📝 Simulados", id="nav-simulados", classes="sidebar-nav-item")

                    yield Label("CLOUD SERVICES · DEVOPS", classes="sidebar-category")

                    yield Label("COMPUTE", classes="sidebar-subcat")
                    yield Label("🐧 Linux Shell", id="nav-track-linux", classes="sidebar-nav-item")
                    yield Label("🐳 Docker", id="nav-track-docker", classes="sidebar-nav-item")
                    yield Label("☸️ Kubernetes", id="nav-track-k8s", classes="sidebar-nav-item")
                    yield Label("⚡ Serverless", id="nav-track-serverless", classes="sidebar-nav-item sidebar-disabled")

                    yield Label("STORAGE & VCS", classes="sidebar-subcat")
                    yield Label("🔀 Git VCS", id="nav-track-git", classes="sidebar-nav-item")
                    yield Label("☁️ AWS Storage", id="nav-track-aws", classes="sidebar-nav-item")

                    yield Label("PROVISIONING", classes="sidebar-subcat")
                    yield Label("🏗️ Terraform", id="nav-track-terraform", classes="sidebar-nav-item")

                    yield Label("OBSERVABILITY", classes="sidebar-subcat")
                    yield Label("🐶 Datadog", id="nav-track-datadog", classes="sidebar-nav-item")

                with Vertical(id="sidebar-footer"):
                    yield Label("WORKSPACE: DEVOPSHERO-LABS", classes="sidebar-workspace-sub")
                    with Horizontal(id="sidebar-actions-row"):
                        yield Label("💡 Dica [F3]", id="btn-sidebar-tip", classes="sidebar-action-btn-pill")
                        yield Label("👁️ Gabarito [F4]", id="btn-sidebar-solution", classes="sidebar-action-btn-pill")

            # 2. Main Column (Top Header + Views Container)
            with Vertical(id="dh-main-col"):
                # Top Header Bar (Modern Cloud IDE Header)
                with Horizontal(id="dh-top-header"):
                    # Left: Menu & Branch Pill
                    with Horizontal(id="top-left-section"):
                        yield Label("☰", id="top-header-icon", classes="top-menu-btn")
                        with Horizontal(classes="top-branch-pill"):
                            yield Label("⎇", classes="top-branch-icon")
                            yield Label("main", id="lbl-top-track-title", classes="top-branch-name")

                    # Center: Command Palette Pill
                    with Horizontal(id="top-command-palette"):
                        yield Label("🔍", classes="palette-search-icon")
                        yield Label("Search or use commands (Ctrl+P / /)", id="lbl-top-search", classes="palette-search-text")
                        yield Label("⌘P", classes="palette-hotkey-badge")

                    # Right: Session, XP & Settings
                    with Horizontal(id="top-right-section"):
                        with Horizontal(classes="top-operator-pill"):
                            yield Label("👤 @devops", classes="top-operator-name")
                            yield Label("│", classes="top-sep-subtle")
                            yield Label("⭐ XP", classes="top-xp-badge")
                            yield Label("│", classes="top-sep-subtle")
                            yield Label("● ONLINE", id="lbl-top-status", classes="top-status-online")
                        yield Label("⚙️ F2", id="lbl-top-view-title", classes="top-settings-btn")
                        yield Label("", id="lbl-top-update", classes="top-update-badge")

                # Dynamic Views Container
                with Vertical(id="dh-views-container"):
                    # VIEW A: Console Home (Dashboard)
                    with VerticalScroll(id="view-console-home"):
                        # Hero Banner Card
                        with Vertical(id="hero-banner-card"):
                            with Horizontal(id="hero-header-row"):
                                with Vertical(id="hero-text-col"):
                                    yield Label("SELECTED RUNTIME", classes="hero-tag-label")
                                    yield Label("Linux & Containers Local Runtime", id="hero-title-label", classes="hero-main-title")
                                    yield Label("Storage, runtime infrastructure, and DevOps-specific tracks are backed by DevOpsHero Core.", id="hero-desc-label", classes="hero-desc")
                                yield Button("▶ Iniciar Prática (Enter)", id="btn-hero-action", classes="hero-action-btn")

                        # Runtime Status Summary Bar (4 Cards)
                        with Horizontal(id="dh-metrics-row"):
                            with Vertical(classes="dh-stat-card"):
                                yield Label("CLOUD / WORKSPACE", classes="stat-card-label")
                                yield Label("Docker · Linux", id="stat-workspace-title", classes="stat-card-val")
                                yield Label("devops@ops-lab:/workspace", id="stat-workspace-sub", classes="stat-card-sub")

                            with Vertical(classes="dh-stat-card"):
                                yield Label("RUNTIME", classes="stat-card-label")
                                yield Label("Runtime reachable ((•))", classes="stat-card-val stat-val-green")
                                yield Label("Connected through Engine API", classes="stat-card-sub")

                            with Vertical(classes="dh-stat-card"):
                                yield Label("ACTIVE TRACKS", classes="stat-card-label")
                                yield Label("7 Tracks", id="stat-tracks-val", classes="stat-card-val")
                                yield Label("7 of 8 tracks available", id="stat-tracks-sub", classes="stat-card-sub")

                            with Vertical(classes="dh-stat-card"):
                                yield Label("RESOURCES / XP", classes="stat-card-label")
                                yield Label("350 XP · Lv.2", id="stat-xp-val", classes="stat-card-val")
                                yield Label("Streak 3 (+30% bonus)", id="stat-xp-sub", classes="stat-card-sub")

                        # Micro Status Chips Row
                        with Horizontal(id="dh-chips-row"):
                            yield Label("☁ UI: Console Home", classes="dh-chip")
                            yield Label("⚡ PROXY: /api/terminal", classes="dh-chip")
                            yield Label("🛡 ADAPTER: DevOpsHero Shell", classes="dh-chip")
                            yield Label("💾 RUNTIME: DevOpsHero Core", classes="dh-chip")

                        # 4x2 Grid of Service Cards
                        with Vertical(id="dh-grid-container"):
                            with Horizontal(classes="dh-grid-row"):
                                yield Button(
                                    "● 🐧 [bold white]Linux Shell[/]   [bold #10b981]● available[/]\n\n[bold white]10[/]\n[dim #64748b]missões[/]",
                                    id="card-track-linux",
                                    classes="service-card",
                                )
                                yield Button(
                                    "● 🐳 [bold white]Docker[/]        [bold #10b981]● available[/]\n\n[bold white]10[/]\n[dim #64748b]missões[/]",
                                    id="card-track-docker",
                                    classes="service-card",
                                )
                                yield Button(
                                    "● ☸️ [bold white]Kubernetes[/]    [bold #10b981]● available[/]\n\n[bold white]10[/]\n[dim #64748b]missões[/]",
                                    id="card-track-k8s",
                                    classes="service-card",
                                )
                                yield Button(
                                    "● ⚡ [bold white]Serverless[/]    [dim #64748b]● coming soon[/]\n\n[bold white]-[/]\n[dim #64748b]coming soon[/]",
                                    id="card-track-serverless",
                                    classes="service-card service-card-disabled",
                                )

                            with Horizontal(classes="dh-grid-row"):
                                yield Button(
                                    "● 🔀 [bold white]Git VCS[/]       [bold #10b981]● available[/]\n\n[bold white]10[/]\n[dim #64748b]missões[/]",
                                    id="card-track-git",
                                    classes="service-card",
                                )
                                yield Button(
                                    "● ☁️ [bold white]AWS SRE[/]       [bold #10b981]● available[/]\n\n[bold white]10[/]\n[dim #64748b]missões[/]",
                                    id="card-track-aws",
                                    classes="service-card",
                                )
                                yield Button(
                                    "● 🏗️ [bold white]Terraform[/]     [bold #10b981]● available[/]\n\n[bold white]10[/]\n[dim #64748b]missões[/]",
                                    id="card-track-terraform",
                                    classes="service-card",
                                )
                                yield Button(
                                    "● 🐶 [bold white]Datadog[/]       [bold #10b981]● available[/]\n\n[bold white]10[/]\n[dim #64748b]missões[/]",
                                    id="card-track-datadog",
                                    classes="service-card",
                                )

                    # VIEW B: Terminal Lab View (Multi-Pane Architecture)
                    with Vertical(id="view-terminal-lab"):
                        # Top Workspace: Directory/Missions Browser Column + Terminal Code Editor Column
                        with Horizontal(id="lab-workspace"):
                            # Missions Browser Column (Directory Pane)
                            with MissionPanel(id="mission-panel"):
                                with Horizontal(id="mission-search-row"):
                                    yield Label("🔍 (/) Filter missions or type...", id="lbl-mission-search")
                                with VerticalScroll(id="missions-tree-scroll"):
                                    with Vertical(id="box-missions-list"):
                                        for slot_i in range(10):
                                            yield Label("", id=f"btn-m-slot-{slot_i}", classes="mission-file-item")
                                    with Vertical(id="box-extra-files"):
                                        yield Label(" > 📁 configs", classes="tree-folder-item")
                                        yield Label(" ⚙️ .devopshero.yml", classes="tree-file-item")
                                        yield Label(" 📝 README.md", classes="tree-file-item")
                                with Horizontal(id="mission-panel-meta-hidden"):
                                    yield Label("// TRILHA: LINUX ESSENCIAL", id="lbl-mission-track", classes="mission-track-badge")
                                    yield Label("Missão 1: Navegação Básica", id="lbl-mission-title", classes="mission-title")
                                    with Horizontal(classes="meta-row"):
                                        yield Label("Iniciante", id="lbl-diff-badge", classes="badge-diff")
                                        yield Label("+100 XP", id="lbl-xp-badge", classes="badge-xp")
                                        yield Label("⚡ 100% até 5s", id="lbl-speed-badge", classes="badge-speed")

                            # Right Terminal & Code Preview Window
                            with Vertical(id="terminal-panel"):
                                with Horizontal(id="term-title-bar"):
                                    yield Label("[#ff5f56]●[/] [#ffbd2e]●[/] [#27c93f]●[/]", classes="term-dots")
                                    with Horizontal(classes="ide-tab-pill ide-tab-active"):
                                        yield Label("📄", classes="ide-tab-icon")
                                        yield Label("linux-01.sh", id="lbl-term-tab-title", classes="term-tab-title")
                                        yield Label("(●)", id="lbl-term-tab-dirty", classes="ide-tab-dirty")
                                        yield Label("✕", classes="ide-tab-close")
                                    with Horizontal(classes="ide-tab-pill ide-tab-inactive"):
                                        yield Label("📝", classes="ide-tab-icon")
                                        yield Label("briefing.md", classes="term-tab-title-muted")
                                        yield Label("✕", classes="ide-tab-close")
                                    yield Static("", classes="term-bar-spacer")
                                    yield Label("⭐ +100 XP  │  ● ONLINE", id="lbl-term-status-badge", classes="term-status-badge")
                                yield RichLog(id="term-output-log", highlight=True, markup=True, wrap=True, min_width=20)
                                with Horizontal(id="term-input-container"):
                                    yield Label("➜  ~ ", id="term-prompt")
                                    yield Input(placeholder="digite o comando e pressione Enter  ·  F3 dica  ·  F4 gabarito  ·  Ctrl+T trilhas", id="term-input")

                        # Bottom Area: Tri-Panel Tray (Processes, Metadata, Clipboard)
                        with Horizontal(id="lab-bottom-tray"):
                            # Panel 1: Processes
                            with ProcessesPanel(id="panel-processes", classes="tray-panel"):
                                yield Label("⚡ SPEED SCORE & REGRAS", classes="tray-header-label")
                                yield Static("", id="box-rules", classes="rules-box")
                                yield Label("PROGRESSO DE XP NA TRILHA", classes="tray-header-label")
                                yield ProgressBar(total=100, show_eta=False, id="lab-xp-bar")

                            # Panel 2: Metadata
                            with MetadataPanel(id="panel-metadata", classes="tray-panel"):
                                yield Static("", id="box-metadata-content", classes="metadata-content-box")

                            # Panel 3: Clipboard
                            with ClipboardPanel(id="panel-clipboard", classes="tray-panel"):
                                yield Label("⚡ ATALHOS GLOBAIS", classes="tray-header-label")
                                yield Static(
                                    " [bold #fbbf24][F3][/]  💡 [bold white]Dica[/]        [dim #64748b]revela auxílio progressivo[/]\n"
                                    " [bold #fb7185][F4][/]  👁️ [bold white]Gabarito[/]    [dim #64748b]revela comando solução[/]\n"
                                    " [bold #94a3b8][F5][/]  🧹 [bold white]Reset Lab[/]   [dim #64748b]restaura o laboratório[/]\n"
                                    " [bold #9e85ff][^T][/]  🗺️ [bold white]Trilhas[/]     [dim #64748b]escolher / trocar trilha[/]\n"
                                    " [bold #fbbf24][F7][/]  📝 [bold white]Simulados[/]   [dim #64748b]AWS e Datadog com gabarito[/]\n"
                                    " [bold #00f2fe][F2][/]  ⊞  [bold white]Console[/]     [dim #64748b]alterna Console Home[/]\n"
                                    " [bold #38bdf8][Tab][/] ⇄  [bold white]Painéis[/]     [dim #64748b]alterna foco das janelas[/]",
                                    id="box-shortcuts-list",
                                    classes="shortcuts-box",
                                )
                                yield Static("", id="box-tip", classes="tip-box")
                                yield Static("", id="box-solution", classes="solution-box")

                # Footer
                with Horizontal(id="footer-bar"):
                    yield Label("[bold #9e85ff]Ctrl+T[/] Trilhas  │  [bold #fbbf24]F7[/] Simulados  │  [bold #fbbf24]Tab[/] Painéis  │  [bold #00f2fe]F2[/] Console Home  │  [bold #fbbf24]F3[/] Dica  │  [bold #fb7185]F4[/] Solução  │  [bold #94a3b8]F5[/] Reset  │  [bold #64748b]Ctrl+Q[/] Sair")

    def on_mount(self) -> None:
        try:
            self.query_one("#dh-sidebar").border_title = " DevOpsHero "
            self.query_one("#dh-sidebar").border_subtitle = ""
            self.query_one("#mission-panel").border_title = " devops "
            self.query_one("#mission-panel").border_subtitle = ""
            self.query_one("#panel-processes").border_title = " Processes "
            self.query_one("#panel-processes").border_subtitle = ""
            self.query_one("#panel-metadata").border_title = " Metadata "
            self.query_one("#panel-metadata").border_subtitle = ""
            self.query_one("#panel-clipboard").border_title = " Shortcuts "
            self.query_one("#panel-clipboard").border_subtitle = ""
        except Exception:
            pass

        if is_powershell():
            try:
                self.query_one("#lbl-term-tab-title", Label).update("🐚 devops@ops-lab (pwsh · em reabilitação 😉)")
                self.query_one("#lbl-term-status-badge", Label).update("PowerShell? · 80x24")
            except Exception:
                pass
        self._awaiting_start = self.show_start_picker
        self.load_active_mission()
        self.update_header_stats()
        self.update_prompt()
        self.switch_view("terminal_lab")
        self.run_worker(self._async_check_update, thread=True)

        try:
            self.query_one("#term-input", Input).focus()
        except Exception:
            pass
        if self.show_start_picker:
            self.action_open_tracks()

    def switch_view(self, view_name: str) -> None:
        self.current_view = view_name
        console_home = self.query_one("#view-console-home")
        terminal_lab = self.query_one("#view-terminal-lab")
        lbl_title = self.query_one("#lbl-top-view-title", Label)
        lbl_track = self.query_one("#lbl-top-track-title", Label)
        track = TRACKS_MAP.get(self.progress.current_track_id) or ALL_TRACKS[0]

        if view_name == "console_home":
            console_home.display = True
            terminal_lab.display = False
            lbl_title.update("Console Home")
            lbl_track.update(f"Trilha: {track.name}")
            self.update_console_home_stats()
            try:
                hero = self.query_one("#hero-banner-card")
                hero.border_title = "SELECTED RUNTIME"
                hero.border_subtitle = "((•)) ACTIVE"
            except Exception:
                pass
        else:
            console_home.display = False
            terminal_lab.display = True
            lbl_title.update("Terminal Lab")
            lbl_track.update(f"Trilha: {track.name}")
            try:
                self.query_one("#term-input", Input).focus()
            except Exception:
                pass
        self.update_sidebar_styles()

    def select_track_by_id(self, track_id: str) -> None:
        self.start_track(track_id)

    def start_track(self, track_id: str, mission_id: str = "") -> bool:
        """Single entry point for switching track (picker, sidebar, header pills, cards).

        Refuses locked tracks, resets the simulated lab when the mission changes and
        cancels a pending auto-advance. Returns True when the track was started.
        """
        track = TRACKS_MAP.get(track_id)
        if not track or not track.missions:
            return False
        if not self.progress.is_track_unlocked(track):
            self.bell()
            self.notify(
                f"{track.name} requer {track.required_seniority} ({track.required_xp} XP). Você tem {self.progress.xp} XP.",
                title="🔒 Trilha bloqueada",
                severity="warning",
            )
            return False
        if not mission_id:
            entry = first_uncompleted_mission(track, self.progress.completed_missions)
            mission_id = entry.id if entry else track.missions[0].id
        unchanged = (
            self.current_mission is not None
            and self.current_mission.track_id == track_id
            and self.current_mission.id == mission_id
        )
        self.progress.current_track_id = track_id
        self.progress.current_mission_id = mission_id
        self.progress.save()
        if not unchanged:
            self.state.reset_all()
            self.load_active_mission()
            self.last_command_success = True
        self.switch_view("terminal_lab")
        self.update_prompt()
        return True

    def select_mission_by_id(self, mission_id: str) -> None:
        track = TRACKS_MAP.get(self.progress.current_track_id)
        if track:
            target_m = next((m for m in track.missions if m.id == mission_id), None)
            if target_m:
                idx = track.missions.index(target_m)
                if idx > 0:
                    prev_m = track.missions[idx - 1]
                    if prev_m.id not in self.progress.completed_missions and target_m.id not in self.progress.completed_missions:
                        try:
                            log = self.query_one("#term-output-log", RichLog)
                            log.write(f"[bold #fb7185]🔒 Missão '{escape(target_m.title)}' bloqueada! Conclua '{escape(prev_m.title)}' primeiro.[/]")
                        except Exception:
                            pass
                        return
                self.progress.current_mission_id = target_m.id
                self.progress.save()
                self.load_active_mission()

    def update_console_home_stats(self) -> None:
        try:
            track = TRACKS_MAP.get(self.progress.current_track_id) or ALL_TRACKS[0]

            # Hero Banner
            self.query_one("#hero-title-label", Label).update(f"{track.name} Local Runtime")
            self.query_one("#hero-desc-label", Label).update(f"Ambiente local, {track.description.lower()} Desafios e validação DevOpsHero Core.")
            self.query_one("#btn-hero-action", Button).label = f"▶ Iniciar Missão: {track.name} (Enter)"

            # Stat card 1: Workspace
            self.query_one("#stat-workspace-title", Label).update(f"{track.name}")
            self.query_one("#stat-workspace-sub", Label).update(f"devops@ops-lab:/{track.id}")

            # Stat card 3: Active tracks
            unlocked_count = sum(1 for t in ALL_TRACKS if self.progress.is_track_unlocked(t))
            self.query_one("#stat-tracks-val", Label).update(f"{unlocked_count} Trilhas Ativas")
            self.query_one("#stat-tracks-sub", Label).update(f"{unlocked_count} de {len(ALL_TRACKS)} trilhas disponíveis")

            # Stat card 4: Resources / XP
            lvl, _, _, _, _ = self.progress.get_level_info()
            bonus = self.progress.get_streak_bonus_pct()
            self.query_one("#stat-xp-val", Label).update(f"{self.progress.xp} XP · Lv.{lvl}")
            self.query_one("#stat-xp-sub", Label).update(f"Streak {self.progress.streak} (+{bonus}% bônus)")
        except Exception:
            pass

    def _async_check_update(self) -> None:
        has_update, remote_ver = check_update_available()
        self.latest_version = remote_ver if has_update else ""
        if has_update:
            def show_update_badge():
                try:
                    lbl = self.query_one("#lbl-top-update", Label)
                    lbl.display = True
                    ver_text = f" ({remote_ver})" if remote_ver else ""
                    lbl.update(f"[bold #fb7185]🚀 Update{ver_text} (F6)[/]")
                except Exception:
                    pass
            self.call_from_thread(show_update_badge)

    def load_active_mission(self) -> None:
        if self._advance_timer is not None:
            self._advance_timer.stop()
            self._advance_timer = None
        track_id = self.progress.current_track_id
        mission_id = self.progress.current_mission_id
        self.current_mission = get_mission(track_id, mission_id) or ALL_TRACKS[0].missions[0]

        track = TRACKS_MAP.get(track_id)
        if track and self.current_mission:
            try:
                self.cursor_mission_idx = track.missions.index(self.current_mission)
            except ValueError:
                self.cursor_mission_idx = 0

        if self.current_mission.initial_setup:
            self.current_mission.initial_setup(self.state)

        self.show_tip = False
        self.show_solution = False
        self.tips_used = 0
        self.solution_used = False
        self.mission_start_time = time.time()
        self.render_mission_panel()
        self.print_mission_briefing()

    def print_mission_briefing(self) -> None:
        """Clear the terminal and show the current mission (AGENTS.md §9: lines 1-4, prompt on 5).

        Mission position, XP and the "what to do" hint live in the tab status badge and
        the input placeholder, so the numbered block stays exactly as specified.
        """
        m = self.current_mission
        if not m:
            return
        track = TRACKS_MAP.get(m.track_id)
        track_name = track.name if track else m.track_id
        try:
            log = self.query_one("#term-output-log", RichLog)
        except Exception:
            return
        log.clear()
        if self._ps_notice_pending and not self._awaiting_start:
            self._ps_notice_pending = False
            log.write(Panel(
                get_powershell_humor_message(),
                title="[bold #fbbf24]⚠️  PowerShell Easter Egg[/]",
                border_style="#fbbf24",
            ))
        log.write(f"[#64748b]1[/]  [#8a94b8]// DevOpsHero Lab - {escape(track_name)} Interactive Runtime[/]")
        log.write(f"[#64748b]2[/]  [#8a94b8]// Objetivo:[/] [bold white]{escape(m.objective)}[/]")
        log.write(f"[#64748b]3[/]  [#8a94b8]// Cenário: {escape(m.context)}[/]")
        log.write("[#64748b]4[/]")

    def render_mission_panel(self) -> None:
        if not self.current_mission:
            return
        m = self.current_mission
        track = TRACKS_MAP.get(m.track_id)
        track_name = track.name if track else m.track_id

        # Update legacy labels
        try:
            self.query_one("#lbl-mission-track", Label).update(f"// TRILHA: {track_name.upper()}")
            self.query_one("#lbl-mission-title", Label).update(m.title)
            self.query_one("#lbl-diff-badge", Label).update(m.difficulty.upper())
            self.query_one("#lbl-xp-badge", Label).update(f"+{m.xp} XP")
            self.query_one("#lbl-top-track-title", Label).update(f"devops/{m.track_id}")
        except Exception:
            pass

        # Panel border titles & subtitles
        try:
            mission_panel = self.query_one("#mission-panel")
            mission_panel.border_title = f" devops/{m.track_id} "
            mission_panel.border_subtitle = ""

            self.query_one("#panel-processes").border_title = " Processes "
            self.query_one("#panel-processes").border_subtitle = ""

            self.query_one("#panel-metadata").border_title = " Metadata "
            self.query_one("#panel-metadata").border_subtitle = ""

            self.query_one("#panel-clipboard").border_title = " Shortcuts "
            self.query_one("#panel-clipboard").border_subtitle = ""

            self.query_one("#dh-sidebar").border_title = " DevOpsHero "
            self.query_one("#dh-sidebar").border_subtitle = ""
        except Exception:
            pass

        # Update missions file tree in #box-missions-list
        try:
            tree_box = self.query_one("#box-missions-list", Vertical)
            all_m = track.missions if track else [m]
            labels = list(tree_box.query(Label))
            is_panel_focused = False
            try:
                is_panel_focused = self.query_one("#mission-panel").has_focus
            except Exception:
                pass

            for idx in range(max(10, len(all_m))):
                if idx < len(all_m):
                    mission_item = all_m[idx]
                    is_active = mission_item.id == m.id
                    is_cursor = idx == self.cursor_mission_idx and is_panel_focused
                    is_done = mission_item.id in self.progress.completed_missions
                    is_locked = False
                    if idx > 0 and not is_done and not is_active:
                        prev_item = all_m[idx - 1]
                        if prev_item.id not in self.progress.completed_missions and mission_item.id not in self.progress.completed_missions:
                            is_locked = True

                    if is_active:
                        prefix = "[bold #c4b5fd]📄[/]"
                        badge_markup = f"[bold #9e85ff]({idx + 1})[/]"
                        text_style = "bold #ffffff"
                        style_cls = "mission-file-item mission-file-active"
                        label_markup = f"  {prefix} [{text_style}]{mission_item.id}.sh[/]   {badge_markup}"
                    elif is_cursor:
                        prefix = "[bold #38bdf8]► 📄[/]"
                        text_style = "bold white"
                        style_cls = "mission-file-item mission-file-cursor"
                        label_markup = f"  {prefix} [{text_style}]{mission_item.id}.sh[/]"
                    elif is_done:
                        prefix = "[bold #10b981]✓ 📄[/]"
                        text_style = "bold #10b981"
                        style_cls = "mission-file-item mission-file-done"
                        label_markup = f"  {prefix} [{text_style}]{mission_item.id}.sh[/]"
                    elif is_locked:
                        prefix = "[dim #64748b]🔒[/]  "
                        text_style = "dim #64748b"
                        style_cls = "mission-file-item mission-file-locked"
                        label_markup = f"  {prefix} [{text_style}]{mission_item.id}.sh[/]"
                    else:
                        prefix = "[#94a3b8]📄[/]  "
                        text_style = "#cbd5e1"
                        style_cls = "mission-file-item"
                        label_markup = f"  {prefix} [{text_style}]{mission_item.id}.sh[/]"

                    if idx < len(labels):
                        lbl = labels[idx]
                        lbl.update(label_markup)
                        lbl.classes = style_cls
                        lbl.mission_id = mission_item.id
                        lbl.display = True
                else:
                    if idx < len(labels):
                        labels[idx].display = False
        except Exception:
            pass

        # Update Rules in processes box
        try:
            self.query_one("#box-rules", Static).update(
                "[bold #10b981]• Ninja:[/]     [white]<5s sem dicas[/] [dim #64748b](100% XP + Streak)[/]\n"
                "[bold #38bdf8]• Standard:[/]  [white]>5s de execução[/] [dim #64748b](70% de XP)[/]\n"
                "[bold #fbbf24]• Dica:[/]      [white]Reduz XP proporcionalmente[/]\n"
                "[bold #fb7185]• Gabarito:[/]  [white]Zera XP e quebra o streak[/]"
            )
        except Exception:
            pass

        # Update Metadata formatted text
        try:
            cur_time = time.strftime("%Y-%m-%d %H:%M:%S")
            meta_markup = (
                f"[bold #64748b]FileName:[/]       [bold #38bdf8]{m.id}.sh[/]\n"
                f"[bold #64748b]FileSize:[/]       [bold #10b981]+{m.xp} XP[/]\n"
                f"[bold #64748b]FileModifyDate:[/] [dim #94a3b8]{cur_time}[/]\n"
                f"[bold #64748b]Track:[/]          [bold #9e85ff]{track_name}[/]\n"
                f"[bold #64748b]Difficulty:[/]     [bold #fbbf24]{m.difficulty.upper()}[/]\n"
                f"[bold #10b981]🎯 Objetivo:[/]    [bold white]{m.objective}[/]\n"
                f"[bold #64748b]📖 Scenario:[/]    [dim #cbd5e1]{m.context}[/]"
            )
            self.query_one("#box-metadata-content", Static).update(meta_markup)
        except Exception:
            pass
            pass

        # Update XP Progress bar in tray
        try:
            xp_bar = self.query_one("#lab-xp-bar", ProgressBar)
            lvl, min_xp, next_xp, pct, _ = self.progress.get_level_info()
            xp_bar.progress = pct
        except Exception:
            pass

        # Terminal tab title
        try:
            if is_powershell():
                self.query_one("#lbl-term-tab-title", Label).update(f"🐚 {m.id}.ps1 (pwsh · em reabilitação 😉)")
                self.query_one("#lbl-term-status-badge", Label).update("PowerShell? · 80x24")
            else:
                self.query_one("#lbl-term-tab-title", Label).update(f"{m.id}.sh")
                pos = (track.missions.index(m) + 1) if track and m in track.missions else 1
                total = len(track.missions) if track else 1
                self.query_one("#lbl-term-status-badge", Label).update(
                    f"{pos}/{total} │ ⭐ +{m.xp} XP │ ● ONLINE"
                )
        except Exception:
            pass

        tip_box = self.query_one("#box-tip", Static)
        if self.show_tip:
            tip_box.display = True
            tip_box.update(f"💡 [bold #fbbf24]DICA:[/] {m.tip}")
        else:
            tip_box.display = False

        sol_box = self.query_one("#box-solution", Static)
        if self.show_solution:
            sol_box.display = True
            sol_box.update(f"👁️ [bold #fb7185]GABARITO:[/] [bold #00f2fe]{escape(m.solution)}[/]")
        else:
            sol_box.display = False

    def update_header_stats(self) -> None:
        self.update_console_home_stats()

    def get_devopshero_prompt(self, success: bool = True) -> str:
        arrow_color = "#10b981" if success else "#fb7185"
        cwd = self.state.linux.cwd.replace("/home/devops", "~")

        git_segment = ""
        if self.state.git.is_repo:
            branch = self.state.git.current_branch or "main"
            is_dirty = bool(self.state.git.staged_files or self.state.git.unstaged_files or self.state.git.untracked_files)
            dirty_sym = " [bold #fbbf24]✗[/]" if is_dirty else ""
            git_segment = f" [bold #00f2fe]git:([/][bold #fb7185]{branch}[/]{dirty_sym}[bold #00f2fe])[/]"
        elif "git" in self.state.linux.cwd:
            git_segment = " [bold #00f2fe]git:([/][bold #fb7185]main[/][bold #00f2fe])[/]"

        return f"[bold {arrow_color}]➜[/]  [bold #38bdf8]{cwd}[/]{git_segment} "

    def get_shell_prompt(self, success: bool = True) -> str:
        """Backward compatible prompt helper."""
        return self.get_devopshero_prompt(success)

    def update_prompt(self) -> None:
        prompt_markup = self.get_devopshero_prompt(self.last_command_success)
        self.query_one("#term-prompt", Label).update(f"[#64748b]5[/]  {prompt_markup}")

    def action_command_palette(self) -> None:
        """Activate quick command palette or search."""
        try:
            inp = self.query_one("#term-input", Input)
            inp.focus()
        except Exception:
            pass

    @on(Input.Submitted, "#term-input")
    def handle_terminal_input(self, event: Input.Submitted) -> None:
        cmd_text = event.value.strip()
        inp = self.query_one("#term-input", Input)
        inp.value = ""

        if not cmd_text:
            return

        self.progress.command_history.append(cmd_text)
        log = self.query_one("#term-output-log", RichLog)

        prompt_markup = self.get_devopshero_prompt(self.last_command_success)
        log.write(f"{prompt_markup}[bold #ffffff]{escape(cmd_text)}[/]")

        lower_cmd = cmd_text.lower()
        if lower_cmd in ("console", "home", "dh", "dashboard"):
            self.last_command_success = True
            self.switch_view("console_home")
            log.write("[bold #38bdf8]➔ Alternando para Console Home (DevOpsHero Dashboard)...[/]")
            self.update_prompt()
            return
        elif lower_cmd == "help":
            self.last_command_success = True
            log.write(
                "[bold yellow]Comandos de apoio do DevOpsHeroCLI (Console Home):[/]\n"
                "  [bold cyan]home[/] / [bold cyan]console[/] - Abre o Console Home Dashboard (F2)\n"
                "  [bold cyan]dica[/]          - Revela a dica da missão atual (F3)\n"
                "  [bold cyan]solucao[/]       - Revela o comando gabarito da missão (F4 - zera streak)\n"
                "  [bold cyan]trilhas[/]       - Escolhe ou troca de trilha (Ctrl+T)\n"
                "  [bold cyan]simulado[/]      - Abre os simulados AWS e Datadog (F7)\n"
                "  [bold cyan]reset[/]         - Restaura o ambiente da missão atual para o estado inicial\n"
                "  [bold cyan]clear[/]         - Limpa a tela do terminal (Ctrl+L)\n"
                "  [bold cyan]stats[/]         - Mostra seu perfil, XP e conquistas\n"
                "  [bold cyan]proxima[/]       - Pula para a próxima missão\n"
            )
            self.update_prompt()
            return
        elif lower_cmd in ["dica", "hint"]:
            self.last_command_success = True
            self.action_toggle_tip()
            self.update_prompt()
            return
        elif lower_cmd in ["solucao", "solution", "gabarito"]:
            self.last_command_success = True
            self.action_solution()
            self.update_prompt()
            return
        elif lower_cmd in ["trilhas", "tracks"]:
            self.last_command_success = True
            self.action_open_tracks()
            self.update_prompt()
            return
        elif lower_cmd in ["simulado", "simulados", "exam", "exams"]:
            self.last_command_success = True
            self.action_open_exams()
            self.update_prompt()
            return
        elif lower_cmd == "reset":
            self.last_command_success = True
            self.action_reset_lab()
            self.update_prompt()
            return
        elif lower_cmd in ("clear", "cls"):
            self.last_command_success = True
            self.action_clear_screen()
            self.update_prompt()
            return
        elif lower_cmd in ["stats", "perfil"]:
            self.last_command_success = True
            self.show_user_stats(log)
            self.update_prompt()
            return
        elif lower_cmd in ["proxima", "next"]:
            self.last_command_success = True
            self.advance_to_next_mission()
            self.update_prompt()
            return

        # Execute in simulated engine
        output = self.executor.execute_command_string(cmd_text)
        if output:
            try:
                log.write(output)
            except Exception:
                log.write(Text(output))
            low_out = output.lower()
            if "command not found" in low_out or "error" in low_out or "fatal" in low_out:
                self.last_command_success = False
            else:
                self.last_command_success = True
        else:
            self.last_command_success = True

        self.update_prompt()

        if self.current_mission and self.current_mission.check_completion:
            completed, _ = self.current_mission.check_completion(self.state, cmd_text, output)
            if completed:
                elapsed = max(0.1, round(time.time() - self.mission_start_time, 1))
                award = self.progress.award_mission(
                    self.current_mission,
                    elapsed_seconds=elapsed,
                    tips_used=self.tips_used,
                    solution_used=self.solution_used,
                )
                self.update_header_stats()

                self.bell()
                log.write("")
                log.write("[bold #10b981]╭─────────────────────────────────────────────────────────────────╮[/]")
                log.write("[bold #10b981]│[/] [bold #ffffff]🎉 PARABÉNS! MISSÃO CONCLUÍDA COM SUCESSO![/]")
                log.write(f"[bold #10b981]│[/] [bold #ffd60a]+{award.xp} XP Conquistados![/] · {award.tier_name}")
                log.write(f"[bold #10b981]│[/] ⏱️ [bold cyan]Tempo:[/] {elapsed}s  │  💡 [bold yellow]Dicas:[/] {self.tips_used}  │  🔥 [bold #ff453a]Streak:[/] {self.progress.streak} (+{award.streak_bonus_pct}%)")
                if award.is_ninja:
                    log.write("[bold #10b981]│[/] [bold #10b981]⚡ 100% DOS PONTOS! Executado em <5s sem dicas![/]")
                elif self.tips_used > 0:
                    log.write(f"[bold #10b981]│[/] [dim yellow]⚠️ Dicas utilizadas: Pontuação reduzida ({int(award.factor*100)}% de XP).[/]")
                elif elapsed > 5.0:
                    log.write("[bold #10b981]│[/] [dim]ℹ️ Tempo > 5s: 70% de XP.[/]")
                log.write("[bold #10b981]╰─────────────────────────────────────────────────────────────────╯[/]")
                log.write("[dim]Avançando para a próxima missão...[/]\n")

                self._advance_timer = self.set_timer(
                    2.2, functools.partial(self.advance_to_next_mission, just_completed=True)
                )

    def advance_to_next_mission(self, just_completed: bool = False) -> None:
        self._advance_timer = None
        if not self.current_mission:
            return
        next_step = get_next_mission(
            self.current_mission.track_id,
            self.current_mission.id,
            completed_missions=self.progress.completed_missions,
        )
        if next_step:
            t_id, m_id = next_step
            if t_id != self.current_mission.track_id:
                next_t = TRACKS_MAP.get(t_id)
                if next_t and not self.progress.is_track_unlocked(next_t):
                    log = self.query_one("#term-output-log", RichLog)
                    log.write(f"\n[bold gold1]🎉 Trilha {self.current_mission.track_id.upper()} concluída com sucesso![/]")
                    log.write(f"[bold #f87171]🔒 A próxima trilha ({next_t.name}) requer {next_t.required_seniority} ({next_t.required_xp} XP).[/]")
                    log.write(f"[dim]Você possui {self.progress.xp} XP. Complete outras missões para elevar seu nível![/]\n")
                    return

            prev = self.current_mission
            self.progress.current_track_id = t_id
            self.progress.current_mission_id = m_id
            self.progress.save()
            self.load_active_mission()
            if just_completed:
                self.notify(
                    f"{prev.title} · {self.progress.xp} XP no total",
                    title="✓ Missão concluída",
                    markup=False,
                )
        else:
            log = self.query_one("#term-output-log", RichLog)
            log.write("[bold gold1]🏆 PARABÉNS! VOCÊ COMPLETOU TODAS AS MISSÕES DO DEVOPSHEROCLI![/]")

    def show_user_stats(self, log: RichLog) -> None:
        lvl, title, icon, min_xp, next_xp = self.progress.get_level_info()
        completed = len(self.progress.completed_missions)
        total = sum(len(t.missions) for t in ALL_TRACKS)
        log.write(
            f"[bold cyan]Perfil DevOps do Usuário (DevOpsHero Runtime):[/]\n"
            f"  {icon} [bold]{title}[/]\n"
            f"  ⭐ XP Total: {self.progress.xp} XP\n"
            f"  🔥 Streak Atual: {self.progress.streak} (Recorde: {self.progress.max_streak})\n"
            f"  ✅ Missões Concluídas: {completed} / {total}\n"
        )

    def update_sidebar_styles(self) -> None:
        is_sidebar_focused = False
        try:
            is_sidebar_focused = self.query_one("#dh-sidebar").has_focus
        except Exception:
            pass

        for idx, (item_id, item_type, target_val, label_text) in enumerate(SIDEBAR_ITEMS):
            try:
                lbl = self.query_one(f"#{item_id}", Label)
                is_active = False
                if item_type == "view":
                    is_active = self.current_view == target_val
                elif item_type == "track":
                    is_active = self.progress.current_track_id == target_val and self.current_view == "terminal_lab"

                is_cursor = idx == self.cursor_sidebar_idx and is_sidebar_focused

                if is_active:
                    lbl.classes = "sidebar-nav-item sidebar-active"
                    lbl.update(f"[bold #00f2fe]❯ {label_text}[/]")
                elif is_cursor:
                    lbl.classes = "sidebar-nav-item sidebar-cursor"
                    lbl.update(f"[bold #38bdf8]► {label_text}[/]")
                else:
                    lbl.classes = "sidebar-nav-item"
                    lbl.update(f"  [#cbd5e1]{label_text}[/]")
            except Exception:
                pass

    def cursor_prev_mission(self) -> None:
        track = TRACKS_MAP.get(self.progress.current_track_id)
        if not track or not track.missions:
            return
        self.cursor_mission_idx = max(0, self.cursor_mission_idx - 1)
        self.render_mission_panel()

    def cursor_next_mission(self) -> None:
        track = TRACKS_MAP.get(self.progress.current_track_id)
        if not track or not track.missions:
            return
        self.cursor_mission_idx = min(len(track.missions) - 1, self.cursor_mission_idx + 1)
        self.render_mission_panel()

    def select_cursor_mission(self) -> None:
        track = TRACKS_MAP.get(self.progress.current_track_id)
        if not track or not track.missions:
            return
        if 0 <= self.cursor_mission_idx < len(track.missions):
            m = track.missions[self.cursor_mission_idx]
            self.select_mission_by_id(m.id)

    def cursor_prev_sidebar(self) -> None:
        self.cursor_sidebar_idx = max(0, self.cursor_sidebar_idx - 1)
        self.update_sidebar_styles()

    def cursor_next_sidebar(self) -> None:
        self.cursor_sidebar_idx = min(len(SIDEBAR_ITEMS) - 1, self.cursor_sidebar_idx + 1)
        self.update_sidebar_styles()

    def select_cursor_sidebar(self) -> None:
        if 0 <= self.cursor_sidebar_idx < len(SIDEBAR_ITEMS):
            item_id, item_type, target_val, label = SIDEBAR_ITEMS[self.cursor_sidebar_idx]
            if item_type == "view":
                self.switch_view(target_val)
            elif item_type == "track":
                self.select_track_by_id(target_val)
            elif item_type == "action":
                getattr(self, f"action_{target_val}")()

    def activate_sidebar_item(self, target_id: str) -> None:
        for idx, (item_id, item_type, target_val, label) in enumerate(SIDEBAR_ITEMS):
            if target_id == item_id:
                self.cursor_sidebar_idx = idx
                if item_type == "view":
                    self.switch_view(target_val)
                elif item_type == "track":
                    self.select_track_by_id(target_val)
                elif item_type == "action":
                    getattr(self, f"action_{target_val}")()
                return

    # Actions & Buttons
    def action_tracks(self) -> None:
        if self.current_view == "console_home":
            self.switch_view("terminal_lab")
        else:
            self.switch_view("console_home")

    def action_open_exams(self) -> None:
        """Open the simulado picker (F7, sidebar or the `simulado` command)."""
        if isinstance(self.screen, (ExamPickerModal, ExamScreen)):
            return
        self.push_screen(ExamPickerModal(self.progress), self._on_exam_picked)

    def _on_exam_picked(self, result) -> None:
        if result:
            exam_id, full = result
            self.push_screen(ExamScreen(self.progress, exam_id, full), self._on_exam_closed)

    def _on_exam_closed(self, _result=None) -> None:
        try:
            self.query_one("#term-input", Input).focus()
        except Exception:
            pass

    def action_open_tracks(self) -> None:
        """Open the "Por onde começar" track picker."""
        if isinstance(self.screen, TracksModal):
            return
        self.push_screen(TracksModal(self.progress), self._on_track_picked)

    def _on_track_picked(self, result) -> None:
        first_start = self._awaiting_start
        self._awaiting_start = False
        started = False
        if result:
            track_id, mission_id = result
            started = self.start_track(track_id, mission_id)
        if first_start and self._ps_notice_pending:
            self.print_mission_briefing()
        if self.current_view == "terminal_lab" or started:
            try:
                self.query_one("#term-input", Input).focus()
            except Exception:
                pass

    def action_toggle_tip(self) -> None:
        self.show_tip = not self.show_tip
        if self.show_tip:
            self.tips_used += 1
            log = self.query_one("#term-output-log", RichLog)
            log.write(f"[dim yellow]💡 Dica revelada (Uso #{self.tips_used})! Atenção: o uso de dicas reduz o XP da missão.[/]")
        self.render_mission_panel()

    def action_solution(self) -> None:
        self.show_solution = True
        self.solution_used = True
        self.progress.break_streak()
        self.update_header_stats()
        self.render_mission_panel()
        log = self.query_one("#term-output-log", RichLog)
        log.write("[bold #ff3b30]👁️ Gabarito revelado![/] [dim yellow]O XP desta missão foi zerado e o streak resetado.[/]")

    def action_reset_lab(self) -> None:
        self.state.reset_all()
        if self.current_mission and self.current_mission.initial_setup:
            self.current_mission.initial_setup(self.state)
        self.mission_start_time = time.time()
        self.tips_used = 0
        self.solution_used = False
        log = self.query_one("#term-output-log", RichLog)
        log.write("[bold #10b981]🧹 Ambiente simulado restaurado para o estado inicial. Cronômetro zerado![/]")

    def action_clear_screen(self) -> None:
        log = self.query_one("#term-output-log", RichLog)
        log.clear()

    @on(Button.Pressed, "#btn-tracks")
    def on_btn_tracks(self) -> None:
        self.action_tracks()

    @on(Button.Pressed, "#btn-update")
    def on_btn_update(self) -> None:
        self.action_check_update()

    def action_check_update(self) -> None:
        self.push_screen(AppUpdateModal(getattr(self, "latest_version", "")))

    @on(Button.Pressed, "#btn-tip")
    def on_btn_tip(self) -> None:
        self.action_toggle_tip()

    @on(Button.Pressed, "#btn-solution")
    def on_btn_solution(self) -> None:
        self.action_solution()

    @on(Button.Pressed, "#btn-reset")
    def on_btn_reset(self) -> None:
        self.action_reset_lab()

    @on(Button.Pressed, "#nav-console-home")
    def on_nav_console_home(self) -> None:
        self.switch_view("console_home")

    @on(Button.Pressed, "#nav-terminal-lab")
    def on_nav_terminal_lab(self) -> None:
        self.switch_view("terminal_lab")

    @on(Button.Pressed, "#btn-hero-action")
    def on_btn_hero_action(self) -> None:
        self.switch_view("terminal_lab")

    @on(Button.Pressed, "#nav-track-linux")
    @on(Button.Pressed, "#card-track-linux")
    @on(Button.Pressed, "#pill-filter-linux")
    def on_select_linux(self) -> None:
        self.select_track_by_id("linux")

    @on(Button.Pressed, "#nav-track-docker")
    @on(Button.Pressed, "#card-track-docker")
    @on(Button.Pressed, "#pill-filter-docker")
    def on_select_docker(self) -> None:
        self.select_track_by_id("docker")

    @on(Button.Pressed, "#nav-track-k8s")
    @on(Button.Pressed, "#card-track-k8s")
    @on(Button.Pressed, "#pill-filter-k8s")
    def on_select_k8s(self) -> None:
        self.select_track_by_id("k8s")

    @on(Button.Pressed, "#nav-track-git")
    @on(Button.Pressed, "#card-track-git")
    def on_select_git(self) -> None:
        self.select_track_by_id("git")

    @on(Button.Pressed, "#nav-track-aws")
    @on(Button.Pressed, "#card-track-aws")
    @on(Button.Pressed, "#pill-filter-aws")
    def on_select_aws(self) -> None:
        self.select_track_by_id("aws")

    @on(Button.Pressed, "#nav-track-terraform")
    @on(Button.Pressed, "#card-track-terraform")
    @on(Button.Pressed, "#pill-filter-terraform")
    def on_select_terraform(self) -> None:
        self.select_track_by_id("terraform")

    @on(Button.Pressed, "#nav-track-datadog")
    @on(Button.Pressed, "#card-track-datadog")
    @on(Button.Pressed, "#pill-filter-datadog")
    def on_select_datadog(self) -> None:
        self.select_track_by_id("datadog")

    @on(Button.Pressed)
    def on_mission_item_click(self, event: Button.Pressed) -> None:
        m_id = getattr(event.button, "mission_id", None)
        if m_id:
            self.select_mission_by_id(m_id)
            return
        btn_id = event.button.id or ""
        if btn_id.startswith("btn-m-") and not btn_id.startswith("btn-m-slot-"):
            m_id = btn_id.replace("btn-m-", "")
            self.select_mission_by_id(m_id)

    def on_click(self, event: events.Click) -> None:
        widget = getattr(event, "widget", None) or getattr(event, "control", None)
        curr = widget
        while curr and curr != self:
            c_id = getattr(curr, "id", "") or ""
            if c_id in ("term-prompt", "term-input-container", "lbl-term-tab-title"):
                try:
                    self.query_one("#term-input", Input).focus()
                    event.stop()
                    return
                except Exception:
                    pass
            elif c_id == "lbl-top-view-title":
                self.action_tracks()
                event.stop()
                return
            elif c_id in ("lbl-top-search", "top-command-palette", "lbl-mission-search"):
                self.action_command_palette()
                event.stop()
                return
            elif c_id == "lbl-top-update":
                self.action_check_update()
                event.stop()
                return
            curr = getattr(curr, "parent", None)


def launch_app():
    app = DevOpsHeroApp()
    app.run()


if __name__ == "__main__":
    launch_app()
