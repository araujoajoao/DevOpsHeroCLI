import SwiftUI
#if canImport(UIKit)
import UIKit
#endif

/// ExamsView - Simulados (multiple-choice practice exams)
/// 100% Parity with devopshero-mobile/src/screens/ExamsScreen.tsx and devopsherocli/exam_screens.py:
/// list of simulados -> one question at a time with explanation -> result by domain.
public struct ExamsView: View {
    @ObservedObject var viewModel: DevOpsHeroViewModel

    private enum Stage { case list, quiz, result }

    @State private var stage: Stage = .list
    @State private var exam: ExamInfo = ExamCatalog.exams[0]
    @State private var full: Bool = true
    @State private var questions: [ExamQuestion] = []
    @State private var index: Int = 0
    @State private var chosen: [String] = []
    @State private var answers: [Int: [String]] = [:]
    @State private var lang: ExamLang = .pt
    @State private var isRecord: Bool = false

    private let green = ThemeColors.mintGreen
    private let coral = ThemeColors.coral
    private let amber = ThemeColors.amber
    private let lilac = ThemeColors.lilac

    public init(viewModel: DevOpsHeroViewModel) {
        self.viewModel = viewModel
    }

    private var mode: ThemeMode { viewModel.themeMode }
    private var isDark: Bool { mode == .dark }
    private var correct: Int {
        answers.filter { questions.indices.contains($0.key) && questions[$0.key].isRight($0.value) }.count
    }

    public var body: some View {
        Group {
            switch stage {
            case .list: listStage
            case .quiz: quizStage
            case .result: resultStage
            }
        }
        .onChange(of: stage) { _, newValue in
            withAnimation(.spring(response: 0.35, dampingFraction: 0.8)) {
                viewModel.examRunActive = newValue != .list
            }
        }
        .onDisappear { viewModel.examRunActive = false }
    }

    // MARK: - Shared pieces

    private func topBar(title: String, onClose: @escaping () -> Void, closeLabel: String, @ViewBuilder trailing: () -> some View) -> some View {
        HStack {
            Button(action: onClose) {
                Image(systemName: "xmark")
                    .font(.system(size: 18, weight: .bold))
                    .foregroundColor(isDark ? Color(red: 0.647, green: 0.706, blue: 0.988) : Color(red: 0.278, green: 0.333, blue: 0.412))
                    .frame(width: 44, height: 44, alignment: .leading)
            }
            .buttonStyle(.plain)
            .accessibilityLabel(closeLabel)
            Spacer()
            Text(title)
                .font(.system(size: 17, weight: .bold, design: .monospaced))
                .foregroundColor(ThemeColors.textMain(for: mode))
            Spacer()
            trailing()
        }
        .padding(.horizontal, 20)
        .frame(height: 52)
    }

