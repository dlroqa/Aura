package io.github.dlroqa.aura

import org.junit.Assert.assertEquals
import org.junit.Test

class AudioLevelsTest {
    @Test
    fun silenceIsMinusInfinitySentinel() {
        val l = AudioLevels()
        l.add(ShortArray(100), 100)
        assertEquals(0.0, l.rms(), 0.0)
        assertEquals(-999.0, AudioLevels.dbfs(l.rms()), 0.0)
        assertEquals(100L, l.frames)
    }

    @Test
    fun halfScaleSquareWave() {
        val l = AudioLevels()
        val buf = ShortArray(4) { if (it % 2 == 0) 16384 else -16384 }
        l.add(buf, buf.size)
        assertEquals(0.5, l.rms(), 1e-9)
        assertEquals(16384, l.peak)
        assertEquals(-6.0, AudioLevels.dbfs(l.rms()), 0.05)
    }

    @Test
    fun onlyCountsReadSamples() {
        val l = AudioLevels()
        l.add(shortArrayOf(32767, 32767, 0, 0), 2)
        assertEquals(2L, l.frames)
        assertEquals(0.0, AudioLevels.dbfs(l.rms()), 0.05)
    }
}
