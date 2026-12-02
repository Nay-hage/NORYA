import AVFAudio
import Flutter
import OSLog
import Security
import Speech
import UIKit

@main
@objc class AppDelegate: FlutterAppDelegate, FlutterImplicitEngineDelegate {
  private var voiceChannel: VoiceChannel?
  private var appInfoChannel: AppInfoChannel?
  private var deviceCredentialChannel: DeviceCredentialChannel?

  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)
    voiceChannel = VoiceChannel(
      messenger: engineBridge.applicationRegistrar.messenger()
    )
    appInfoChannel = AppInfoChannel(
      messenger: engineBridge.applicationRegistrar.messenger()
    )
    deviceCredentialChannel = DeviceCredentialChannel(
      messenger: engineBridge.applicationRegistrar.messenger()
    )
  }
}

private final class DeviceCredentialChannel {
  private static let service = "com.multimediaai.norya.device-auth"
  private static let account = "device-credential-v1"
  private static let maximumCredentialBytes = 8_192
  private let channel: FlutterMethodChannel

  init(messenger: FlutterBinaryMessenger) {
    channel = FlutterMethodChannel(
      name: "com.multimediaai.norya/device_credential",
      binaryMessenger: messenger
    )
    channel.setMethodCallHandler { call, result in
      switch call.method {
      case "read":
        Self.read(result: result)
      case "write":
        Self.write(call.arguments, result: result)
      case "delete":
        Self.delete(result: result)
      default:
        result(FlutterMethodNotImplemented)
      }
    }
  }

  private static func read(result: @escaping FlutterResult) {
    var query = baseQuery()
    query[kSecReturnData as String] = true
    query[kSecMatchLimit as String] = kSecMatchLimitOne
    var item: CFTypeRef?
    let status = SecItemCopyMatching(query as CFDictionary, &item)
    if status == errSecItemNotFound {
      result(nil)
      return
    }
    guard
      status == errSecSuccess,
      let data = item as? Data,
      let value = String(data: data, encoding: .utf8)
    else {
      keychainError("keychain_read_failed", status: status, result: result)
      return
    }
    result(value)
  }

  private static func write(_ arguments: Any?, result: @escaping FlutterResult) {
    guard
      let values = arguments as? [String: Any],
      let value = values["value"] as? String,
      let data = value.data(using: .utf8),
      !data.isEmpty,
      data.count <= maximumCredentialBytes
    else {
      result(
        FlutterError(
          code: "keychain_invalid_value",
          message: "The device credential payload is invalid.",
          details: nil
        )
      )
      return
    }

    let attributes = [kSecValueData as String: data]
    let updateStatus = SecItemUpdate(
      baseQuery() as CFDictionary,
      attributes as CFDictionary
    )
    if updateStatus == errSecSuccess {
      result(nil)
      return
    }
    guard updateStatus == errSecItemNotFound else {
      keychainError("keychain_write_failed", status: updateStatus, result: result)
      return
    }

    var addQuery = baseQuery()
    addQuery[kSecValueData as String] = data
    addQuery[kSecAttrAccessible as String] =
      kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
    let addStatus = SecItemAdd(addQuery as CFDictionary, nil)
    guard addStatus == errSecSuccess else {
      keychainError("keychain_write_failed", status: addStatus, result: result)
      return
    }
    result(nil)
  }

  private static func delete(result: @escaping FlutterResult) {
    let status = SecItemDelete(baseQuery() as CFDictionary)
    guard status == errSecSuccess || status == errSecItemNotFound else {
      keychainError("keychain_delete_failed", status: status, result: result)
      return
    }
    result(nil)
  }

  private static func baseQuery() -> [String: Any] {
    [
      kSecClass as String: kSecClassGenericPassword,
      kSecAttrService as String: service,
      kSecAttrAccount as String: account,
    ]
  }

  private static func keychainError(
    _ code: String,
    status: OSStatus,
    result: @escaping FlutterResult
  ) {
    result(
      FlutterError(
        code: code,
        message: "The iOS Keychain operation failed.",
        details: ["status": status]
      )
    )
  }
}

private final class AppInfoChannel {
  private let channel: FlutterMethodChannel

  init(messenger: FlutterBinaryMessenger) {
    channel = FlutterMethodChannel(
      name: "com.multimediaai.norya/app_info",
      binaryMessenger: messenger
    )
    channel.setMethodCallHandler { call, result in
      guard call.method == "version" else {
        result(FlutterMethodNotImplemented)
        return
      }
      let bundle = Bundle.main
      result([
        "version": bundle.object(
          forInfoDictionaryKey: "CFBundleShortVersionString"
        ) as? String ?? "unknown",
        "buildNumber": bundle.object(
          forInfoDictionaryKey: "CFBundleVersion"
        ) as? String ?? "unknown",
      ])
    }
  }
}

