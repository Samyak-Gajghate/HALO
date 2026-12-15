import Foundation
import AVFoundation
import CoreAudio

func check(_ status: OSStatus) {
    if status != noErr {
        fputs("HALO audio error: \(status)\n", stderr)
        exit(1)
    }
}

func demo(_ path: String) throws {
    let player = try AVAudioPlayer(contentsOf: URL(fileURLWithPath: path))
    player.numberOfLoops = -1
    player.volume = 0.45
    player.prepareToPlay()
    while let line = readLine() {
        let fields = line.split(separator: " ")
        guard fields.count == 2, let time = Double(fields[1]) else { continue }
        player.pause()
        player.currentTime = time.truncatingRemainder(dividingBy: player.duration)
        if fields[0] == "play" && !player.play() { exit(2) }
    }
    player.stop()
}

@available(macOS 14.2, *)
func listen() {
    let tap = CATapDescription(stereoGlobalTapButExcludeProcesses: [])
    tap.name = "HALO music visualizer"
    tap.isPrivate = true
    tap.muteBehavior = .unmuted
    var tapID = AudioObjectID(kAudioObjectUnknown)
    check(AudioHardwareCreateProcessTap(tap, &tapID))
    defer { AudioHardwareDestroyProcessTap(tapID) }
    var format = AudioStreamBasicDescription()
    var addr = AudioObjectPropertyAddress(mSelector: kAudioTapPropertyFormat,
        mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    var size = UInt32(MemoryLayout.size(ofValue: format))
    check(AudioObjectGetPropertyData(tapID, &addr, 0, nil, &size, &format))
    guard format.mFormatFlags & kAudioFormatFlagIsFloat != 0,
          format.mBitsPerChannel == 32 else { exit(3) }
    let desc: [String: Any] = [
        kAudioAggregateDeviceNameKey: "HALO audio analysis",
        kAudioAggregateDeviceUIDKey: UUID().uuidString,
        kAudioAggregateDeviceIsPrivateKey: true,
        kAudioAggregateDeviceTapAutoStartKey: true,
        kAudioAggregateDeviceTapListKey: [[kAudioSubTapUIDKey: tap.uuid.uuidString,
                                           kAudioSubTapDriftCompensationKey: true]]
    ]
    var device = AudioObjectID(kAudioObjectUnknown)
    check(AudioHardwareCreateAggregateDevice(desc as CFDictionary, &device))
    defer { AudioHardwareDestroyAggregateDevice(device) }
    var proc: AudioDeviceIOProcID?
    let sampleRate = format.mSampleRate
    var phase = 0.0
    // Drop a block instead of blocking the audio callback on a slow reader.
    _ = fcntl(STDOUT_FILENO, F_SETFL, O_NONBLOCK)
    let queue = DispatchQueue(label: "halo.output")
    check(AudioDeviceCreateIOProcIDWithBlock(&proc, device, queue) { _, input, _, _, _ in
        let buffers = UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: input))
        guard let first = buffers.first, let data = first.mData else { return }
        let samples = data.assumingMemoryBound(to: Float.self)
        let channels = max(1, Int(first.mNumberChannels))
        let second = buffers.count > 1 ? buffers[1].mData?.assumingMemoryBound(to: Float.self) : nil
        var pcm = [Int16]()
        for i in 0..<(Int(first.mDataByteSize) / (4 * channels)) {
            let l = samples[i * channels]
            let r = second?[i] ?? (channels > 1 ? samples[i * channels + 1] : l)
            phase += 48000
            while phase >= sampleRate {
                pcm.append(Int16(max(-32767, min(32767, (l + r) * 16383))))
                phase -= sampleRate
            }
        }
        pcm.withUnsafeBytes { if let p = $0.baseAddress { _ = write(STDOUT_FILENO, p, $0.count) } }
    })
    check(AudioDeviceStart(device, proc))
    _ = readLine()
    AudioDeviceStop(device, proc)
    if let proc { AudioDeviceDestroyIOProcID(device, proc) }
}

if CommandLine.arguments.count == 2 {
    try demo(CommandLine.arguments[1])
} else if #available(macOS 14.2, *) {
    listen()
}
