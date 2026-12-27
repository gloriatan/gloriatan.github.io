import Foundation

// 使用原型试跑入口里的虚构档案。固定日期后，结果不再取决于运行时间。
let profile = Profile(dayMaster: .丙, monthBranch: .午)
let engine = ResonanceEngine()
let sample = try Data(contentsOf: URL(fileURLWithPath: "enhanced_actions.json"))
let actions = try JSONDecoder().decode([ActionItem].self, from: sample)
precondition(actions.count == 10 && Set(actions.map(\.id)).count == actions.count)
precondition(profile.missingElement == .water)

func sampleDate(_ month: Int) -> Date {
    Calendar(identifier: .gregorian).date(from: DateComponents(year: 2025, month: month, day: 15))!
}

func check(_ month: Int, _ mood: Mood, firstID: String, scores: [Int]) {
    let result = engine.calculateRecommendedActions(
        actions, userProfile: profile, currentMood: mood, currentDate: sampleDate(month)
    )
    precondition(result.map(\.score) == scores, "\(month) 月 \(mood) 排序得分为 \(result.map(\.score))，预期为 \(scores)")
    precondition(result.first?.action.id == firstID, "首位活动不符")
    precondition(Set(result.map { $0.action.id }) == Set(actions.map(\.id)), "活动缺失")
    let top = result.prefix(3).map { "\($0.action.title) \($0.score)" }
    print("\(month) 月 · \(moodCN[mood]!)  " + top.joined(separator: " / "))
}

check(10, .anxiety, firstID: "water_02", scores: [76, 75, 69, 68, 43, 42, 39, 39, 26, 25])
check(10, .calm, firstID: "earth_02", scores: [53, 52, 51, 50, 44, 43, 41, 40, 39, 39])
check(7, .anxiety, firstID: "water_01", scores: [75, 72, 65, 64, 39, 39, 38, 38, 22, 21])
check(7, .happiness, firstID: "fire_02", scores: [54, 53, 51, 48, 42, 42, 41, 41, 41, 40])

// 同一活动在 7 月的季节分会随情绪标签变号，9 月单独归入长夏。
let rain = actions.first { $0.id == "water_02" }!
let strategy = ResonanceEngine.BaseScoringStrategy()
func seasonScore(_ month: Int, _ mood: Mood) -> Int {
    return strategy.calculateSeasonScore(action: rain, currentDate: sampleDate(month), mood: mood)
}
precondition(seasonScore(7, .anxiety) == -10)
precondition(seasonScore(7, .happiness) == 10)
precondition(seasonScore(9, .calm) == 15)
precondition(seasonScore(10, .calm) == 10)
precondition(seasonScore(12, .calm) == 20)
precondition(seasonScore(3, .calm) == 5)
print("排序和季节规则检查通过")
