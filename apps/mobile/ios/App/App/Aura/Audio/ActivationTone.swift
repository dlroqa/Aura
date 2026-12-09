import AVFoundation

/// Short audible cue that the microphone session has started (App Review guideline 2.5.14
/// asks for a clear visual and/or audible indication when recording).
@MainActor
final class ActivationTone {
    private let player: AVAudioPlayerNode
    private let buffer: AVAudioPCMBuffer?

    init(engine: AVAudioEngine) {
        let mixerRate = engine.mainMixerNode.outputFormat(forBus: 0).sampleRate
        let player = AVAudioPlayerNode()
        let buffer = Self.makeBuffer(sampleRate: mixerRate > 0 ? mixerRate : 48_000)
        if let buffer {
            engine.attach(player)
            engine.connect(player, to: engine.mainMixerNode, format: buffer.format)
        }
        self.player = player
        self.buffer = buffer
    }

    func play() {
        guard let buffer else { return }
        player.scheduleBuffer(buffer, completionHandler: nil)
        player.play()
    }

    private static func makeBuffer(sampleRate: Double) -> AVAudioPCMBuffer? {
        let samples = Self.samples(sampleRate: sampleRate)
        guard let format = AVAudioFormat(standardFormatWithSampleRate: sampleRate, channels: 1),
              let pcm = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(samples.count)),
              let channel = pcm.floatChannelData?[0] else { return nil }
        pcm.frameLength = AVAudioFrameCount(samples.count)
        for (index, sample) in samples.enumerated() { channel[index] = sample }
        return pcm
    }

    /// Sine burst with linear fade-in/out to avoid clicks.
    nonisolated static func samples(
        sampleRate: Double,
        frequency: Double = 880,
        seconds: Double = 0.15,
        amplitude: Float = 0.2,
        fadeSeconds: Double = 0.01
    ) -> [Float] {
        let count = max(0, Int(sampleRate * seconds))
        let fade = max(1, Int(sampleRate * fadeSeconds))
        return (0..<count).map { index in
            let envelope = Float(min(1, Double(min(index, count - 1 - index)) / Double(fade)))
            let phase = 2 * Double.pi * frequency * Double(index) / sampleRate
            return amplitude * envelope * Float(sin(phase))
        }
    }
}
