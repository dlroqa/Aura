import XCTest
@testable import App

final class AudioLevelsTests: XCTestCase {
    func testDbfsMatchesAndroidRounding() {
        XCTAssertEqual(AudioLevelStats.dbfs(1), 0)
        XCTAssertEqual(AudioLevelStats.dbfs(0.5), -6.0)
        XCTAssertEqual(AudioLevelStats.dbfs(0.1), -20.0)
        XCTAssertEqual(AudioLevelStats.dbfs(0), -999.0)
        XCTAssertEqual(AudioLevelStats.dbfs(-1), -999.0)
    }

    func testStatsAccumulate() {
        var stats = AudioLevelStats()
        stats.add([0.5, -0.5, 0.5, -0.5] as [Float])
        XCTAssertEqual(stats.frames, 4)
        XCTAssertEqual(stats.peak, 0.5)
        XCTAssertEqual(stats.rms, 0.5, accuracy: 1e-9)
        XCTAssertEqual(AudioLevelStats().rms, 0)
    }

    func testAccumulatorCountsBackgroundAndLockedFrames() {
        let accumulator = CaptureAccumulator()
        let samples: [Float] = Array(repeating: 0.25, count: 100)
        samples.withUnsafeBufferPointer { accumulator.add($0) }
        accumulator.setContext(inBackground: true)
        samples.withUnsafeBufferPointer { accumulator.add($0) }
        accumulator.setContext(deviceLocked: true)
        samples.withUnsafeBufferPointer { accumulator.add($0) }

        let summary = accumulator.summary()
        XCTAssertEqual(summary.frames, 300)
        XCTAssertEqual(summary.buffers, 3)
        XCTAssertEqual(summary.backgroundFrames, 200)
        XCTAssertEqual(summary.lockedFrames, 100)
        XCTAssertEqual(summary.peakDbfs, -12.0)

        XCTAssertEqual(accumulator.drainWindowRms() ?? 0, 0.25, accuracy: 1e-6)
        XCTAssertNil(accumulator.drainWindowRms(), "window resets after draining")
    }

    func testActivationToneIsShortQuietAndClickFree() {
        let samples = ActivationTone.samples(sampleRate: 48_000)
        XCTAssertEqual(samples.count, 7_200)
        XCTAssertEqual(samples.first, 0)
        XCTAssertLessThanOrEqual(samples.map { abs($0) }.max() ?? 1, 0.2)
        XCTAssertLessThan(abs(samples.last ?? 1), 0.01)
    }
}
