package domain.model.window

/** Layout window identifier suitable for a filesystem directory name. */
@JvmInline
value class WindowId(val value: String) {
    init {
        require(value.isNotBlank()) { "windowId must not be blank" }
        require(value != "." && value != "..") { "windowId must not be a relative path segment" }
        require(value.matches(SAFE_WINDOW_ID_PATTERN)) {
            "windowId contains an unsafe character"
        }
    }

    private companion object {
        val SAFE_WINDOW_ID_PATTERN = Regex("[A-Za-z0-9._-]+")
    }
}