private final class VoiceChannel: NSObject, AVSpeechSynthesizerDelegate {
  private static let selectedVoiceDefaultsKey =
    "com.multimediaai.norya.selected-synthesis-voice.v1"

  private struct SpeechProfile {
    let rateMultiplier: Float
    let pitchMultiplier: Float
  }

  private let synthesizer = AVSpeechSynthesizer()
  private let logger = Logger(
    subsystem: Bundle.main.bundleIdentifier ?? "com.multimediaai.multimediaAi",
    category: "voice"
  )
  private var completions: [ObjectIdentifier: FlutterResult] = [:]
  private var reportedVoiceIdentifiers = Set<String>()

  init(messenger: FlutterBinaryMessenger) {
    super.init()
    synthesizer.delegate = self
    let channel = FlutterMethodChannel(
      name: "com.multimediaai.zela/voice",
      binaryMessenger: messenger
    )
    channel.setMethodCallHandler { [weak self] call, result in
      self?.handle(call, result: result)
    }
  }

  private func handle(_ call: FlutterMethodCall, result: @escaping FlutterResult) {
    switch call.method {
    case "permissionStatus":
      result([
        "microphone": microphonePermission(),
        "speechRecognition": speechRecognitionPermission(),
      ])
    case "voices":
      result(preferredVoices().map(Self.voiceMetadata))
    case "voiceDiagnostics":
      var diagnostics: [String: Any] = [
        "voices": preferredVoices().map(Self.voiceMetadata)
      ]
      if let selectedVoice = UserDefaults.standard.dictionary(
        forKey: Self.selectedVoiceDefaultsKey
      ) {
        diagnostics["selectedVoice"] = selectedVoice
      }
      result(diagnostics)
    case "speak":
      speak(call.arguments, result: result)
    case "stop":
      interruptAll()
      result(nil)
    default:
      result(FlutterMethodNotImplemented)
    }
  }

  private func speak(_ arguments: Any?, result: @escaping FlutterResult) {
    guard
      let values = arguments as? [String: Any],
      let text = values["text"] as? String,
      let voiceIdentifier = values["voiceIdentifier"] as? String,
      !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    else {
      result(
        FlutterError(
          code: "voice_unavailable",
          message: "The selected speech voice is unavailable.",
          details: nil
        )
      )
      return
    }

    let requestedLanguage = values["language"] as? String
    guard let voice = resolvedVoice(
      identifier: voiceIdentifier,
      language: requestedLanguage
    ) else {
      result(
        FlutterError(
          code: "voice_unavailable",
          message: "No compatible speech voice is installed.",
          details: nil
        )
      )
      return
    }

    reportSelectedVoiceIfNeeded(voice)

    interruptAll()
    let utterance = AVSpeechUtterance(string: text)
    utterance.voice = voice
    let profile = Self.speechProfile(for: voice.language)
    utterance.rate = min(
      max(
        AVSpeechUtteranceDefaultSpeechRate * profile.rateMultiplier,
        AVSpeechUtteranceMinimumSpeechRate
      ),
      AVSpeechUtteranceMaximumSpeechRate
    )
    utterance.pitchMultiplier = profile.pitchMultiplier
    utterance.preUtteranceDelay = 0.08
    completions[ObjectIdentifier(utterance)] = result
    synthesizer.speak(utterance)
  }

  private func preferredVoices() -> [AVSpeechSynthesisVoice] {
    AVSpeechSynthesisVoice.speechVoices()
      .enumerated()
      .sorted { lhs, rhs in
        let lhsRank = Self.qualityRank(for: lhs.element)
        let rhsRank = Self.qualityRank(for: rhs.element)
        if lhsRank != rhsRank {
          return lhsRank > rhsRank
        }
        return lhs.offset < rhs.offset
      }
      .map(\.element)
  }