    private var langToggle: some View {
        Button {
            haptic()
            lang = lang == .pt ? .en : .pt
        } label: {
            Text(lang == .pt ? "PT" : "EN")
                .font(.system(size: 13, weight: .heavy, design: .monospaced))
                .foregroundColor(lilac)
                .frame(minWidth: 44, minHeight: 44)
                .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(ThemeColors.cardSubtle(for: mode)))
                .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).stroke(ThemeColors.border(for: mode), lineWidth: 1))
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Alternar idioma")
    }

    private func progressBar(_ ratio: Double, color: Color? = nil) -> some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(isDark ? Color.white.opacity(0.10) : Color.black.opacity(0.08))
                Capsule().fill(color ?? lilac).frame(width: geo.size.width * min(max(ratio, 0), 1))
            }
        }
        .frame(height: 5)
    }

    private func caption(_ text: String, color: Color? = nil) -> some View {
        Text(text)
            .font(.system(size: 11.5, weight: .bold, design: .monospaced))
            .foregroundColor(color ?? ThemeColors.textMuted(for: mode))
    }

    private func pill(_ text: String, color: Color) -> some View {
        Text(text)
            .font(.system(size: 12.5, weight: .heavy, design: .monospaced))
            .foregroundColor(color)
            .padding(.horizontal, 12)
            .padding(.vertical, 5)
            .background(Capsule().fill(color.opacity(0.12)))
            .overlay(Capsule().stroke(color, lineWidth: 1))
    }

    private func primaryButton(_ title: String, enabled: Bool = true, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(title)
                .font(.system(size: 14, weight: .heavy, design: .monospaced))
                .foregroundColor(enabled ? Color(red: 0.075, green: 0.086, blue: 0.153) : ThemeColors.textMuted(for: mode))
                .frame(maxWidth: .infinity, minHeight: 54)
                .background(
                    RoundedRectangle(cornerRadius: 16, style: .continuous)
                        .fill(enabled ? lilac : ThemeColors.cardSubtle(for: mode))
                )
                .shadow(color: enabled ? lilac.opacity(0.45) : .clear, radius: 12, x: 0, y: 4)
        }
        .buttonStyle(.plain)
        .disabled(!enabled)
    }

    // MARK: - List

    private var listStage: some View {
        VStack(spacing: 0) {
            topBar(title: "Simulados", onClose: { haptic(); viewModel.activeTab = .home }, closeLabel: "Voltar para tela inicial") {
                Button {
                    haptic()
                    viewModel.themeMode = isDark ? .light : .dark
                } label: {
                    Text(isDark ? "☀️" : "🌙").font(.system(size: 18)).frame(width: 44, height: 44, alignment: .trailing)
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Alternar tema")
            }
            ScrollView(showsIndicators: false) {
                VStack(alignment: .leading, spacing: 14) {
                    Text("Prepare-se para a certificação")
                        .font(.system(size: 24, weight: .heavy, design: .monospaced))
                        .foregroundColor(ThemeColors.textMain(for: mode))
                        .fixedSize(horizontal: false, vertical: true)
                    Text("Questões de múltipla escolha com gabarito comentado, em português ou inglês. O simulado completo segue a ordem do banco; o treino rápido sorteia \(ExamCatalog.quickSize) questões. Aprovação com \(ExamCatalog.passPct)%.")
                        .font(.system(size: 13.5))
                        .foregroundColor(ThemeColors.textMuted(for: mode))
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.bottom, 4)
                    ForEach(ExamCatalog.exams) { info in
                        examCard(info)
                    }
                }
                .padding(.horizontal, 20)
                .padding(.top, 10)
                .padding(.bottom, 24)
            }
        }
    }

    private func examCard(_ info: ExamInfo) -> some View {
        let total = ExamCatalog.questions(info.id).count
        let best = viewModel.examBestScores[info.id]
        let passed = (best ?? 0) >= ExamCatalog.passPct
        return VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 12) {
                Text(info.icon)
                    .font(.system(size: 18))
                    .frame(width: 34, height: 34)
                    .background(RoundedRectangle(cornerRadius: 10, style: .continuous).fill(isDark ? Color(red: 0.118, green: 0.141, blue: 0.243) : .white))
                VStack(alignment: .leading, spacing: 2) {
                    Text(info.name)
                        .font(.system(size: 16, weight: .heavy, design: .monospaced))
                        .foregroundColor(ThemeColors.textMain(for: mode))
                    Text(info.code)
                        .font(.system(size: 11, weight: .bold, design: .monospaced))
                        .foregroundColor(info.color)
                }
                Spacer(minLength: 0)
            }
            .padding(.bottom, 14)
            HStack {
                caption("\(total) QUESTÕES · \(ExamCatalog.domainCount(info.id)) DOMÍNIOS")
                Spacer()
                caption(best.map { "MELHOR \($0)%" } ?? "NÃO INICIADO",
                        color: best == nil ? nil : (passed ? green : amber))
            }
            progressBar(Double(best ?? 0) / 100, color: best != nil && passed ? green : lilac)
                .padding(.top, 8)
            HStack(spacing: 10) {
                Button { startRun(info, full: true) } label: {
                    Text("▶ COMPLETO")
                        .font(.system(size: 13, weight: .heavy, design: .monospaced))
                        .foregroundColor(Color(red: 0.075, green: 0.086, blue: 0.153))
                        .frame(maxWidth: .infinity, minHeight: 44)
                        .background(RoundedRectangle(cornerRadius: 14, style: .continuous).fill(lilac))
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Simulado completo \(info.name)")
                Button { startRun(info, full: false) } label: {
                    Text("⚡ RÁPIDO · \(ExamCatalog.quickSize)")
                        .font(.system(size: 13, weight: .heavy, design: .monospaced))
                        .foregroundColor(ThemeColors.textMain(for: mode))
                        .frame(maxWidth: .infinity, minHeight: 44)
                        .background(RoundedRectangle(cornerRadius: 14, style: .continuous).fill(ThemeColors.cardSubtle(for: mode)))
                        .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).stroke(ThemeColors.border(for: mode), lineWidth: 1))
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Treino rápido \(info.name)")
            }
            .padding(.top, 16)
        }
        .padding(16)
        .background(RoundedRectangle(cornerRadius: 18, style: .continuous).fill(ThemeColors.cardBackground(for: mode)))
        .overlay(RoundedRectangle(cornerRadius: 18, style: .continuous).stroke(ThemeColors.border(for: mode), lineWidth: 1.2))
    }

    // MARK: - Quiz

    @ViewBuilder
    private var quizStage: some View {
        if questions.indices.contains(index) {
            let q = questions[index]
            let answered = answers[index] != nil
            let ok = answers[index].map { q.isRight($0) } ?? false
            let last = index + 1 >= questions.count
            VStack(spacing: 0) {
                topBar(title: "Simulado", onClose: leaveRun, closeLabel: "Sair do simulado") { langToggle }
                ScrollViewReader { proxy in
                    ScrollView(showsIndicators: false) {
                        VStack(alignment: .leading, spacing: 0) {
                            HStack(alignment: .center) {
                                Text(exam.name)
                                    .font(.system(size: 18, weight: .heavy, design: .monospaced))
                                    .foregroundColor(ThemeColors.textMain(for: mode))
                                    .id("top")
                                Spacer()
                                Text(full ? "COMPLETO" : "RÁPIDO · \(ExamCatalog.quickSize)")
                                    .font(.system(size: 11, weight: .heavy, design: .monospaced))
                                    .foregroundColor(lilac)
                                    .padding(.horizontal, 8)
                                    .padding(.vertical, 4)
                                    .overlay(RoundedRectangle(cornerRadius: 8, style: .continuous).stroke(lilac.opacity(0.45), lineWidth: 1))
                            }
                            HStack {
                                caption("QUESTÃO \(index + 1)/\(questions.count)")
                                Spacer()
                                caption("✓ \(correct) de \(answers.count)", color: green)
                            }
                            .padding(.top, 14)
                            progressBar(Double(answers.count) / Double(max(questions.count, 1)))
                                .padding(.top, 8)

                            Text(q.domain(lang))
                                .font(.system(size: 12.5, weight: .bold, design: .monospaced))
                                .foregroundColor(lilac)
                                .padding(.top, 20)
                            Text(q.text(lang))
                                .font(.system(size: 16.5, weight: .bold))
                                .foregroundColor(ThemeColors.textMain(for: mode))
                                .fixedSize(horizontal: false, vertical: true)
                                .padding(.top, 8)
                            Text(q.needed > 1 ? "Escolha \(q.needed) alternativas" : "Escolha 1 alternativa")
                                .font(.system(size: 12.5, weight: .bold, design: .monospaced))
                                .foregroundColor(q.needed > 1 ? amber : ThemeColors.textMuted(for: mode))
                                .padding(.top, 12)

                            VStack(spacing: 10) {
                                ForEach(q.letters, id: \.self) { letter in
                                    optionRow(q, letter: letter, answered: answered)
                                }
                            }
                            .padding(.top, 14)

                            if answered {
                                VStack(alignment: .leading, spacing: 10) {
                                    HStack {
                                        pill(ok ? "Excelente!" : "Almost there..", color: ok ? green : coral)
                                        Spacer()
                                        if !ok {
                                            HStack(spacing: 4) {
                                                caption("RESPOSTA:")
                                                caption(q.answer.joined(separator: ", "), color: green)
                                            }
                                        }
                                    }
                                    Text(q.explanation(lang))
                                        .font(.system(size: 14))
                                        .foregroundColor(ThemeColors.textMain(for: mode).opacity(0.85))
                                        .fixedSize(horizontal: false, vertical: true)
                                }
                                .padding(16)
                                .background(RoundedRectangle(cornerRadius: 18, style: .continuous).fill(ThemeColors.cardSubtle(for: mode)))
                                .overlay(RoundedRectangle(cornerRadius: 18, style: .continuous).stroke(ok ? green : coral, lineWidth: 1.2))
                                .padding(.top, 16)
                                .id("feedback")
                            }
                        }
                        .padding(.horizontal, 20)
                        .padding(.top, 10)
                        .padding(.bottom, 24)
                    }
                    .onChange(of: answers.count) { _, _ in
                        withAnimation { proxy.scrollTo("feedback", anchor: .bottom) }
                    }
                    .onChange(of: index) { _, _ in
                        proxy.scrollTo("top", anchor: .top)
                    }
                }
                Group {
                    if answered {
                        primaryButton(last ? "VER RESULTADO ➔" : "PRÓXIMA QUESTÃO ➔", action: next)
                    } else {
                        let ready = chosen.count == q.needed
                        primaryButton(ready ? "VERIFICAR RESPOSTA ↵" : "toque nas alternativas", enabled: ready, action: confirm)
                    }
                }
                .padding(.horizontal, 20)
                .padding(.top, 10)
                .padding(.bottom, 8)
            }
        }
    }

    private func optionRow(_ q: ExamQuestion, letter: String, answered: Bool) -> some View {
        let picked = (answers[index] ?? chosen).contains(letter)
        let isKey = q.answer.contains(letter)
        var border = ThemeColors.border(for: mode)
        var badgeFill: Color = isDark ? Color(red: 0.118, green: 0.141, blue: 0.243) : .white
        var badgeText = ThemeColors.textMuted(for: mode)
        var mark: String? = nil
        var dim = false
        if !answered && picked {
            border = lilac; badgeFill = lilac; badgeText = Color(red: 0.075, green: 0.086, blue: 0.153)
        } else if answered && isKey {
            border = green; badgeFill = green; badgeText = Color(red: 0.075, green: 0.086, blue: 0.153); mark = "checkmark"
        } else if answered && picked {
            border = coral; badgeFill = coral; badgeText = Color(red: 0.075, green: 0.086, blue: 0.153); mark = "xmark"
        } else if answered {
            dim = true
        }
        return Button { toggle(letter, q: q) } label: {
            HStack(spacing: 12) {
                Text(letter)
                    .font(.system(size: 13, weight: .heavy, design: .monospaced))
                    .foregroundColor(badgeText)
                    .frame(width: 28, height: 28)
                    .background(RoundedRectangle(cornerRadius: 8, style: .continuous).fill(badgeFill))
                Text(q.option(letter, lang))
                    .font(.system(size: 14.5))
                    .foregroundColor(ThemeColors.textMain(for: mode).opacity(0.9))
                    .multilineTextAlignment(.leading)
                    .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
                if let mark {
                    Image(systemName: mark)
                        .font(.system(size: 15, weight: .heavy))
                        .foregroundColor(mark == "checkmark" ? green : coral)
                }
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 10)
            .frame(maxWidth: .infinity, minHeight: 52, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 14, style: .continuous).fill(ThemeColors.cardBackground(for: mode)))
            .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).stroke(border, lineWidth: 1.5))
            .opacity(dim ? 0.55 : 1)
        }
        .buttonStyle(.plain)
        .disabled(answered)
        .accessibilityAddTraits(picked ? .isSelected : [])
    }

    // MARK: - Result

    private var resultStage: some View {
        let pctValue = ExamCatalog.pct(correct, questions.count)
        let passed = pctValue >= ExamCatalog.passPct
        return VStack(spacing: 0) {
            topBar(title: "Resultado", onClose: leaveRun, closeLabel: "Voltar aos simulados") { langToggle }
            ScrollView(showsIndicators: false) {
                VStack(alignment: .leading, spacing: 0) {
                    Text(exam.name)
                        .font(.system(size: 22, weight: .heavy, design: .monospaced))
                        .foregroundColor(ThemeColors.textMain(for: mode))
                        .padding(.top, 8)
                    caption(full ? "SIMULADO COMPLETO" : "TREINO RÁPIDO")
                        .padding(.bottom, 18)
                    VStack(spacing: 10) {
                        Text("\(pctValue)%")
                            .font(.system(size: 44, weight: .heavy, design: .monospaced))
                            .foregroundColor(ThemeColors.textMain(for: mode))
                        pill(passed ? "APROVADO" : "REPROVADO", color: passed ? green : coral)
                        Text("\(correct) de \(questions.count) certas · aprovação com \(ExamCatalog.passPct)%")
                            .font(.system(size: 13, design: .monospaced))
                            .foregroundColor(ThemeColors.textMuted(for: mode))
                            .multilineTextAlignment(.center)
                        if isRecord {
                            Text("★ novo recorde")
                                .font(.system(size: 13, weight: .heavy, design: .monospaced))
                                .foregroundColor(amber)
                        }
                    }
                    .frame(maxWidth: .infinity)
                    .padding(20)
                    .background(RoundedRectangle(cornerRadius: 18, style: .continuous).fill(ThemeColors.cardBackground(for: mode)))
                    .overlay(RoundedRectangle(cornerRadius: 18, style: .continuous).stroke(passed ? green : coral, lineWidth: 1.5))

                    caption("ACERTOS POR DOMÍNIO")
                        .padding(.top, 22)
                        .padding(.bottom, 10)
                    ForEach(Array(ExamCatalog.byDomain(questions, answers: answers, lang: lang).enumerated()), id: \.offset) { _, row in
                        let p = ExamCatalog.pct(row.1, row.2)
                        let color = p >= ExamCatalog.passPct ? green : (p >= 50 ? amber : coral)
                        VStack(alignment: .leading, spacing: 8) {
                            HStack(alignment: .top) {
                                Text(row.0)
                                    .font(.system(size: 13))
                                    .foregroundColor(ThemeColors.textMain(for: mode).opacity(0.85))
                                    .fixedSize(horizontal: false, vertical: true)
                                Spacer()
                                Text("\(p)% (\(row.1)/\(row.2))")
                                    .font(.system(size: 12.5, weight: .heavy, design: .monospaced))
                                    .foregroundColor(color)
                            }
                            progressBar(Double(p) / 100, color: color)
                        }
                        .padding(12)
                        .background(RoundedRectangle(cornerRadius: 14, style: .continuous).fill(ThemeColors.cardBackground(for: mode)))
                        .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).stroke(ThemeColors.border(for: mode), lineWidth: 1))
                        .padding(.bottom, 10)
                    }
                    if !full {
                        Text("O treino rápido não altera o seu melhor resultado; ele conta só no simulado completo.")
                            .font(.system(size: 13.5))
                            .foregroundColor(ThemeColors.textMuted(for: mode))
                            .fixedSize(horizontal: false, vertical: true)
                            .padding(.top, 8)
                    }
                }
                .padding(.horizontal, 20)
                .padding(.top, 10)
                .padding(.bottom, 24)
            }
            VStack(spacing: 4) {
                primaryButton("↺ REFAZER") { startRun(exam, full: full) }
                Button(action: leaveRun) {
                    Text("Voltar aos simulados")
                        .font(.system(size: 13.5, weight: .bold, design: .monospaced))
                        .foregroundColor(ThemeColors.textMuted(for: mode))
                        .frame(maxWidth: .infinity, minHeight: 44)
                }
                .buttonStyle(.plain)
            }
            .padding(.horizontal, 20)
            .padding(.top, 10)
            .padding(.bottom, 8)
        }
    }

    // MARK: - Actions

    private func startRun(_ info: ExamInfo, full isFull: Bool) {
        haptic()
        exam = info
        full = isFull
        questions = ExamCatalog.buildRun(info.id, full: isFull)
        index = 0
        chosen = []
        answers = [:]
        isRecord = false
        stage = .quiz
    }

    private func toggle(_ letter: String, q: ExamQuestion) {
        guard answers[index] == nil else { return }
        haptic()
        if q.needed == 1 {
            chosen = [letter]
        } else if let at = chosen.firstIndex(of: letter) {
            chosen.remove(at: at)
        } else if chosen.count < q.needed {
            chosen.append(letter)
        }
    }

    private func confirm() {
        guard questions.indices.contains(index), chosen.count == questions[index].needed else { return }
        let ok = questions[index].isRight(chosen)
        notify(ok)
        answers[index] = chosen.sorted()
    }

    private func next() {
        haptic()
        if index + 1 >= questions.count {
            let pctValue = ExamCatalog.pct(correct, questions.count)
            let before = viewModel.examBestScores[exam.id]
            isRecord = full && (before == nil || pctValue > before!)
            if isRecord { viewModel.examBestScores[exam.id] = pctValue }
            stage = .result
            return
        }
        index += 1
        chosen = []
    }

    private func leaveRun() {
        haptic()
        stage = .list
    }

    private func haptic() {
        #if canImport(UIKit)
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
        #endif
    }

    private func notify(_ ok: Bool) {
        #if canImport(UIKit)
        UINotificationFeedbackGenerator().notificationOccurred(ok ? .success : .error)
        #endif
    }
}
