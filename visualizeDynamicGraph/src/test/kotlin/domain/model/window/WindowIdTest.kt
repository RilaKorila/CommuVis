package domain.model.window

import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.shouldBe

class WindowIdTest : StringSpec({
    "filesystem-safeな識別子を保持する" {
        WindowId("window-index-0__range-0-4").value shouldBe "window-index-0__range-0-4"
    }

    "空・path区切り・相対path segmentを拒否する" {
        listOf("", " ", "window/child", "window\\child", ".", "..").forEach { value ->
            shouldThrow<IllegalArgumentException> { WindowId(value) }
        }
    }
})