  private func resolvedVoice(
    identifier: String,
    language: String?
  ) -> AVSpeechSynthesisVoice? {
    if let selected = AVSpeechSynthesisVoice(identifier: identifier) {
      return selected
    }

    guard let language, !language.isEmpty else {
      return nil
    }
    let normalizedLanguage = language.lowercased()
    let languageCode = normalizedLanguage.split(separator: "-").first
    if languageCode == "ar" {
      let languageVoices = preferredVoices().filter {
        $0.language.lowercased().split(separator: "-").first == languageCode
      }
      return languageVoices.enumerated().sorted { lhs, rhs in
        let lhsDialect = Self.arabicDialectRank(lhs.element.language)
        let rhsDialect = Self.arabicDialectRank(rhs.element.language)
        if lhsDialect != rhsDialect {
          return lhsDialect < rhsDialect
        }
        let lhsQuality = Self.qualityRank(for: lhs.element)
        let rhsQuality = Self.qualityRank(for: rhs.element)
        if lhsQuality != rhsQuality {
          return lhsQuality > rhsQuality
        }
        let lhsLocale = Self.arabicLocaleRank(lhs.element.language)
        let rhsLocale = Self.arabicLocaleRank(rhs.element.language)
        if lhsLocale != rhsLocale {
          return lhsLocale < rhsLocale
        }
        return lhs.offset < rhs.offset
      }.first?.element
    }

    let exactLocale = preferredVoices().first {
      $0.language.lowercased() == normalizedLanguage
    }
    if let exactLocale {
      return exactLocale
    }

    return preferredVoices().first {
      $0.language.lowercased().split(separator: "-").first == languageCode
    }
  }

  private func reportSelectedVoiceIfNeeded(_ voice: AVSpeechSynthesisVoice) {
    let metadata = Self.voiceMetadata(voice)
    UserDefaults.standard.set(
      metadata,
      forKey: Self.selectedVoiceDefaultsKey
    )
    guard reportedVoiceIdentifiers.insert(voice.identifier).inserted else {
      return
    }
    logger.info("Synthesis voice selected name=\(voice.name, privacy: .public) identifier=\(voice.identifier, privacy: .public) locale=\(voice.language, privacy: .public) quality=\(Self.qualityLabel(for: voice), privacy: .public)")
  }

  private static func arabicLocaleRank(_ locale: String) -> Int {
    switch locale.replacingOccurrences(of: "_", with: "-").lowercased() {
    case "ar-lb":
      return 0
    case "ar-sa":
      return 1
    case "ar-ae":
      return 2
    default:
      return 3
    }
  }

  private static func arabicDialectRank(_ locale: String) -> Int {
    arabicLocaleRank(locale) == 0 ? 0 : 1
  }

  private static func voiceMetadata(
    _ voice: AVSpeechSynthesisVoice
  ) -> [String: String] {
    [
      "identifier": voice.identifier,
      "name": voice.name,
      "language": voice.language,
      "quality": qualityLabel(for: voice),
    ]
  }

  private static func qualityRank(for voice: AVSpeechSynthesisVoice) -> Int {
    if #available(iOS 16.0, *), voice.quality == .premium {
      return 3
    }
    if voice.quality == .enhanced {
      return 2
    }
    return 1
  }

  private static func qualityLabel(for voice: AVSpeechSynthesisVoice) -> String {
    if #available(iOS 16.0, *), voice.quality == .premium {
      return "premium"
    }
    if voice.quality == .enhanced {
      return "enhanced"
    }
    return "default"
  }

  private static func speechProfile(for language: String) -> SpeechProfile {
    switch language.lowercased().split(separator: "-").first {
    case "ar":
      return SpeechProfile(rateMultiplier: 0.92, pitchMultiplier: 1.0)
    case "fr":
      return SpeechProfile(rateMultiplier: 0.96, pitchMultiplier: 1.0)
    default:
      return SpeechProfile(rateMultiplier: 0.98, pitchMultiplier: 1.0)
    }
  }

  private func interruptAll() {
    let pending = Array(completions.values)
    completions.removeAll()
    pending.forEach { $0("interrupted") }
    synthesizer.stopSpeaking(at: .immediate)
  }

  private func microphonePermission() -> String {
    switch AVAudioSession.sharedInstance().recordPermission {
    case .granted:
      return "granted"
    case .denied:
      return "denied"
    case .undetermined:
      return "undetermined"
    @unknown default:
      return "unknown"
    }
  }

  private func speechRecognitionPermission() -> String {
    switch SFSpeechRecognizer.authorizationStatus() {
    case .authorized:
      return "granted"
    case .denied:
      return "denied"
    case .restricted:
      return "restricted"
    case .notDetermined:
      return "undetermined"
    @unknown default:
      return "unknown"
    }
  }

  func speechSynthesizer(
    _ synthesizer: AVSpeechSynthesizer,
    didFinish utterance: AVSpeechUtterance
  ) {
    finish(utterance, outcome: "completed")
  }

  func speechSynthesizer(
    _ synthesizer: AVSpeechSynthesizer,
    didCancel utterance: AVSpeechUtterance
  ) {
    finish(utterance, outcome: "interrupted")
  }

  private func finish(_ utterance: AVSpeechUtterance, outcome: String) {
    completions.removeValue(forKey: ObjectIdentifier(utterance))?(outcome)
  }
}
