// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class AppLocalizationsEn extends AppLocalizations {
  AppLocalizationsEn([String locale = 'en']) : super(locale);

  @override
  String get appTitle => 'NORYA';

  @override
  String get appSubtitle => 'Your voice-first visual assistant';

  @override
  String get home => 'Home';

  @override
  String get liveCamera => 'Live camera';

  @override
  String get askAi => 'Ask NORYA';

  @override
  String get history => 'History';

  @override
  String get settings => 'Settings';

  @override
  String get homeHeadline => 'Meet NORYA';

  @override
  String get homeDescription =>
      'NORYA helps you understand what is around you through stored visual memories and the live camera.';

  @override
  String get quickActions => 'Quick actions';

  @override
  String get askAboutMemories => 'Ask about stored images';

  @override
  String get askAboutMemoriesDescription =>
      'Ask a question in English, French, or Arabic.';

  @override
  String get openLiveCamera => 'Open live camera';

  @override
  String get openLiveCameraDescription =>
      'Review the camera controls and connection status.';

  @override
  String get open => 'Open';

  @override
  String get connectionStatus => 'Backend connection';

  @override
  String get backendConfigured => 'Backend address configured';

  @override
  String get backendNotConfigured => 'Backend address not configured';

  @override
  String get configureInSettings =>
      'Configure the FastAPI address in Settings before asking a question.';

  @override
  String get recentActivity => 'Recent activity';

  @override
  String get noRecentActivity => 'No questions asked yet.';

  @override
  String historyItems(int count) {
    return '$count saved questions';
  }

  @override
  String get liveCameraTitle => 'Live camera';

  @override
  String get cameraPlaceholder => 'Camera preview';

  @override
  String get cameraNotConnected => 'Camera not connected';

  @override
  String get streamingNotConnectedExplanation =>
      'The camera is off. Start it to stream video securely to your configured backend.';

  @override
  String get startCamera => 'Start camera';

  @override
  String get stopCamera => 'Stop camera';

  @override
  String get cameraStarting => 'Starting the camera…';

  @override
  String get cameraConnecting => 'Connecting to the backend…';

  @override
  String get cameraTransportConnected =>
      'Connected to the backend. Waiting for camera video…';

  @override
  String get cameraReconnecting =>
      'The live connection was interrupted. Reconnecting…';

  @override
  String get cameraFallingBack =>
      'The 1080p encoder did not start. Retrying once at 720p…';

  @override
  String get cameraStreaming => 'Camera connected and streaming.';

  @override
  String get cameraStopping => 'Stopping the camera…';

  @override
  String get cameraPermissionDenied =>
      'Camera access was denied. Allow camera access in iPhone Settings and try again.';

  @override
  String get cameraUnavailableMessage =>
      'The camera is unavailable. Check that another app is not using it and try again.';

  @override
  String get cameraConnectionFailed =>
      'The live camera session ended unexpectedly. Start the camera again. If this repeats, check the connection diagnostics.';

  @override
  String get cameraRecoveryFailed =>
      'The live camera could not reconnect within 10 seconds. Check Wi-Fi and start the camera again.';

  @override
  String get cameraTerminalReconnectFailed =>
      'The live camera session ended and its one automatic reconnection attempt did not succeed. Start the camera again.';

  @override
  String get cameraMediaNotFlowing =>
      'The backend connection succeeded, but camera video did not start at 1080p or 720p. Stop the camera and try again.';

  @override
  String get askAiTitle => 'Ask NORYA';

  @override
  String get askDescription =>
      'Ask about previously captured images. Answers use semantic retrieval and grounded visual evidence.';

  @override
  String get questionLabel => 'Your question';

  @override
  String get questionHint => 'For example: Where did I last see my phone?';

  @override
  String get english => 'English';

  @override
  String get french => 'French';

  @override
  String get arabic => 'Arabic';

  @override
  String get askButton => 'Ask NORYA';

  @override
  String get askingStatus =>
      'Retrieving visual evidence and preparing an answer…';

  @override
  String get answer => 'Answer';

  @override
  String get uncertainAnswer => 'The available evidence may be incomplete.';

  @override
  String get evidence => 'Evidence';

  @override
  String frameEvidence(int frameId, String similarity) {
    return 'Frame $frameId · similarity $similarity';
  }

  @override
  String get noEvidence => 'No supporting frames were returned.';

  @override
  String get askEmpty => 'Enter a question before asking AI.';

  @override
  String get invalidBackendUrl =>
      'Enter a complete backend address beginning with http:// or https://.';

  @override
  String get connectionFailed =>
      'Could not reach the backend. Check the address and network connection.';

  @override
  String get dnsResolutionFailed =>
      'Could not resolve the backend hostname. Check that the iPhone and Mac are on the same local network.';

  @override
  String get networkRoutingFailed =>
      'Could not reach the backend over the current network. Check Wi-Fi and Local Network access.';

  @override
  String get tlsValidationFailed =>
      'Could not verify the backend HTTPS certificate. Confirm that the NORYA local CA is installed and fully trusted.';

  @override
  String connectionDiagnosticCode(String code) {
    return 'Diagnostic code: $code';
  }

  @override
  String get invalidResponse => 'The backend returned an unexpected response.';

  @override
  String get serviceUnavailable => 'The AI service is currently unavailable.';

  @override
  String get requestTimedOut => 'The request timed out. Please try again.';

  @override
  String get requestFailed => 'The request failed. Please try again.';

  @override
  String get historyTitle => 'Question history';

  @override
  String get historyEmpty => 'Your history is empty';

  @override
  String get historyEmptyDescription =>
      'Successful questions and answers will be stored on this device.';

  @override
  String get clearHistory => 'Clear history';

  @override
  String get clearHistoryConfirmTitle => 'Clear all history?';

  @override
  String get clearHistoryConfirmBody =>
      'This removes saved questions and answers from this device.';

  @override
  String get cancel => 'Cancel';

  @override
  String get clear => 'Clear';

  @override
  String get uncertain => 'Uncertain';

  @override
  String get settingsTitle => 'Settings';

  @override
  String get language => 'Application language';

  @override
  String get backendAddress => 'FastAPI backend address';

  @override
  String get backendAddressHint => 'Example: http://192.168.1.20:8000';

  @override
  String get backendAddressHelp =>
      'Use your Mac\'s LAN address for a physical iPhone. Do not use localhost on the phone.';

  @override
  String get saveSettings => 'Save settings';

  @override
  String get settingsSaved => 'Settings saved.';

  @override
  String get testConnection => 'Test connection';

  @override
  String get testingConnection => 'Testing backend connection…';

  @override
  String get connected => 'Connected to NORYA.';

  @override
  String applicationVersion(String version, String buildNumber) {
    return 'NORYA version $version (build $buildNumber)';
  }

  @override
  String get accessibility => 'Accessibility';

  @override
  String get accessibilityDescription =>
      'The interface uses large controls, visible labels, high contrast, scalable text, and screen-reader semantics.';

  @override
  String get liveCameraPrivacy =>
      'Video is sent without audio. The backend samples at most one frame per second for processing.';

  @override
  String get liveQuestionTitle => 'Ask about the current view';

  @override
  String get liveQuestionDescription =>
      'Ask a question grounded only in a recent image from this active camera session.';

  @override
  String get liveQuestionHint => 'For example: What am I looking at right now?';

  @override
  String get askLiveButton => 'Ask about this view';

  @override
  String get liveAskingStatus => 'Inspecting the current camera image…';

  @override
  String get liveCameraNotReady =>
      'A recent clear camera image is not ready yet. Keep the camera steady and try again.';

  @override
  String get liveSessionEnded =>
      'The live camera session ended. Start the camera and try again.';

  @override
  String get liveQuestionRecoveryFailed =>
      'The question could not be completed because the camera did not reconnect in time.';

  @override
  String get liveQuestionStatusUncertain =>
      'The camera disconnected while the question was being processed. It was not repeated automatically to avoid a duplicate answer.';

  @override
  String liveEvidenceCapturedAt(String timestamp) {
    return 'Camera evidence captured at $timestamp';
  }

  @override
  String liveEvidenceFrame(int frameId) {
    return 'Saved frame $frameId';
  }

  @override
  String get processing => 'Processing';

  @override
  String get notConnected => 'Not connected';

  @override
  String get askByVoice => 'Ask NORYA by voice';

  @override
  String get askByVoiceHint =>
      'Starts listening and submits your question automatically when you finish speaking.';

  @override
  String get cancelVoiceQuestion => 'Cancel voice question';

  @override
  String get cancelVoiceQuestionHint =>
      'Stops listening and keeps the current transcript editable.';

  @override
  String get askAnotherVoiceQuestion => 'Ask another voice question';

  @override
  String get askAnotherVoiceQuestionHint =>
      'Stops the current answer and starts listening for a new question.';

  @override
  String get stopSpeaking => 'Stop spoken answer';

  @override
  String get voiceListening => 'NORYA is listening. Speak your question now.';

  @override
  String get voiceProcessing => 'NORYA is processing your spoken question.';

  @override
  String get voiceSpeaking => 'NORYA is speaking the answer.';

  @override
  String get microphonePermissionDenied =>
      'Microphone access was denied. Allow microphone access in iPhone Settings and try again.';

  @override
  String get speechRecognitionPermissionDenied =>
      'Speech recognition access was denied or restricted. Allow it in iPhone Settings and try again.';

  @override
  String get speechLanguageUnavailable =>
      'Speech recognition is not available for the selected language on this iPhone.';

  @override
  String get speechVoiceUnavailable =>
      'A spoken voice for the selected language is not installed on this iPhone.';

  @override
  String get speechNetworkUnavailable =>
      'Speech recognition is unavailable. Check the internet connection and try again.';

  @override
  String get speechNotRecognized =>
      'No speech was recognized. Tap the microphone and try again.';

  @override
  String get speechIncomplete =>
      'The utterance did not finish reliably. Review the transcript and use the manual Ask button.';

  @override
  String get speechBusy =>
      'Speech recognition is busy. Wait a moment and try again.';

  @override
  String get speechPlaybackFailed => 'The spoken answer could not be played.';

  @override
  String get voiceSubmissionFailed =>
      'The spoken question could not be answered. Review the displayed error and try again.';

  @override
  String get voiceInteractionFailed =>
      'Voice interaction failed. Please try again.';

  @override
  String get handsFreeNavigation => 'Hands-Free';

  @override
  String get handsFreeAssistantTitle => 'Hands-Free Assistant';

  @override
  String get handsFreeAssistantDescription =>
      'Choose stored visual memory or the live camera, then start a complete voice conversation with NORYA.';

  @override
  String get handsFreeMemoryMode => 'Memory';

  @override
  String get handsFreeLiveMode => 'Live';

  @override
  String get handsFreeMemoryDescription =>
      'Questions use previously stored images and the existing historical retrieval.';

  @override
  String get handsFreeLiveDescription =>
      'Starts the camera and answers only from the active live session.';

  @override
  String get startHandsFree => 'Start Hands-Free';

  @override
  String get stopHandsFree => 'Stop Hands-Free';

  @override
  String get startHandsFreeHint =>
      'Starts wake-phrase listening in the selected mode.';

  @override
  String get stopHandsFreeHint =>
      'Stops listening and releases the microphone and live camera.';

  @override
  String get handsFreeWakeGuidance =>
      'Say Hello, NORYA, Hey NORYA, Nora, or Nuria';

  @override
  String get handsFreeVoiceCommandsHelp =>
      'You can ask a visual question or say commands such as Start camera, Open memory, Switch to live mode, or Stop listening.';

  @override
  String get automaticHandsFreeListening => 'Start Hands-Free automatically';

  @override
  String get automaticHandsFreeListeningHelp =>
      'When enabled, wake-phrase listening starts when you open Hands-Free. It stops when you leave the screen or NORYA goes to the background.';

  @override
  String get microphoneActive => 'Microphone active and listening';

  @override
  String get microphoneInactive => 'Microphone inactive';

  @override
  String get handsFreeTransitioning => 'Preparing Hands-Free Assistant…';

  @override
  String get handsFreePreparingAnswer => 'NORYA is preparing the answer…';

  @override
  String get handsFreeConversationTranscript => 'Conversation transcript';

  @override
  String get recognizedQuestion => 'Recognized question';

  @override
  String get noRecognizedQuestion => 'No question recognized yet.';

  @override
  String get noHandsFreeAnswer => 'No answer yet.';

  @override
  String get handsFreeMode => 'Hands-Free Mode';

  @override
  String get handsFreeModeDescription =>
      'Listens for a short wake phrase while NORYA is open. Wake-word audio is not sent to the backend.';

  @override
  String get handsFreeDisabled => 'Hands-Free Mode is off.';

  @override
  String get handsFreeStandby =>
      'Hands-Free standby. Waiting for the microphone to become available.';

  @override
  String get handsFreeListening =>
      'Hands-Free Mode is listening for a wake phrase.';

  @override
  String get handsFreeAcknowledging =>
      'Wake phrase recognized. NORYA is acknowledging you.';

  @override
  String get handsFreeConversation =>
      'Hands-Free Mode is listening for your question or preparing the answer.';

  @override
  String get handsFreeError =>
      'Hands-Free Mode stopped because speech recognition failed. Turn it off and on to try again.';

  @override
  String wakePhraseRecognized(String phrase) {
    return 'Recognized wake phrase: $phrase';
  }

  @override
  String get privacyAndData => 'Privacy and data';

  @override
  String get privacyExplanation =>
      'NORYA uses the camera and microphone for assistance. With your consent, accepted images, timestamps, detected objects, OCR text, and semantic embeddings are stored on your local NORYA server for visual memory and historical questions.';

  @override
  String get visualMemoryConsent => 'Persistent visual-memory capture';

  @override
  String get visualMemoryConsentHelp =>
      'Turning this off stops future observations from being saved. Existing history is not deleted, and live assistance remains available.';

  @override
  String get faceBlurring => 'Blur faces in newly stored images';

  @override
  String get faceBlurringHelp =>
      'Best effort only. Some faces may remain undetected. This applies only to newly stored images; existing images and backups are unchanged. Live video and live AI evidence remain original. Face blurring does not guarantee anonymity.';

  @override
  String get privacyAccessKey => 'Privacy access key';

  @override
  String get privacyAccessKeyHelp =>
      'Enter the server administrator key to change privacy settings. NORYA does not save this key on the phone.';

  @override
  String get loadPrivacySettings => 'Load privacy settings';

  @override
  String get savePrivacySettings => 'Save privacy settings';

  @override
  String get privacySettingsLoaded => 'Privacy settings loaded.';

  @override
  String get privacySettingsSaved => 'Privacy settings saved.';

  @override
  String get privacyAdministrationDisabled =>
      'Privacy administration is not configured on the server.';

  @override
  String get retention => 'Retention';

  @override
  String get keepUntilDeleted => 'Keep until manually deleted';

  @override
  String retentionDays(int days) {
    return '$days days';
  }

  @override
  String get retentionAutomaticDeletionHelp =>
      'Choosing 7, 30, or 90 days authorizes the local server to automatically delete older visual-memory observations when automatic cleanup is activated. Keep until manually deleted is never removed automatically.';

  @override
  String get manageBackupsOnDashboard =>
      'Retention previews, confirmed deletion, backup, validation, and restore are available in the protected local NORYA dashboard.';

  @override
  String get proactiveObservations => 'Proactive Observations';

  @override
  String get proactiveObservationsHelp =>
      'When live video is active, NORYA can announce confirmed people, chairs, and vehicles using the current camera view.';

  @override
  String get proactiveObservationsDisclaimer =>
      'Observations describe camera-view detections only. They are not navigation or safety guarantees and do not replace a cane, guide dog, or other mobility aid.';

  @override
  String get proactiveObservationsEnabled => 'Proactive observations enabled';

  @override
  String get proactiveObservationsDisabled => 'Proactive observations disabled';

  @override
  String get proactiveObservationsUnavailable =>
      'Proactive observations are temporarily unavailable';

  @override
  String get deviceSecurity => 'Device security';

  @override
  String get deviceSecuritySettingsHelp =>
      'Pair this iPhone with your local NORYA server. The device credential is protected by the iOS Keychain and is separate from administrator access.';

  @override
  String get manageDevicePairing => 'Manage device pairing';

  @override
  String get pairThisDevice => 'Pair this iPhone';

  @override
  String get devicePairingDescription =>
      'Ask the NORYA administrator for a temporary eight-digit pairing code, then enter it below. The code can be used only once and expires quickly.';

  @override
  String get devicePairingChecking =>
      'Checking this device\'s secure credential…';

  @override
  String get deviceNotPaired =>
      'This iPhone is not paired. NORYA remains compatible while device authentication is optional.';

  @override
  String get devicePairingRequired =>
      'Pair this iPhone with NORYA before accessing protected features.';

  @override
  String get devicePaired => 'This iPhone is securely paired with NORYA.';

  @override
  String get deviceCredentialExpired =>
      'This device credential has expired. Pair the iPhone again with a new code.';

  @override
  String get deviceCredentialRevoked =>
      'This device credential was revoked or is no longer valid. Pair the iPhone again.';

  @override
  String get eightDigitPairingCode => 'Eight-digit pairing code';

  @override
  String get pairingCodeHelp =>
      'The administrator creates this temporary code on the trusted local NORYA server.';

  @override
  String get deviceName => 'Device name';

  @override
  String get pairDevice => 'Pair device';

  @override
  String get pairingDevice => 'Pairing device…';

  @override
  String get unpairDevice => 'Unpair this iPhone';

  @override
  String get unpairDeviceTitle => 'Unpair this iPhone?';

  @override
  String get unpairDeviceConfirmation =>
      'The device credential will be permanently removed from this iPhone\'s Keychain. Your settings and question history will remain unchanged. An administrator can separately revoke its server record.';

  @override
  String get pairingCodeInvalid =>
      'Enter the valid eight-digit pairing code before it expires.';

  @override
  String get deviceNameInvalid =>
      'Enter a device name between 1 and 80 characters.';

  @override
  String get deviceCredentialStorageFailed =>
      'The credential could not be accessed securely in the iOS Keychain.';

  @override
  String get tooManyPairingAttempts =>
      'Too many pairing attempts. Wait a moment and request a new code if needed.';

  @override
  String get devicePairingUnavailable =>
      'Device pairing is not available on the backend yet.';

  @override
  String get devicePairingFailed =>
      'Device pairing failed. Check the code, HTTPS connection, and backend status.';

  @override
  String deviceCredentialExpires(String date) {
    return 'Credential expires $date';
  }

  @override
  String pairedDeviceDetails(String name, String date) {
    return 'Paired device $name. Credential expires $date.';
  }

  @override
  String get devicePairingAdminSeparation =>
      'Pairing grants ordinary application access only. It never stores or grants the administrator credential, and active WebRTC sessions continue using their separate session tokens.';

  @override
  String get appearanceAndLanguage => 'Appearance and language';

  @override
  String get appearanceAndLanguageDescription =>
      'Choose the application language and a stronger-contrast visual mode.';

  @override
  String get highContrast => 'High-contrast mode';

  @override
  String get highContrastHelp =>
      'Strengthens text, boundaries, controls, and focus indicators without reducing content.';

  @override
  String get connectionSettings => 'Connection';

  @override
  String get connectionSettingsDescription =>
      'Configure and test the trusted local NORYA server.';

  @override
  String get voiceAndObservations => 'Voice and observations';

  @override
  String get voiceAndObservationsDescription =>
      'Control proactive spoken observations and review their safety limits.';

  @override
  String get voiceDiagnostics => 'Arabic voice diagnostics';

  @override
  String get voiceDiagnosticsDescription =>
      'Shows installed Arabic voices and the latest voice NORYA selected. No speech or personal content is recorded.';

  @override
  String get voiceDiagnosticsUnavailable =>
      'Voice diagnostics are unavailable on this device.';

  @override
  String get selectedSynthesisVoice => 'Latest selected voice';

  @override
  String get availableArabicVoices => 'Installed Arabic voices';

  @override
  String get voiceNotSelectedYet => 'No synthesis voice has been selected yet.';

  @override
  String get refreshVoiceDiagnostics => 'Refresh voice diagnostics';

  @override
  String get voiceQualityPremium => 'Premium';

  @override
  String get voiceQualityEnhanced => 'Enhanced';

  @override
  String get voiceQualityStandard => 'Standard';

  @override
  String get securityAndPrivacy => 'Security and privacy';

  @override
  String get securityAndPrivacyDescription =>
      'Manage device pairing, consent, face blurring, and retention.';

  @override
  String get aboutNorya => 'About NORYA';

  @override
  String get aboutNoryaDescription =>
      'Accessibility commitments and application version.';

  @override
  String get searchHistory => 'Search history';

  @override
  String get searchHistoryHint => 'Search questions and answers';

  @override
  String get allHistory => 'All';

  @override
  String get uncertainHistory => 'Uncertain';

  @override
  String get historyToday => 'Today';

  @override
  String get historyYesterday => 'Yesterday';

  @override
  String get historyEarlier => 'Earlier';

  @override
  String get noHistoryMatches =>
      'No saved questions match this search or filter.';

  @override
  String get visualAiProvider => 'Visual AI Provider';

  @override
  String get visualAiProviderDescription =>
      'Choose where NORYA processes visual questions. Provider changes do not interrupt the camera.';

  @override
  String get loadProviderSettings => 'Load provider settings';

  @override
  String get currentProvider => 'Current provider';

  @override
  String get localAiName => 'Local AI — Qwen';

  @override
  String get localAiDescription =>
      'Processed on your Mac. Images and questions stay on your local NORYA system.';

  @override
  String get cloudAiName => 'Cloud AI — OpenAI';

  @override
  String get cloudAiDescription =>
      'Selected images and questions are sent to an external cloud service after explicit consent.';

  @override
  String get providerSelected => 'Selected';

  @override
  String get cloudConsentEnabled => 'Cloud consent enabled';

  @override
  String get cloudConsentDisabled => 'Cloud consent disabled';

  @override
  String get openAiConfigured => 'OpenAI configured';

  @override
  String get openAiNotConfigured => 'OpenAI not configured';

  @override
  String get providerTechnicalDetails => 'Technical details and limits';

  @override
  String providerModel(String model) {
    return 'Model: $model';
  }

  @override
  String providerImagesPerRequest(int count) {
    return 'Maximum images per request: $count';
  }

  @override
  String providerDailyRequests(int count) {
    return 'Daily request limit: $count';
  }

  @override
  String providerMonthlyRequests(int count) {
    return 'Monthly request limit: $count';
  }

  @override
  String providerDailySpend(String amount) {
    return 'Daily spending limit: $amount';
  }

  @override
  String providerMonthlySpend(String amount) {
    return 'Monthly spending limit: $amount';
  }

  @override
  String get cloudConsentTitle => 'Allow external visual processing?';

  @override
  String get cloudConsentExplanation =>
      'OpenAI requires external processing. Local Qwen remains available without cloud processing.';

  @override
  String get cloudProcessingDisclosureV1 =>
      'When OpenAI is explicitly selected, NORYA sends only the selected visual evidence, the question, capture times, and bounded advisory metadata to OpenAI for external processing. OpenAI\'s applicable API retention and abuse-monitoring policies apply. Local Qwen remains available separately. Consent can be withdrawn at any time and no cloud fallback is automatic.';

  @override
  String get cloudConsentAcknowledgement =>
      'I understand that selected images and my questions will be transmitted to OpenAI for processing.';

  @override
  String get activateCloudProvider => 'Consent and activate OpenAI';

  @override
  String get providerSettingsLoaded => 'Visual AI provider settings loaded.';

  @override
  String get localProviderActivated =>
      'Local Qwen is active and cloud consent is disabled.';

  @override
  String get cloudProviderActivated =>
      'OpenAI is active with explicit cloud consent.';

  @override
  String get providerAdministratorRequired =>
      'Enter the administrator key to view or change the Visual AI provider.';

  @override
  String get providerAuthorizationRejected =>
      'The administrator authorization was rejected.';

  @override
  String get providerNotConfigured =>
      'OpenAI is not configured on this server. Local Qwen remains available.';

  @override
  String get providerConsentRequired =>
      'OpenAI requires explicit cloud-processing consent. Local Qwen remains available.';

  @override
  String get providerSpendingLimit =>
      'The configured cloud spending or request limit was reached. Switch to Local Qwen or try again after the limit resets.';

  @override
  String get providerRateLimited =>
      'The cloud provider is temporarily rate limited. Try again later or select Local Qwen.';

  @override
  String get providerUnavailable =>
      'The selected provider is unavailable. No silent fallback was used.';

  @override
  String get providerPrivacyFailure =>
      'Cloud privacy preparation failed, so no image was sent.';

  @override
  String get providerInvalidResponse =>
      'The selected provider returned an invalid response. No fallback was used.';
}
