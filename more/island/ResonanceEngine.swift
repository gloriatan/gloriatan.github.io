import Foundation

// 一屿的规则排序核心
class ResonanceEngine {
    // 评分策略协议
    protocol ScoringStrategy {
        func calculateBaseScore(action: ActionItem, userProfile: Profile) -> Int
        func calculateSeasonScore(action: ActionItem, currentDate: Date, mood: Mood?) -> Int
        func calculatePulseScore(action: ActionItem, mood: Mood) -> Int
    }

    // 基础评分策略
    class BaseScoringStrategy: ScoringStrategy {
        func calculateBaseScore(action: ActionItem, userProfile: Profile) -> Int {
            // 先天基准 (30%)
            var baseScore = 50 // 基础分

            // 如果用户有喜用神，且动作的五行与喜用神一致，则加分
            if let missingElement = userProfile.missingElement {
                if action.element == missingElement {
                    baseScore += 30 // 喜用神加分
                }
            }

            return baseScore
        }

        func calculateSeasonScore(action: ActionItem, currentDate: Date, mood: Mood?) -> Int {
            // 天时校准 (20%)
            let season = getCurrentSeason(date: currentDate)
            let seasonElement = seasonToElement[season]!

            // 基础季节加分
            var seasonScore = 0

            // 根据季节获取季节奖励
            switch season {
            case .spring:
                seasonScore = action.seasonBonus.spring
            case .summer:
                seasonScore = action.seasonBonus.summer
            case .longSummer:
                seasonScore = action.seasonBonus.longSummer
            case .autumn:
                seasonScore = action.seasonBonus.autumn
            case .winter:
                seasonScore = action.seasonBonus.winter
            }

            // 检查情绪是否与季节五行冲突
            if let mood = mood {
                let moodElement = moodToElement[mood]!

                // 如果情绪元素与季节元素相同，且情绪是负面的，则反向抑制
                if moodElement == seasonElement && isNegativeMood(mood) {
                    seasonScore = -seasonScore // 反向抑制
                }
            }

            return seasonScore
        }

        func calculatePulseScore(action: ActionItem, mood: Mood) -> Int {
            // 当下情绪脉冲 (50%)
            let moodElement = moodToElement[mood]!
            var pulseScore = 50 // 基础分

            // 根据不同情绪类型调整分数
            pulseScore = adjustPulseScoreForMood(pulseScore, action: action, mood: mood, moodElement: moodElement)

            return pulseScore
        }

        // 根据情绪类型调整脉冲分数
        private func adjustPulseScoreForMood(_ baseScore: Int, action: ActionItem, mood: Mood, moodElement: Element) -> Int {
            var score = baseScore

            switch mood {
            case .anxiety, .anger:
                score = adjustForFireExcess(score, action: action)
            case .depression, .sadness:
                score = adjustForWaterExcess(score, action: action)
            case .fatigue:
                score = adjustForEarthExcess(score, action: action)
            case .energy:
                score = adjustForWoodExcess(score, action: action)
            default:
                score = adjustForDefaultMood(score, action: action, moodElement: moodElement)
            }

            return score
        }

        private func adjustForFireExcess(_ baseScore: Int, action: ActionItem) -> Int {
            var score = baseScore
            if action.element == .water || action.hormone == .gaba || action.hormone == .endorphin {
                score += 50
            } else if action.element == .fire {
                score -= 30
            }
            return score
        }

        private func adjustForWaterExcess(_ baseScore: Int, action: ActionItem) -> Int {
            var score = baseScore
            if action.element == .wood || action.hormone == .dopamine {
                score += 50
            }
            return score
        }

        private func adjustForEarthExcess(_ baseScore: Int, action: ActionItem) -> Int {
            var score = baseScore
            if action.element == .wood || action.hormone == .dopamine {
                score += 50
            }
            return score
        }

        private func adjustForWoodExcess(_ baseScore: Int, action: ActionItem) -> Int {
            var score = baseScore
            if action.element == .metal || action.hormone == .gaba {
                score += 50
            } else if action.element == .wood {
                score -= 30
            }
            return score
        }

        // 默认情绪调整
        private func adjustForDefaultMood(_ baseScore: Int, action: ActionItem, moodElement: Element) -> Int {
            var score = baseScore
            // 根据情绪元素调整
            if action.element == moodElement {
                score += 20
            }
            return score
        }

        // 获取当前季节
        private func getCurrentSeason(date: Date) -> Season {
            let calendar = Calendar(identifier: .gregorian)
            let month = calendar.component(.month, from: date)

            switch month {
            case 3, 4, 5:
                return .spring
            case 6, 7, 8:
                return .summer
            case 9:
                return .longSummer
            case 10, 11:
                return .autumn
            case 12, 1, 2:
                return .winter
            default:
                return .spring
            }
        }

        // 判断是否为负面情绪
        private func isNegativeMood(_ mood: Mood) -> Bool {
            let negativeMoods: [Mood] = [.anxiety, .depression, .anger, .sadness, .fatigue]
            return negativeMoods.contains(mood)
        }
    }

    // 评分策略实例
    private let scoringStrategy: ScoringStrategy = BaseScoringStrategy()

    // 计算推荐动作列表
    func calculateRecommendedActions(_ actions: [ActionItem], userProfile: Profile, currentMood: Mood, currentDate: Date) -> [RecommendedAction] {
        var recommendedActions: [RecommendedAction] = []

        for action in actions {
            // 计算单个推荐动作
            if let recommendedAction = calculateRecommendedAction(action, userProfile: userProfile, currentMood: currentMood, currentDate: currentDate) {
                recommendedActions.append(recommendedAction)
            }
        }

        // 按分数排序
        recommendedActions.sort()

        return recommendedActions
    }

    // 计算单个推荐动作
    private func calculateRecommendedAction(_ action: ActionItem, userProfile: Profile, currentMood: Mood, currentDate: Date) -> RecommendedAction? {
        // 计算三层分数
        let baseScore = self.scoringStrategy.calculateBaseScore(action: action, userProfile: userProfile)
        let seasonScore = self.scoringStrategy.calculateSeasonScore(action: action, currentDate: currentDate, mood: currentMood)
        let pulseScore = self.scoringStrategy.calculatePulseScore(action: action, mood: currentMood)

        // 计算总分 (30% + 20% + 50%)
        let totalScore = Int(Double(baseScore) * 0.3 + Double(seasonScore) * 0.2 + Double(pulseScore) * 0.5)

        return RecommendedAction(action: action, score: totalScore)
    }
}
