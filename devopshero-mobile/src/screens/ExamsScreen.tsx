import React, { useEffect, useMemo, useRef, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, Platform } from 'react-native';
import type { ScrollViewInstance } from 'react-native';
import * as Haptics from 'expo-haptics';
import {
  EXAMS,
  ExamInfo,
  ExamLang,
  ExamQuestion,
  PASS_PCT,
  QUICK_SIZE,
  buildRun,
  byDomain,
  domainCount,
  isRight,
  loadQuestions,
  scorePct,
} from '../exams';
import { CURRENT_DEVICE } from '../utils/deviceInfo';

/**
 * ExamsScreen - Simulados (multiple-choice practice exams).
 * Parity with devopsherocli/exam_screens.py and ExamsView.swift:
 * list of simulados -> one question at a time with explanation -> result by domain.
 */
interface ExamsScreenProps {
  theme: 'light' | 'dark';
  onToggleTheme: () => void;
  onBackToHome: () => void;
  bestScores: Record<string, number>;
  onSaveBest: (examId: string, pct: number) => void;
  onRunActiveChange: (active: boolean) => void;
}

type ExamView = 'list' | 'quiz' | 'result';

const MONO = Platform.OS === 'ios' ? 'Menlo' : 'monospace';
const LILAC = '#9E85FF';
const GREEN = '#00DF89';
const CORAL = '#FB7185';
const AMBER = '#FBBF24';

const tap = () => {
  try {
    Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
  } catch {
    // haptics are optional (web, simulators)
  }
};

const notify = (ok: boolean) => {
  try {
    Haptics.notificationAsync(ok ? Haptics.NotificationFeedbackType.Success : Haptics.NotificationFeedbackType.Error);
  } catch {
    // haptics are optional (web, simulators)
  }
};

