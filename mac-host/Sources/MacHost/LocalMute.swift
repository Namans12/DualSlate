import CoreAudio
import Darwin
import Foundation

// "Mute Mac speakers": sound plays on the tablet only while streaming, and the
// Mac gets back exactly the mute state it had before.

// The few CoreAudio calls the logic below needs; --selftest swaps in fake devices.
struct MuteDevices {
    var current: () -> AudioObjectID?                 // default output device
    var isMuted: (AudioObjectID) -> Bool?             // nil = no mute control (some HDMI displays)
    var setMuted: (AudioObjectID, Bool) -> Bool
    var uid: (AudioObjectID) -> String?               // survives unplugging; the numeric id does not
    var find: (String) -> AudioObjectID?
}

// Which devices we muted, and how to give them back. Not thread-safe by itself:
// LocalMute runs it on one queue.
final class MuteHold {
    private let devices: MuteDevices
    private let willMute: ([String]) -> Void          // told every device we took over, BEFORE it is muted
    private(set) var holding = false
    private var known: Set<String> = []               // devices whose earlier state we have looked at
    private var taken: [(key: String, device: AudioObjectID)] = []  // audible until we muted them

    init(devices: MuteDevices, willMute: @escaping ([String]) -> Void) {
        self.devices = devices
        self.willMute = willMute
    }

    // Returns false if the current output has no mute control.
    func begin() -> Bool {
        holding = true
        return assertMuted()
    }

    // Mutes the current output unless it already is. Called at the start, when a
    // volume key un-mutes it, and when the output device changes. It never writes
    // a value that is already set, so it can't set off its own change listener.
    @discardableResult
    func assertMuted() -> Bool {
        guard holding, let device = devices.current(), let muted = devices.isMuted(device) else { return false }
        let key = devices.uid(device) ?? "id:\(device)"
        let firstLook = known.insert(key).inserted
        if muted { return true }                      // the user's own mute, or still ours
        if firstLook {
            taken.append((key, device))
            willMute(taken.map(\.key))
        }
        return devices.setMuted(device, true)
    }

    // Un-mutes every device that was audible before we took it over (also one that
    // is no longer the default, e.g. the speakers after headphones were plugged
    // in), and leaves devices the user had muted alone. True if anything was un-muted.
    func end() -> Bool {
        guard holding else { return false }
        holding = false
        var restored = false
        for (key, device) in taken where devices.setMuted(devices.find(key) ?? device, false) {
            restored = true
        }
        taken.removeAll()
        known.removeAll()
        return restored
    }
}

enum LocalMute {
    // Every mute change goes through this queue, so nothing can mute the Mac again
    // after end() (the sender's 0.5 s check used to be able to).
    private static let queue = DispatchQueue(label: "local-mute")
    private static let hold = MuteHold(devices: coreAudio, willMute: writeMarker)

    // Mutes the Mac for as long as the stream runs. Volume keys (and the volume
    // slider) un-mute the output device; a CoreAudio listener re-mutes within
    // milliseconds, where the 0.5 s check alone let up to half a second of sound out.
    static func begin() -> Bool {
        queue.sync {
            guard !hold.holding else { return true }
            let muted = hold.begin()
            AudioObjectAddPropertyListenerBlock(AudioObjectID(kAudioObjectSystemObject), &defaultDeviceAddress,
                                                queue, deviceChanged)
            watch(coreAudio.current())
            return muted
        }
    }

    // Backstop for drivers that don't report a mute change.
    static func reassert() {
        queue.sync { _ = hold.assertMuted() }
    }

    // Safe to call when nothing is held. True if the Mac was un-muted, false if it
    // was left muted because the user had muted it.
    @discardableResult
    static func end() -> Bool {
        queue.sync {
            guard hold.holding else { return false }
            AudioObjectRemovePropertyListenerBlock(AudioObjectID(kAudioObjectSystemObject), &defaultDeviceAddress,
                                                   queue, deviceChanged)
            watch(nil)
            let restored = hold.end()
            removeMarker()
            return restored
        }
    }

    // ---- listeners (all on `queue`) ----

    private static var watched: AudioObjectID = 0
    private static var muteAddress = AudioObjectPropertyAddress(
        mSelector: kAudioDevicePropertyMute,
        mScope: kAudioObjectPropertyScopeOutput,
        mElement: kAudioObjectPropertyElementMain)
    private static var defaultDeviceAddress = AudioObjectPropertyAddress(
        mSelector: kAudioHardwarePropertyDefaultOutputDevice,
        mScope: kAudioObjectPropertyScopeGlobal,
        mElement: kAudioObjectPropertyElementMain)
    private static let muteChanged: AudioObjectPropertyListenerBlock = { _, _ in
        hold.assertMuted()
    }
    private static let deviceChanged: AudioObjectPropertyListenerBlock = { _, _ in
        guard hold.holding else { return }
        watch(coreAudio.current())
        hold.assertMuted()
    }

    private static func watch(_ device: AudioObjectID?) {
        if watched != 0 {
            AudioObjectRemovePropertyListenerBlock(watched, &muteAddress, queue, muteChanged)
            watched = 0
        }
        if let device, AudioObjectAddPropertyListenerBlock(device, &muteAddress, queue, muteChanged) == noErr {
            watched = device
        }
    }

