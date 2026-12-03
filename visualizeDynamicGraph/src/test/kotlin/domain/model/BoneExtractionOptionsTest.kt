package domain.model

import domain.model.bone.BoneBoundaryPolicy
import domain.model.bone.BoneElementRole
import domain.model.bone.BoneExtractionMode
import domain.model.bone.BoneExtractionOptions
import domain.model.bone.BoneSelectionReason
import domain.model.bone.TimestampRange
import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.shouldBe

class BoneExtractionOptionsTest : StringSpec({
    "TimestampRangeはnonnullの開始終了timestampを持ち範囲判定できる" {
        val range = TimestampRange(Timestamp(2), Timestamp(4))

        range.contains(Timestamp(1)) shouldBe false
        range.contains(Timestamp(2)) shouldBe true
        range.contains(Timestamp(3)) shouldBe true
        range.contains(Timestamp(4)) shouldBe true
        range.contains(Timestamp(5)) shouldBe false
    }

    "TimestampRangeは開始が終了より後の範囲を拒否する" {
        shouldThrow<IllegalArgumentException> {
            TimestampRange(Timestamp(5), Timestamp(4))
        }
    }

    "BoneElementRoleはselection reasonから二重管理なしで導出できる" {
        BoneElementRole.from(setOf(BoneSelectionReason.OVERVIEW_SCORE)) shouldBe BoneElementRole.SCORED
        BoneElementRole.from(setOf(BoneSelectionReason.LIFETIME_SCORE)) shouldBe BoneElementRole.SCORED
        BoneElementRole.from(setOf(BoneSelectionReason.EVENT_PARTICIPANT)) shouldBe BoneElementRole.SCORED
        BoneElementRole.from(
            setOf(
                BoneSelectionReason.TRANSITION_CONTEXT,
                BoneSelectionReason.SPLIT_MERGE_COMPLEX_PROTECTION,
            )
        ) shouldBe BoneElementRole.CONTEXTUAL
    }

    "BoneExtractionOptionsはbone budgetとstrict boundary policyをdomain値として保持する" {
        val options = BoneExtractionOptions(
            mode = BoneExtractionMode.OVERVIEW,
            timestampRange = TimestampRange(Timestamp(0), Timestamp(10)),
            boneBudget = 0.9,
            boundaryPolicy = BoneBoundaryPolicy.STRICT,
        )

        options.mode shouldBe BoneExtractionMode.OVERVIEW
        options.timestampRange shouldBe TimestampRange(Timestamp(0), Timestamp(10))
        options.boneBudget shouldBe 0.9
        options.boundaryPolicy shouldBe BoneBoundaryPolicy.STRICT
    }

    "BoneExtractionOptionsは0より大きく1以下でないbone budgetを拒否する" {
        shouldThrow<IllegalArgumentException> {
            BoneExtractionOptions(
                mode = BoneExtractionMode.LONG_LIVED,
                timestampRange = TimestampRange(Timestamp(0), Timestamp(1)),
                boneBudget = 0.0,
                boundaryPolicy = BoneBoundaryPolicy.STRICT,
            )
        }
        shouldThrow<IllegalArgumentException> {
            BoneExtractionOptions(
                mode = BoneExtractionMode.LONG_LIVED,
                timestampRange = TimestampRange(Timestamp(0), Timestamp(1)),
                boneBudget = 1.1,
                boundaryPolicy = BoneBoundaryPolicy.STRICT,
            )
        }
    }
})
