import Foundation

// 五行枚举
enum Element: String, CaseIterable, Codable {
    case wood = "wood"
    case fire = "fire"
    case earth = "earth"
    case metal = "metal"
    case water = "water"
}

// 沿用原型标签名，仅用来分组活动。
enum Hormone: String, CaseIterable, Codable {
    case dopamine = "dopamine"
    case oxytocin = "oxytocin"
    case serotonin = "serotonin"
    case gaba = "gaba"
    case norepinephrine = "norepinephrine"
    case endorphin = "endorphin"
}

// 季节枚举
enum Season: String, CaseIterable, Codable {
    case spring = "spring"
    case summer = "summer"
    case longSummer = "long_summer"
    case autumn = "autumn"
    case winter = "winter"
}

// 情绪枚举
enum Mood: String, CaseIterable {
    case anxiety = "anxiety"
    case depression = "depression"
    case anger = "anger"
    case sadness = "sadness"
    case calm = "calm"
    case happiness = "happiness"
    case energy = "energy"
    case fatigue = "fatigue"
}

// 情绪与五行的对应关系
let moodToElement: [Mood: Element] = [
    .anxiety: .fire,
    .depression: .water,
    .anger: .fire,
    .sadness: .water,
    .calm: .earth,
    .happiness: .fire,
    .energy: .wood,
    .fatigue: .earth
]

// 季节与五行的对应关系
let seasonToElement: [Season: Element] = [
    .spring: .wood,
    .summer: .fire,
    .longSummer: .earth,
    .autumn: .metal,
    .winter: .water
]

// 月令枚举
enum MonthBranch: String, CaseIterable {
    case 寅 = "寅"
    case 卯 = "卯"
    case 辰 = "辰"
    case 巳 = "巳"
    case 午 = "午"
    case 未 = "未"
    case 申 = "申"
    case 酉 = "酉"
    case 戌 = "戌"
    case 亥 = "亥"
    case 子 = "子"
    case 丑 = "丑"
}

// 月令与五行的对应关系
let monthBranchToElement: [MonthBranch: Element] = [
    .寅: .wood,
    .卯: .wood,
    .辰: .earth,
    .巳: .fire,
    .午: .fire,
    .未: .earth,
    .申: .metal,
    .酉: .metal,
    .戌: .earth,
    .亥: .water,
    .子: .water,
    .丑: .earth
]

// 日主枚举
enum DayMaster: String, CaseIterable {
    case 甲 = "甲"
    case 乙 = "乙"
    case 丙 = "丙"
    case 丁 = "丁"
    case 戊 = "戊"
    case 己 = "己"
    case 庚 = "庚"
    case 辛 = "辛"
    case 壬 = "壬"
    case 癸 = "癸"
}

// 日主与五行的对应关系
let dayMasterToElement: [DayMaster: Element] = [
    .甲: .wood,
    .乙: .wood,
    .丙: .fire,
    .丁: .fire,
    .戊: .earth,
    .己: .earth,
    .庚: .metal,
    .辛: .metal,
    .壬: .water,
    .癸: .water
]

// 情绪中文映射
let moodCN: [Mood: String] = [
    .anxiety: "焦虑",
    .depression: "抑郁",
    .anger: "愤怒",
    .sadness: "悲伤",
    .calm: "平静",
    .happiness: "快乐",
    .energy: "活力",
    .fatigue: "疲惫"
]

// 季节奖励结构体
struct SeasonBonus: Codable {
    let spring: Int
    let summer: Int
    let longSummer: Int
    let autumn: Int
    let winter: Int

    enum CodingKeys: String, CodingKey {
        case spring
        case summer
        case longSummer = "long_summer"
        case autumn
        case winter
    }
}

// 动作项结构体
struct ActionItem: Identifiable, Codable {
    let id: String
    let element: Element
    let hormone: Hormone
    let title: String
    let seasonBonus: SeasonBonus

    enum CodingKeys: String, CodingKey {
        case id
        case element
        case hormone
        case title
        case seasonBonus = "season_bonus"
    }
}

// 用户档案结构体
struct Profile: Identifiable {
    let id: UUID = UUID()
    let dayMaster: DayMaster
    let monthBranch: MonthBranch
    let missingElement: Element? // 喜用神

    // 初始化方法
    init(dayMaster: DayMaster, monthBranch: MonthBranch) {
        self.dayMaster = dayMaster
        self.monthBranch = monthBranch

        // 计算喜用神（简化版）
        // 规则：日主与月令的关系，缺什么补什么
        let dayMasterElement = dayMasterToElement[dayMaster]!
        let monthBranchElement = monthBranchToElement[monthBranch]!

        // 简化的喜用神计算
        // 如果日主和月令是同一五行，则喜用神为克制该五行的五行
        // 否则，喜用神为日主五行
        if dayMasterElement == monthBranchElement {
            // 克制关系：金克木，木克土，土克水，水克火，火克金
            let 克制关系: [Element: Element] = [
                .wood: .metal,
                .fire: .water,
                .earth: .wood,
                .metal: .fire,
                .water: .earth
            ]
            self.missingElement = 克制关系[dayMasterElement]
        } else {
            self.missingElement = dayMasterElement
        }
    }
}

// 推荐结果结构体
struct RecommendedAction: Identifiable, Comparable {
    let id: UUID = UUID()
    let action: ActionItem
    let score: Int

    // 按分数排序
    static func < (lhs: RecommendedAction, rhs: RecommendedAction) -> Bool {
        return lhs.score > rhs.score
    }

    // 同分的活动并列
    static func == (lhs: RecommendedAction, rhs: RecommendedAction) -> Bool {
        return lhs.score == rhs.score
    }
}
