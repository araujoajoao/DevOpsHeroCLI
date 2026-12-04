/**
 * Simulados: multiple-choice practice exams (AWS Cloud Practitioner, Datadog).
 *
 * The question banks come from data/simulados (copied by scripts/sync_simulados.py).
 * Same rules as the CLI (devopsherocli/exams) and the SwiftUI app (ExamModels.swift):
 * - full run: every question in file order; quick run: QUICK_SIZE random questions;
 * - a question is right only when the chosen letters equal the answer key;
 * - PASS_PCT or more passes; only full runs update the best score.
 */

export type ExamLang = 'pt' | 'en';

export interface RawExamQuestion {
  id: number;
  part_id: number;
  part_pt: string;
  part_en: string;
  question_pt: string;
  question_en: string;
  options_pt: Record<string, string>;
  options_en: Record<string, string>;
  correct: string | string[];
  explanation_pt: string;
  explanation_en: string;
}

export interface ExamQuestion {
  id: number;
  part: number;
  domain: Record<ExamLang, string>;
  text: Record<ExamLang, string>;
  options: Record<ExamLang, Record<string, string>>;
  letters: string[];
  answer: string[]; // sorted
  explanation: Record<ExamLang, string>;
}

export interface ExamInfo {
  id: string;
  name: string;
  code: string;
  icon: string;
  color: string;
}

export const PASS_PCT = 70;
export const QUICK_SIZE = 10;

export const EXAMS: ExamInfo[] = [
  { id: 'aws-cloud-practitioner', name: 'AWS Cloud Practitioner', code: 'CLF-C02', icon: '☁️', color: '#FBBF24' },
  { id: 'datadog-fundamentals', name: 'Datadog Fundamentals', code: 'FUNDAMENTALS', icon: '🐶', color: '#9E85FF' },
  { id: 'datadog-apm', name: 'Datadog APM & Tracing', code: 'APM', icon: '🔭', color: '#38BDF8' },
];

const RAW: Record<string, RawExamQuestion[]> = {
  'aws-cloud-practitioner': require('../../assets/data/simulados/aws-cloud-practitioner.json'),
  'datadog-fundamentals': require('../../assets/data/simulados/datadog-fundamentals.json'),
  'datadog-apm': require('../../assets/data/simulados/datadog-apm.json'),
};

const toQuestion = (raw: RawExamQuestion): ExamQuestion => {
  const answer = (Array.isArray(raw.correct) ? [...raw.correct] : [raw.correct]).sort();
  return {
    id: raw.id,
    part: raw.part_id,
    domain: { pt: raw.part_pt, en: raw.part_en },
    text: { pt: raw.question_pt, en: raw.question_en },
    options: { pt: raw.options_pt, en: raw.options_en },
    letters: Object.keys(raw.options_pt).sort(),
    answer,
    explanation: { pt: raw.explanation_pt, en: raw.explanation_en },
  };
};

const cache: Record<string, ExamQuestion[]> = {};

export const loadQuestions = (examId: string): ExamQuestion[] => {
  if (!cache[examId]) {
    cache[examId] = (RAW[examId] || []).map(toQuestion).sort((a, b) => a.id - b.id);
  }
  return cache[examId];
};

export const domainCount = (examId: string): number =>
  new Set(loadQuestions(examId).map(q => q.part)).size;

export const isRight = (q: ExamQuestion, chosen: string[]): boolean => {
  const picked = Array.from(new Set(chosen)).sort();
  return picked.length === q.answer.length && picked.every((l, i) => l === q.answer[i]);
};

export const buildRun = (examId: string, full: boolean): ExamQuestion[] => {
  const all = [...loadQuestions(examId)];
  if (full) return all;
  for (let i = all.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [all[i], all[j]] = [all[j], all[i]];
  }
  return all.slice(0, Math.min(QUICK_SIZE, all.length));
};

export const scorePct = (correct: number, total: number): number =>
  total ? Math.round((100 * correct) / total) : 0;

/** [domain, right, total] for the questions of a run, by domain number. */
export const byDomain = (
  questions: ExamQuestion[],
  answers: Record<number, string[]>,
  lang: ExamLang
): [string, number, number][] => {
  const stats = new Map<number, [string, number, number]>();
  questions.forEach((q, i) => {
    const row = stats.get(q.part) || [q.domain[lang], 0, 0];
    row[2] += 1;
    if (answers[i] && isRight(q, answers[i])) row[1] += 1;
    stats.set(q.part, row);
  });
  return [...stats.keys()].sort((a, b) => a - b).map(k => stats.get(k)!);
};
