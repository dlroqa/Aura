import Foundation

/// Level statistics over Float32 PCM samples. Keeps running sums only, never audio.
struct AudioLevelStats: Equatable, Sendable {
    private(set) var sumSquares: Double = 0
    private(set) var peak: Float = 0
    private(set) var frames: Int = 0

    mutating func add<S: Sequence>(_ samples: S) where S.Element == Float {
        for sample in samples {
            let value = Double(sample)
            sumSquares += value * value
            let magnitude = abs(sample)
            if magnitude > peak { peak = magnitude }
            frames += 1
        }
    }

    var rms: Double { frames > 0 ? (sumSquares / Double(frames)).squareRoot() : 0 }

    /// Full-scale-relative level in dB with one decimal; -999.0 for silence.
    /// Rounds half up, like `Math.round` in the Android `AudioLevels.dbfs`, so both platforms agree.
    static func dbfs(_ linear: Double) -> Double {
        guard linear > 0 else { return -999.0 }
        return (200 * log10(linear) + 0.5).rounded(.down) / 10
    }
}

/// Summary of one capture. Counts only; contains no audio.
struct CaptureSummary: Equatable, Sendable {
    var frames = 0
    var buffers = 0
    var rmsDbfs = -999.0
    var peakDbfs = -999.0
    /// Frames delivered while the app was in the background (UIApplication background state).
    var backgroundFrames = 0
    /// Frames delivered while protected data was unavailable (device locked with a passcode).
    var lockedFrames = 0

    static let empty = CaptureSummary()
}

/// Thread-safe accumulator fed from the real-time audio tap. The tap thread only takes a short
/// lock and updates sums; nothing is allocated, stored or transmitted.
final class CaptureAccumulator: @unchecked Sendable {
    private let lock = NSLock()
    private var total = AudioLevelStats()
    private var window = AudioLevelStats()
    private var buffers = 0
    private var backgroundFrames = 0
    private var lockedFrames = 0
    private var inBackground = false
    private var deviceLocked = false

    func setContext(inBackground: Bool? = nil, deviceLocked: Bool? = nil) {
        lock.lock()
        defer { lock.unlock() }
        if let inBackground { self.inBackground = inBackground }
        if let deviceLocked { self.deviceLocked = deviceLocked }
    }

    func add(_ samples: UnsafeBufferPointer<Float>) {
        lock.lock()
        defer { lock.unlock() }
        total.add(samples)
        window.add(samples)
        buffers += 1
        if inBackground { backgroundFrames += samples.count }
        if deviceLocked { lockedFrames += samples.count }
    }

    /// RMS since the previous call (for the live level meter), or nil if no audio arrived.
    func drainWindowRms() -> Double? {
        lock.lock()
        defer { lock.unlock() }
        guard window.frames > 0 else { return nil }
        let rms = window.rms
        window = AudioLevelStats()
        return rms
    }

    func summary() -> CaptureSummary {
        lock.lock()
        defer { lock.unlock() }
        return CaptureSummary(
            frames: total.frames,
            buffers: buffers,
            rmsDbfs: AudioLevelStats.dbfs(total.rms),
            peakDbfs: AudioLevelStats.dbfs(Double(total.peak)),
            backgroundFrames: backgroundFrames,
            lockedFrames: lockedFrames
        )
    }
}
