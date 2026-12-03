package domain.model.layout

/**
 * Layout coordinates.
 */
data class Coordinate(
    val x: Double,
    val y: Double,
){
    operator fun plus(o: Coordinate) = Coordinate(x + o.x, y + o.y)
    operator fun times(s: Double) = Coordinate(x * s, y * s)
    operator fun div(s: Double) = Coordinate(x / s, y / s)
}
