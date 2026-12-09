package io.github.dlroqa.aura

import kotlin.math.abs
import kotlin.math.log10
import kotlin.math.sqrt

/** Accumulates PCM16 level statistics without keeping any audio. */
class AudioLevels {
    private var sumSquares = 0.0
    var peak = 0
        private set
    var frames = 0L
        private set

    fun add(buf: ShortArray, n: Int) {
        for (i in 0 until n) {
            val s = buf[i].toInt()
            sumSquares += s.toDouble() * s
            if (abs(s) > peak) peak = abs(s)
        }
        frames += n
    }

    fun rms(): Double = if (frames > 0) sqrt(sumSquares / frames) / 32768.0 else 0.0

    companion object {
        /** Full-scale-relative level in dB, one decimal; -999.0 for silence. */
        fun dbfs(x: Double): Double = if (x > 0) Math.round(200 * log10(x)) / 10.0 else -999.0
    }
}
