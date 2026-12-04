import Foundation
import SwiftUI

/// Simulados: multiple-choice practice exams (AWS Cloud Practitioner, Datadog).
///
/// The question banks come from data/simulados (copied by scripts/sync_simulados.py).
/// Same rules as the CLI (devopsherocli/exams) and the Expo app (src/exams):
/// - full run: every question in file order; quick run: `quickSize` random questions;
/// - a question is right only when the chosen letters equal the answer key;
/// - `passPct` or more passes; only full runs update the best score.
public enum ExamLang: String {
    case pt
    case en
}

public struct ExamInfo: Identifiable, Hashable {
    public let id: String
    public let name: String
    public let code: String
    public let icon: String
    public let color: Color
}

public struct ExamQuestion: Identifiable, Decodable {
    public let id: Int
    public let part: Int
    let partPt: String
    let partEn: String
    let questionPt: String
    let questionEn: String
    let optionsPt: [String: String]
    let optionsEn: [String: String]
    public let answer: [String]       // sorted
    let explanationPt: String
    let explanationEn: String

    enum CodingKeys: String, CodingKey {
        case id
        case part = "part_id"
        case partPt = "part_pt"
        case partEn = "part_en"
        case questionPt = "question_pt"
        case questionEn = "question_en"
        case optionsPt = "options_pt"
        case optionsEn = "options_en"
        case correct
        case explanationPt = "explanation_pt"
        case explanationEn = "explanation_en"
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = try c.decode(Int.self, forKey: .id)
        part = try c.decode(Int.self, forKey: .part)
        partPt = try c.decode(String.self, forKey: .partPt)
        partEn = try c.decode(String.self, forKey: .partEn)
        questionPt = try c.decode(String.self, forKey: .questionPt)
        questionEn = try c.decode(String.self, forKey: .questionEn)
        optionsPt = try c.decode([String: String].self, forKey: .optionsPt)
        optionsEn = try c.decode([String: String].self, forKey: .optionsEn)
        explanationPt = try c.decode(String.self, forKey: .explanationPt)
        explanationEn = try c.decode(String.self, forKey: .explanationEn)
        if let many = try? c.decode([String].self, forKey: .correct) {
            answer = many.sorted()
        } else {
            answer = [try c.decode(String.self, forKey: .correct)]
        }
    }

    public var letters: [String] { optionsPt.keys.sorted() }
    public var needed: Int { answer.count }

    public func domain(_ lang: ExamLang) -> String { lang == .pt ? partPt : partEn }
    public func text(_ lang: ExamLang) -> String { lang == .pt ? questionPt : questionEn }
    public func option(_ letter: String, _ lang: ExamLang) -> String {
        (lang == .pt ? optionsPt : optionsEn)[letter] ?? ""
    }
    public func explanation(_ lang: ExamLang) -> String { lang == .pt ? explanationPt : explanationEn }

    public func isRight(_ chosen: [String]) -> Bool {
        Array(Set(chosen)).sorted() == answer
    }
}

public enum ExamCatalog {
    public static let passPct = 70
    public static let quickSize = 10

    public static let exams: [ExamInfo] = [
        ExamInfo(id: "aws-cloud-practitioner", name: "AWS Cloud Practitioner", code: "CLF-C02", icon: "☁️", color: ThemeColors.amber),
        ExamInfo(id: "datadog-fundamentals", name: "Datadog Fundamentals", code: "FUNDAMENTALS", icon: "🐶", color: ThemeColors.lilac),
        ExamInfo(id: "datadog-apm", name: "Datadog APM & Tracing", code: "APM", icon: "🔭", color: Color(red: 0.220, green: 0.741, blue: 0.973)), // #38BDF8
    ]

    private static var cache: [String: [ExamQuestion]] = [:]

    public static func questions(_ examId: String) -> [ExamQuestion] {
        if let cached = cache[examId] { return cached }
        var url = Bundle.main.url(forResource: examId, withExtension: "json")
        #if SWIFT_PACKAGE
        if url == nil { url = Bundle.module.url(forResource: examId, withExtension: "json") }
        #endif
        guard let url, let data = try? Data(contentsOf: url),
              let decoded = try? JSONDecoder().decode([ExamQuestion].self, from: data) else {
            return []
        }
        let sorted = decoded.sorted { $0.id < $1.id }
        cache[examId] = sorted
        return sorted
    }

    public static func domainCount(_ examId: String) -> Int {
        Set(questions(examId).map(\.part)).count
    }

    public static func buildRun(_ examId: String, full: Bool) -> [ExamQuestion] {
        let all = questions(examId)
        return full ? all : Array(all.shuffled().prefix(quickSize))
    }

    /// Percentage rounded half up (same as Math.round in Expo and pct() in the CLI).
    public static func pct(_ part: Int, _ total: Int) -> Int {
        total == 0 ? 0 : Int((100.0 * Double(part) / Double(total) + 0.5).rounded(.down))
    }

    /// (domain, right, total) for the questions of a run, by domain number.
    public static func byDomain(_ questions: [ExamQuestion], answers: [Int: [String]], lang: ExamLang) -> [(String, Int, Int)] {
        var stats: [Int: (String, Int, Int)] = [:]
        for (i, q) in questions.enumerated() {
            var row = stats[q.part] ?? (q.domain(lang), 0, 0)
            row.2 += 1
            if let chosen = answers[i], q.isRight(chosen) { row.1 += 1 }
            stats[q.part] = row
        }
        return stats.keys.sorted().compactMap { stats[$0] }
    }
}