    // ---- crash recovery ----
    // While devices are muted by us, a marker file names this process and those
    // devices, so a force-killed host doesn't leave the Mac silent: the next start
    // un-mutes them. First line: PID. Then one device UID per line.

    private static var markerURL: URL {
        let dir = FileManager.default.urls(for: .applicationSupportDirectory,
                                           in: .userDomainMask)[0]
            .appendingPathComponent("ExtendedDisplay", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir.appendingPathComponent("local-muted.flag")
    }

    private static func writeMarker(_ devices: [String]) {
        try? Data(markerText(pid: getpid(), devices: devices).utf8).write(to: markerURL)
    }

    private static func removeMarker() {
        try? FileManager.default.removeItem(at: markerURL)
    }

    static func markerText(pid: pid_t, devices: [String]) -> String {
        ([String(pid)] + devices).joined(separator: "\n")
    }

    static func parseMarker(_ text: String) -> (pid: pid_t?, devices: [String]) {
        let lines = text.split(separator: "\n").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
        return (lines.first.flatMap { pid_t($0) }, Array(lines.dropFirst()))
    }

    // Self-heal: if a prior run muted the Mac and died before restoring.
    static func restoreIfNeeded() {
        guard let data = try? Data(contentsOf: markerURL) else { return }
        let marker = parseMarker(String(decoding: data, as: UTF8.self))
        // Still owned by a running MacHost: its mute is current, not left over
        // (a second start, or just --selftest, must not undo it).
        if let pid = marker.pid, isMacHost(pid) { return }
        if marker.devices.isEmpty {
            // Written by a version that didn't record devices.
            if let device = coreAudio.current() { _ = coreAudio.setMuted(device, false) }
        } else {
            for key in marker.devices {
                if let device = coreAudio.find(key) { _ = coreAudio.setMuted(device, false) }
            }
        }
        removeMarker()
        print("Desktop audio: restored the Mac's muted output from a previous run.")
    }

    // True if `pid` is another live process whose executable is named MacHost (so a
    // PID reused by an unrelated process after a crash doesn't count).
    private static func isMacHost(_ pid: pid_t) -> Bool {
        guard pid > 0, pid != getpid(), kill(pid, 0) == 0 || errno == EPERM else { return false }
        var buffer = [CChar](repeating: 0, count: 4 * Int(MAXPATHLEN))
        guard proc_pidpath(pid, &buffer, UInt32(buffer.count)) > 0 else { return false }
        return URL(fileURLWithPath: String(cString: buffer)).lastPathComponent == "MacHost"
    }

    // ---- CoreAudio ----

    private static let coreAudio = MuteDevices(
        current: {
            var address = AudioObjectPropertyAddress(
                mSelector: kAudioHardwarePropertyDefaultOutputDevice,
                mScope: kAudioObjectPropertyScopeGlobal,
                mElement: kAudioObjectPropertyElementMain)
            var device = AudioObjectID(0)
            var size = UInt32(MemoryLayout<AudioObjectID>.size)
            let status = AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject),
                                                    &address, 0, nil, &size, &device)
            return status == noErr && device != 0 ? device : nil
        },
        isMuted: { device in
            var address = outputMute()
            var value: UInt32 = 0
            var size = UInt32(MemoryLayout<UInt32>.size)
            guard AudioObjectHasProperty(device, &address),
                  AudioObjectGetPropertyData(device, &address, 0, nil, &size, &value) == noErr else { return nil }
            return value != 0
        },
        setMuted: { device, mute in
            var address = outputMute()
            var value: UInt32 = mute ? 1 : 0
            return AudioObjectSetPropertyData(device, &address, 0, nil,
                                              UInt32(MemoryLayout<UInt32>.size), &value) == noErr
        },
        uid: { deviceUID($0) },
        find: { uid in allDevices().first { deviceUID($0) == uid } })

    private static func outputMute() -> AudioObjectPropertyAddress {
        AudioObjectPropertyAddress(mSelector: kAudioDevicePropertyMute,
                                   mScope: kAudioObjectPropertyScopeOutput,
                                   mElement: kAudioObjectPropertyElementMain)
    }

    private static func deviceUID(_ device: AudioObjectID) -> String? {
        var address = AudioObjectPropertyAddress(mSelector: kAudioDevicePropertyDeviceUID,
                                                 mScope: kAudioObjectPropertyScopeGlobal,
                                                 mElement: kAudioObjectPropertyElementMain)
        var value: Unmanaged<CFString>?
        var size = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
        guard AudioObjectGetPropertyData(device, &address, 0, nil, &size, &value) == noErr else { return nil }
        return value?.takeRetainedValue() as String?
    }

    private static func allDevices() -> [AudioObjectID] {
        var address = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyDevices,
                                                 mScope: kAudioObjectPropertyScopeGlobal,
                                                 mElement: kAudioObjectPropertyElementMain)
        let system = AudioObjectID(kAudioObjectSystemObject)
        var size: UInt32 = 0
        guard AudioObjectGetPropertyDataSize(system, &address, 0, nil, &size) == noErr, size > 0 else { return [] }
        var devices = [AudioObjectID](repeating: 0, count: Int(size) / MemoryLayout<AudioObjectID>.size)
        guard AudioObjectGetPropertyData(system, &address, 0, nil, &size, &devices) == noErr else { return [] }
        return devices
    }
}