export const ExamsScreen: React.FC<ExamsScreenProps> = ({
  theme,
  onToggleTheme,
  onBackToHome,
  bestScores,
  onSaveBest,
  onRunActiveChange,
}) => {
  const isDark = theme === 'dark';
  const c = {
    text: isDark ? '#FFFFFF' : '#0F172A',
    sub: isDark ? '#94A3B8' : '#64748B',
    body: isDark ? '#CBD5E1' : '#334155',
    card: isDark ? '#272E4F' : '#EDF0F7',
    cardSubtle: isDark ? '#1E243E' : '#F8FAFC',
    border: isDark ? 'rgba(255, 255, 255, 0.10)' : 'rgba(0, 0, 0, 0.08)',
    track: isDark ? 'rgba(255, 255, 255, 0.10)' : 'rgba(0, 0, 0, 0.08)',
    topIcon: isDark ? '#A5B4FC' : '#475569',
  };

  const [view, setView] = useState<ExamView>('list');
  const [exam, setExam] = useState<ExamInfo>(EXAMS[0]);
  const [full, setFull] = useState(true);
  const [questions, setQuestions] = useState<ExamQuestion[]>([]);
  const [index, setIndex] = useState(0);
  const [chosen, setChosen] = useState<string[]>([]);
  const [answers, setAnswers] = useState<Record<number, string[]>>({});
  const [lang, setLang] = useState<ExamLang>('pt');
  const [record, setRecord] = useState(false);
  const scrollRef = useRef<ScrollViewInstance>(null);

  useEffect(() => {
    onRunActiveChange(view !== 'list');
  }, [view, onRunActiveChange]);

  const q = questions[index];
  const answered = index in answers;
  const correct = useMemo(
    () => Object.keys(answers).filter(k => isRight(questions[Number(k)], answers[Number(k)])).length,
    [answers, questions]
  );
  const answeredCount = Object.keys(answers).length;

  const startRun = (info: ExamInfo, isFull: boolean) => {
    tap();
    setExam(info);
    setFull(isFull);
    setQuestions(buildRun(info.id, isFull));
    setIndex(0);
    setChosen([]);
    setAnswers({});
    setRecord(false);
    setView('quiz');
  };

  const toggleLetter = (letter: string) => {
    if (!q || answered) return;
    tap();
    if (q.answer.length === 1) {
      setChosen([letter]);
    } else if (chosen.includes(letter)) {
      setChosen(chosen.filter(l => l !== letter));
    } else if (chosen.length < q.answer.length) {
      setChosen([...chosen, letter]);
    }
  };

  const confirm = () => {
    if (!q || chosen.length !== q.answer.length) return;
    const ok = isRight(q, chosen);
    notify(ok);
    setAnswers({ ...answers, [index]: [...chosen].sort() });
    setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 80);
  };

  const next = () => {
    tap();
    if (index + 1 >= questions.length) {
      const pct = scorePct(correct, questions.length);
      const before = bestScores[exam.id];
      const isRecord = full && (before === undefined || pct > before);
      if (isRecord) onSaveBest(exam.id, pct);
      setRecord(isRecord);
      setView('result');
      return;
    }
    setIndex(index + 1);
    setChosen([]);
    scrollRef.current?.scrollTo({ y: 0, animated: false });
  };

  const leaveRun = () => {
    tap();
    setView('list');
  };

  // ---------- shared pieces ----------
  const topBar = (title: string, onClose: () => void, right: React.ReactNode) => (
    <View style={styles.topBar}>
      <TouchableOpacity
        style={styles.topBtnLeft}
        onPress={onClose}
        hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}
        accessibilityRole="button"
        accessibilityLabel={view === 'list' ? 'Voltar para tela inicial' : 'Sair do simulado'}
      >
        <Text style={[styles.topIcon, { color: c.topIcon }]}>✕</Text>
      </TouchableOpacity>
      <Text style={[styles.topTitle, { color: isDark ? '#D8E2FD' : '#1E293B' }]}>{title}</Text>
      {right}
    </View>
  );

  const progressBar = (ratio: number, color = LILAC) => (
    <View style={[styles.barTrack, { backgroundColor: c.track }]}>
      <View style={[styles.barFill, { width: `${Math.max(0, Math.min(1, ratio)) * 100}%`, backgroundColor: color }]} />
    </View>
  );

  const bottomPad = Math.max(CURRENT_DEVICE.insets.bottom, 16);

  // ---------- list ----------
  if (view === 'list') {
    return (
      <View style={styles.root}>
        {topBar(
          'Simulados',
          () => {
            tap();
            onBackToHome();
          },
          <TouchableOpacity
            style={styles.topBtnRight}
            onPress={() => {
              tap();
              onToggleTheme();
            }}
            hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}
            accessibilityLabel="Alternar tema"
          >
            <Text style={styles.themeIcon}>{isDark ? '☀️' : '🌙'}</Text>
          </TouchableOpacity>
        )}
        <ScrollView contentContainerStyle={styles.listContent} showsVerticalScrollIndicator={false}>
          <Text style={[styles.pageTitle, { color: c.text }]}>Prepare-se para a certificação</Text>
          <Text style={[styles.intro, { color: c.sub }]}>
            Questões de múltipla escolha com gabarito comentado, em português ou inglês. O simulado completo segue a
            ordem do banco; o treino rápido sorteia {QUICK_SIZE} questões. Aprovação com {PASS_PCT}%.
          </Text>
          {EXAMS.map(info => {
            const total = loadQuestions(info.id).length;
            const best = bestScores[info.id];
            return (
              <View key={info.id} style={[styles.examCard, { backgroundColor: c.card, borderColor: c.border }]}>
                <View style={styles.examHeader}>
                  <View style={[styles.badge, { backgroundColor: isDark ? '#1E243E' : '#FFFFFF' }]}>
                    <Text style={styles.badgeIcon}>{info.icon}</Text>
                  </View>
                  <View style={styles.flex}>
                    <Text style={[styles.examName, { color: c.text }]}>{info.name}</Text>
                    <Text style={[styles.examCode, { color: info.color }]}>{info.code}</Text>
                  </View>
                </View>
                <View style={styles.rowBetween}>
                  <Text style={[styles.caption, { color: c.sub }]}>
                    {total} QUESTÕES · {domainCount(info.id)} DOMÍNIOS
                  </Text>
                  <Text
                    style={[
                      styles.caption,
                      { color: best === undefined ? c.sub : best >= PASS_PCT ? GREEN : AMBER },
                    ]}
                  >
                    {best === undefined ? 'NÃO INICIADO' : `MELHOR ${best}%`}
                  </Text>
                </View>
                {progressBar((best || 0) / 100, best !== undefined && best >= PASS_PCT ? GREEN : LILAC)}
                <View style={styles.examActions}>
                  <TouchableOpacity
                    style={[styles.primarySmall]}
                    onPress={() => startRun(info, true)}
                    accessibilityRole="button"
                    accessibilityLabel={`Simulado completo ${info.name}`}
                  >
                    <Text style={styles.primarySmallText}>▶ COMPLETO</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={[styles.secondarySmall, { borderColor: c.border, backgroundColor: c.cardSubtle }]}
                    onPress={() => startRun(info, false)}
                    accessibilityRole="button"
                    accessibilityLabel={`Treino rápido ${info.name}`}
                  >
                    <Text style={[styles.secondarySmallText, { color: c.text }]}>⚡ RÁPIDO · {QUICK_SIZE}</Text>
                  </TouchableOpacity>
                </View>
              </View>
            );
          })}
        </ScrollView>
      </View>
    );
  }

  const langToggle = (
    <TouchableOpacity
      style={[styles.langBtn, { borderColor: c.border, backgroundColor: c.cardSubtle }]}
      onPress={() => {
        tap();
        setLang(lang === 'pt' ? 'en' : 'pt');
      }}
      hitSlop={{ top: 6, bottom: 6, left: 6, right: 6 }}
      accessibilityLabel="Alternar idioma"
    >
      <Text style={[styles.langText, { color: LILAC }]}>{lang === 'pt' ? 'PT' : 'EN'}</Text>
    </TouchableOpacity>
  );

  // ---------- result ----------
  if (view === 'result') {
    const pct = scorePct(correct, questions.length);
    const passed = pct >= PASS_PCT;
    return (
      <View style={styles.root}>
        {topBar('Resultado', leaveRun, langToggle)}
        <ScrollView contentContainerStyle={[styles.listContent, { paddingBottom: 24 }]}>
          <Text style={[styles.examNameLarge, { color: c.text }]}>{exam.name}</Text>
          <Text style={[styles.caption, { color: c.sub, marginBottom: 18 }]}>
            {full ? 'SIMULADO COMPLETO' : 'TREINO RÁPIDO'}
          </Text>
          <View style={[styles.resultCard, { backgroundColor: c.card, borderColor: passed ? GREEN : CORAL }]}>
            <Text style={[styles.resultPct, { color: c.text }]}>{pct}%</Text>
            <View style={[styles.pill, { borderColor: passed ? GREEN : CORAL, backgroundColor: passed ? 'rgba(0,223,137,0.12)' : 'rgba(251,113,133,0.12)' }]}>
              <Text style={[styles.pillText, { color: passed ? GREEN : CORAL }]}>{passed ? 'APROVADO' : 'REPROVADO'}</Text>
            </View>
            <Text style={[styles.resultSub, { color: c.sub }]}>
              {correct} de {questions.length} certas · aprovação com {PASS_PCT}%
            </Text>
            {record && <Text style={[styles.record, { color: AMBER }]}>★ novo recorde</Text>}
          </View>
          <Text style={[styles.caption, { color: c.sub, marginTop: 22, marginBottom: 10 }]}>ACERTOS POR DOMÍNIO</Text>
          {byDomain(questions, answers, lang).map(([name, right, total]) => {
            const p = scorePct(right, total);
            const color = p >= PASS_PCT ? GREEN : p >= 50 ? AMBER : CORAL;
            return (
              <View key={name} style={[styles.domainRow, { backgroundColor: c.card, borderColor: c.border }]}>
                <View style={styles.rowBetween}>
                  <Text style={[styles.domainName, { color: c.body }]}>{name}</Text>
                  <Text style={[styles.domainPct, { color }]}>
                    {p}% <Text style={{ color: c.sub }}>({right}/{total})</Text>
                  </Text>
                </View>
                {progressBar(p / 100, color)}
              </View>
            );
          })}
          {!full && (
            <Text style={[styles.intro, { color: c.sub, marginTop: 8 }]}>
              O treino rápido não altera o seu melhor resultado; ele conta só no simulado completo.
            </Text>
          )}
        </ScrollView>
        <View style={[styles.footer, { paddingBottom: bottomPad }]}>
          <TouchableOpacity style={styles.primaryBtn} onPress={() => startRun(exam, full)} accessibilityRole="button">
            <Text style={styles.primaryText}>↺ REFAZER</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.linkBtn} onPress={leaveRun} accessibilityRole="button">
            <Text style={[styles.linkText, { color: c.sub }]}>Voltar aos simulados</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  }

  // ---------- quiz ----------
  if (!q) return null;
  const need = q.answer.length;
  const userPick = answers[index] || chosen;
  const ok = answered && isRight(q, answers[index]);
  const last = index + 1 >= questions.length;

  return (
    <View style={styles.root}>
      {topBar('Simulado', leaveRun, langToggle)}
      <ScrollView ref={scrollRef} contentContainerStyle={[styles.listContent, { paddingBottom: 24 }]}>
        <View style={styles.rowBetween}>
          <Text style={[styles.examNameQuiz, { color: c.text }]}>{exam.name}</Text>
          <Text style={[styles.modeChip, { color: LILAC, borderColor: 'rgba(158,133,255,0.45)' }]}>
            {full ? 'COMPLETO' : `RÁPIDO · ${QUICK_SIZE}`}
          </Text>
        </View>
        <View style={[styles.rowBetween, { marginTop: 14, marginBottom: 8 }]}>
          <Text style={[styles.caption, { color: c.sub }]}>
            QUESTÃO {index + 1}/{questions.length}
          </Text>
          <Text style={[styles.caption, { color: GREEN }]}>
            ✓ {correct} <Text style={{ color: c.sub }}>de {answeredCount}</Text>
          </Text>
        </View>
        {progressBar(answeredCount / questions.length)}

        <Text style={[styles.domain, { color: LILAC }]}>{q.domain[lang]}</Text>
        <Text style={[styles.question, { color: c.text }]}>{q.text[lang]}</Text>
        <Text style={[styles.need, { color: need > 1 ? AMBER : c.sub }]}>
          {need > 1 ? `Escolha ${need} alternativas` : 'Escolha 1 alternativa'}
        </Text>

        <View style={styles.options}>
          {q.letters.map(letter => {
            const picked = userPick.includes(letter);
            const isKey = q.answer.includes(letter);
            let border = c.border;
            let badgeBg = isDark ? '#1E243E' : '#FFFFFF';
            let badgeColor = c.sub;
            let mark = '';
            let dim = false;
            if (!answered && picked) {
              border = LILAC;
              badgeBg = LILAC;
              badgeColor = '#131627';
            } else if (answered && isKey) {
              border = GREEN;
              badgeBg = GREEN;
              badgeColor = '#131627';
              mark = '✓';
            } else if (answered && picked) {
              border = CORAL;
              badgeBg = CORAL;
              badgeColor = '#131627';
              mark = '✕';
            } else if (answered) {
              dim = true;
            }
            return (
              <TouchableOpacity
                key={letter}
                style={[styles.option, { backgroundColor: c.card, borderColor: border, opacity: dim ? 0.55 : 1 }]}
                onPress={() => toggleLetter(letter)}
                disabled={answered}
                activeOpacity={0.8}
                accessibilityRole={need > 1 ? 'checkbox' : 'radio'}
                accessibilityState={{ checked: picked, disabled: answered }}
              >
                <View style={[styles.letterBadge, { backgroundColor: badgeBg }]}>
                  <Text style={[styles.letterText, { color: badgeColor }]}>{letter}</Text>
                </View>
                <Text style={[styles.optionText, { color: c.body }]}>{q.options[lang][letter]}</Text>
                {mark !== '' && <Text style={[styles.mark, { color: mark === '✓' ? GREEN : CORAL }]}>{mark}</Text>}
              </TouchableOpacity>
            );
          })}
        </View>

        {answered && (
          <View style={[styles.feedback, { backgroundColor: c.cardSubtle, borderColor: ok ? GREEN : CORAL }]}>
            <View style={styles.feedbackHead}>
              <View
                style={[
                  styles.pill,
                  { borderColor: ok ? GREEN : CORAL, backgroundColor: ok ? 'rgba(0,223,137,0.12)' : 'rgba(251,113,133,0.12)' },
                ]}
              >
                <Text style={[styles.pillText, { color: ok ? GREEN : CORAL }]}>{ok ? 'Excelente!' : 'Almost there..'}</Text>
              </View>
              {!ok && <Text style={[styles.caption, { color: c.sub }]}>RESPOSTA: <Text style={{ color: GREEN }}>{q.answer.join(', ')}</Text></Text>}
            </View>
            <Text style={[styles.explanation, { color: c.body }]}>{q.explanation[lang]}</Text>
          </View>
        )}
      </ScrollView>

      <View style={[styles.footer, { paddingBottom: bottomPad }]}>
        {answered ? (
          <TouchableOpacity style={styles.primaryBtn} onPress={next} accessibilityRole="button">
            <Text style={styles.primaryText}>{last ? 'VER RESULTADO ➔' : 'PRÓXIMA QUESTÃO ➔'}</Text>
          </TouchableOpacity>
        ) : (
          <TouchableOpacity
            style={[styles.primaryBtn, chosen.length !== need && { backgroundColor: c.cardSubtle, shadowOpacity: 0 }]}
            onPress={confirm}
            disabled={chosen.length !== need}
            accessibilityRole="button"
            accessibilityState={{ disabled: chosen.length !== need }}
          >
            <Text style={[styles.primaryText, chosen.length !== need && { color: c.sub }]}>
              {chosen.length !== need ? 'toque nas alternativas' : 'VERIFICAR RESPOSTA ↵'}
            </Text>
          </TouchableOpacity>
        )}
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  root: { flex: 1 },
  flex: { flex: 1 },
  topBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 20,
    height: 52,
    marginTop: Platform.OS === 'ios' ? 8 : 12,
  },
  topBtnLeft: { width: 44, height: 44, justifyContent: 'center', alignItems: 'flex-start' },
  topBtnRight: { width: 44, height: 44, justifyContent: 'center', alignItems: 'flex-end' },
  topIcon: { fontSize: 20, fontWeight: '700' },
  topTitle: { fontSize: 17, fontWeight: '700', fontFamily: MONO, textAlign: 'center' },
  themeIcon: { fontSize: 18 },
  langBtn: {
    minWidth: 44,
    height: 44,
    borderRadius: 12,
    borderWidth: 1,
    justifyContent: 'center',
    alignItems: 'center',
    paddingHorizontal: 10,
  },
  langText: { fontSize: 13, fontWeight: '800', fontFamily: MONO },
  listContent: { paddingHorizontal: 20, paddingTop: 10, paddingBottom: 120 },
  pageTitle: { fontSize: 24, fontWeight: '800', fontFamily: MONO, letterSpacing: -0.3, marginTop: 8 },
  intro: { fontSize: 13.5, lineHeight: 20, marginTop: 8, marginBottom: 18 },
  examCard: { borderRadius: 18, borderWidth: 1.2, padding: 16, marginBottom: 14 },
  examHeader: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 14 },
  badge: { width: 34, height: 34, borderRadius: 10, justifyContent: 'center', alignItems: 'center' },
  badgeIcon: { fontSize: 18 },
  examName: { fontSize: 16, fontWeight: '800', fontFamily: MONO },
  examCode: { fontSize: 11, fontWeight: '700', fontFamily: MONO, marginTop: 2, letterSpacing: 0.5 },
  rowBetween: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 12 },
  caption: { fontSize: 11.5, fontWeight: '700', fontFamily: MONO, letterSpacing: 0.4 },
  barTrack: { height: 5, borderRadius: 3, overflow: 'hidden', marginTop: 8 },
  barFill: { height: '100%', borderRadius: 3 },
  examActions: { flexDirection: 'row', gap: 10, marginTop: 16 },
  primarySmall: {
    flex: 1,
    minHeight: 44,
    borderRadius: 14,
    backgroundColor: LILAC,
    justifyContent: 'center',
    alignItems: 'center',
  },
  primarySmallText: { color: '#131627', fontSize: 13, fontWeight: '800', fontFamily: MONO },
  secondarySmall: {
    flex: 1,
    minHeight: 44,
    borderRadius: 14,
    borderWidth: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  secondarySmallText: { fontSize: 13, fontWeight: '800', fontFamily: MONO },
  examNameQuiz: { flex: 1, fontSize: 18, fontWeight: '800', fontFamily: MONO },
  examNameLarge: { fontSize: 22, fontWeight: '800', fontFamily: MONO, marginTop: 8 },
  modeChip: {
    fontSize: 11,
    fontWeight: '800',
    fontFamily: MONO,
    borderWidth: 1,
    borderRadius: 8,
    paddingHorizontal: 8,
    paddingVertical: 4,
    overflow: 'hidden',
  },
  domain: { fontSize: 12.5, fontWeight: '700', fontFamily: MONO, marginTop: 20 },
  question: { fontSize: 16.5, fontWeight: '700', lineHeight: 24, marginTop: 8 },
  need: { fontSize: 12.5, fontWeight: '700', fontFamily: MONO, marginTop: 12 },
  options: { gap: 10, marginTop: 14 },
  option: {
    minHeight: 52,
    borderRadius: 14,
    borderWidth: 1.5,
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 12,
    paddingVertical: 10,
    gap: 12,
  },
  letterBadge: { width: 28, height: 28, borderRadius: 8, justifyContent: 'center', alignItems: 'center' },
  letterText: { fontSize: 13, fontWeight: '800', fontFamily: MONO },
  optionText: { flex: 1, fontSize: 14.5, lineHeight: 20 },
  mark: { fontSize: 16, fontWeight: '800' },
  feedback: { borderRadius: 18, borderWidth: 1.2, padding: 16, marginTop: 16 },
  feedbackHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginBottom: 10 },
  pill: { borderWidth: 1, borderRadius: 20, paddingHorizontal: 12, paddingVertical: 5, alignSelf: 'flex-start' },
  pillText: { fontSize: 12.5, fontWeight: '800', fontFamily: MONO },
  explanation: { fontSize: 14, lineHeight: 21 },
  footer: { paddingHorizontal: 20, paddingTop: 10 },
  primaryBtn: {
    height: 54,
    borderRadius: 16,
    backgroundColor: LILAC,
    justifyContent: 'center',
    alignItems: 'center',
    shadowColor: LILAC,
    shadowOpacity: 0.45,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 4 },
    elevation: 6,
  },
  primaryText: { color: '#131627', fontSize: 14, fontWeight: '800', fontFamily: MONO, letterSpacing: 0.4 },
  linkBtn: { minHeight: 44, justifyContent: 'center', alignItems: 'center', marginTop: 4 },
  linkText: { fontSize: 13.5, fontWeight: '700', fontFamily: MONO },
  resultCard: { borderRadius: 18, borderWidth: 1.5, padding: 20, alignItems: 'center', gap: 10 },
  resultPct: { fontSize: 44, fontWeight: '800', fontFamily: MONO },
  resultSub: { fontSize: 13, fontFamily: MONO, textAlign: 'center' },
  record: { fontSize: 13, fontWeight: '800', fontFamily: MONO },
  domainRow: { borderRadius: 14, borderWidth: 1, padding: 12, marginBottom: 10 },
  domainName: { flex: 1, fontSize: 13, lineHeight: 18 },
  domainPct: { fontSize: 12.5, fontWeight: '800', fontFamily: MONO },
});
