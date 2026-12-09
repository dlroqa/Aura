package io.github.dlroqa.aura

import android.Manifest
import android.annotation.SuppressLint
import android.media.AudioDeviceInfo
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.AutomaticGainControl
import android.media.audiofx.NoiseSuppressor
import android.os.Build
import android.os.SystemClock
import com.getcapacitor.JSObject
import com.getcapacitor.PermissionState
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import com.getcapacitor.annotation.Permission
import com.getcapacitor.annotation.PermissionCallback

/**
 * M0 native microphone feasibility probe.
 *
 * Opens AudioRecord for a short, bounded capture, measures levels in memory and reports what
 * the device actually delivered. Audio is never stored or transmitted. This is a foreground,
 * in-activity probe only: it does not test background or locked-screen capture (see
 * docs/validation/m0-locked-screen-feasibility.md).
 */
@CapacitorPlugin(
    name = "AuraAudioProbe",
    permissions = [Permission(strings = [Manifest.permission.RECORD_AUDIO], alias = AuraAudioProbePlugin.MIC)],
)
class AuraAudioProbePlugin : Plugin() {
    companion object {
        const val MIC = "microphone"
        private val SAMPLE_RATES = intArrayOf(48_000, 16_000)
        private const val MAX_DURATION_MS = 5_000
    }

    @PluginMethod
    fun probe(call: PluginCall) {
        if (getPermissionState(MIC) != PermissionState.GRANTED) {
            requestPermissionForAlias(MIC, call, "onMicPermission")
            return
        }
        runInBackground(call)
    }

    @PermissionCallback
    private fun onMicPermission(call: PluginCall) {
        if (getPermissionState(MIC) == PermissionState.GRANTED) {
            runInBackground(call)
        } else {
            call.resolve(baseReport(permissionLabel()).put("error", "RECORD_AUDIO permission not granted"))
        }
    }

    private fun runInBackground(call: PluginCall) {
        val duration = (call.getInt("durationMs") ?: 1_000).coerceIn(100, MAX_DURATION_MS)
        Thread({ call.resolve(capture(duration)) }, "aura-audio-probe").start()
    }

    private fun permissionLabel(): String = when (getPermissionState(MIC)) {
        PermissionState.GRANTED -> "granted"
        PermissionState.DENIED -> "denied"
        PermissionState.PROMPT, PermissionState.PROMPT_WITH_RATIONALE -> "prompt"
        else -> "unknown"
    }

    private fun baseReport(permission: String): JSObject = JSObject()
        .put("platform", "android")
        .put("permission", permission)
        .put("captured", false)

    @SuppressLint("MissingPermission") // checked in probe()/onMicPermission()
    private fun capture(durationMs: Int): JSObject {
        val report = baseReport("granted")
        val details = JSObject()
            .put("sdkInt", Build.VERSION.SDK_INT)
            .put("manufacturer", Build.MANUFACTURER)
            .put("model", Build.MODEL)
            .put("audioSource", "VOICE_COMMUNICATION")
            .put("aecAvailable", AcousticEchoCanceler.isAvailable())
            .put("nsAvailable", NoiseSuppressor.isAvailable())
            .put("agcAvailable", AutomaticGainControl.isAvailable())

        for (rate in SAMPLE_RATES) {
            val minBuf = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
            if (minBuf <= 0) {
                details.put("rate${rate}Supported", false)
                continue
            }
            val bufferBytes = minBuf * 2
            val record = try {
                AudioRecord(
                    MediaRecorder.AudioSource.VOICE_COMMUNICATION,
                    rate,
                    AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT,
                    bufferBytes,
                )
            } catch (e: Exception) {
                details.put("rate${rate}Error", e.toString())
                continue
            }
            if (record.state != AudioRecord.STATE_INITIALIZED) {
                details.put("rate${rate}Error", "AudioRecord not initialized")
                record.release()
                continue
            }
            val aec = if (AcousticEchoCanceler.isAvailable()) AcousticEchoCanceler.create(record.audioSessionId) else null
            try {
                aec?.enabled = true
                val buf = ShortArray(bufferBytes / 2)
                val levels = AudioLevels()
                record.startRecording()
                val started = SystemClock.elapsedRealtime()
                while (SystemClock.elapsedRealtime() - started < durationMs) {
                    val n = record.read(buf, 0, buf.size)
                    if (n < 0) {
                        details.put("readError", n)
                        break
                    }
                    levels.add(buf, n)
                }
                val elapsed = SystemClock.elapsedRealtime() - started
                val routed = record.routedDevice
                record.stop()
                val frames = levels.frames
                details.put("bufferSizeBytes", bufferBytes)
                    .put("framesRead", frames)
                    .put("aecEnabled", aec?.enabled ?: false)
                    .put("routedDeviceType", routed?.type ?: -1)
                    .put("routedDeviceIsBuiltInMic", routed?.type == AudioDeviceInfo.TYPE_BUILTIN_MIC)
                return report
                    .put("captured", frames > 0)
                    .put("sampleRate", rate)
                    .put("channelCount", 1)
                    .put("durationMs", elapsed)
                    .put("rmsDbfs", AudioLevels.dbfs(levels.rms()))
                    .put("peakDbfs", AudioLevels.dbfs(levels.peak / 32768.0))
                    .put("echoCancellation", aec?.enabled ?: false)
                    .put("details", details)
            } catch (e: Exception) {
                details.put("rate${rate}Error", e.toString())
            } finally {
                aec?.release()
                record.release()
            }
        }
        return report.put("error", "No supported capture configuration").put("details", details)
    }
}
