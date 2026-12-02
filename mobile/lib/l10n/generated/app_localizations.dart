import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:intl/intl.dart' as intl;

import 'app_localizations_ar.dart';
import 'app_localizations_en.dart';
import 'app_localizations_fr.dart';

// ignore_for_file: type=lint

/// Callers can lookup localized strings with an instance of AppLocalizations
/// returned by `AppLocalizations.of(context)`.
///
/// Applications need to include `AppLocalizations.delegate()` in their app's
/// `localizationDelegates` list, and the locales they support in the app's
/// `supportedLocales` list. For example:
///
/// ```dart
/// import 'generated/app_localizations.dart';
///
/// return MaterialApp(
///   localizationsDelegates: AppLocalizations.localizationsDelegates,
///   supportedLocales: AppLocalizations.supportedLocales,
///   home: MyApplicationHome(),
/// );
/// ```
///
/// ## Update pubspec.yaml
///
/// Please make sure to update your pubspec.yaml to include the following
/// packages:
///
/// ```yaml
/// dependencies:
///   # Internationalization support.
///   flutter_localizations:
///     sdk: flutter
///   intl: any # Use the pinned version from flutter_localizations
///
///   # Rest of dependencies
/// ```
///
/// ## iOS Applications
///
/// iOS applications define key application metadata, including supported
/// locales, in an Info.plist file that is built into the application bundle.
/// To configure the locales supported by your app, you’ll need to edit this
/// file.
///
/// First, open your project’s ios/Runner.xcworkspace Xcode workspace file.
/// Then, in the Project Navigator, open the Info.plist file under the Runner
/// project’s Runner folder.
///
/// Next, select the Information Property List item, select Add Item from the
/// Editor menu, then select Localizations from the pop-up menu.
///
/// Select and expand the newly-created Localizations item then, for each
/// locale your application supports, add a new item and select the locale
/// you wish to add from the pop-up menu in the Value field. This list should
/// be consistent with the languages listed in the AppLocalizations.supportedLocales
/// property.
abstract class AppLocalizations {
  AppLocalizations(String locale)
    : localeName = intl.Intl.canonicalizedLocale(locale.toString());

  final String localeName;

  static AppLocalizations of(BuildContext context) {
    return Localizations.of<AppLocalizations>(context, AppLocalizations)!;
  }

  static const LocalizationsDelegate<AppLocalizations> delegate =
      _AppLocalizationsDelegate();

  /// A list of this localizations delegate along with the default localizations
  /// delegates.
  ///
  /// Returns a list of localizations delegates containing this delegate along with
  /// GlobalMaterialLocalizations.delegate, GlobalCupertinoLocalizations.delegate,
  /// and GlobalWidgetsLocalizations.delegate.
  ///
  /// Additional delegates can be added by appending to this list in
  /// MaterialApp. This list does not have to be used at all if a custom list
  /// of delegates is preferred or required.
  static const List<LocalizationsDelegate<dynamic>> localizationsDelegates =
      <LocalizationsDelegate<dynamic>>[
        delegate,
        GlobalMaterialLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
      ];

  /// A list of this localizations delegate's supported locales.
  static const List<Locale> supportedLocales = <Locale>[
    Locale('ar'),
    Locale('en'),
    Locale('fr'),
  ];

  /// No description provided for @appTitle.
  ///
  /// In en, this message translates to:
  /// **'NORYA'**
  String get appTitle;

  /// No description provided for @appSubtitle.
  ///
  /// In en, this message translates to:
  /// **'Your voice-first visual assistant'**
  String get appSubtitle;

  /// No description provided for @home.
  ///
  /// In en, this message translates to:
  /// **'Home'**
  String get home;

  /// No description provided for @liveCamera.
  ///
  /// In en, this message translates to:
  /// **'Live camera'**
  String get liveCamera;

  /// No description provided for @askAi.
  ///
  /// In en, this message translates to:
  /// **'Ask NORYA'**
  String get askAi;

  /// No description provided for @history.
  ///
  /// In en, this message translates to:
  /// **'History'**
  String get history;

  /// No description provided for @settings.
  ///
  /// In en, this message translates to:
  /// **'Settings'**
  String get settings;

  /// No description provided for @homeHeadline.
  ///
  /// In en, this message translates to:
  /// **'Meet NORYA'**
  String get homeHeadline;

  /// No description provided for @homeDescription.
  ///
  /// In en, this message translates to:
  /// **'NORYA helps you understand what is around you through stored visual memories and the live camera.'**
  String get homeDescription;

  /// No description provided for @quickActions.
  ///
  /// In en, this message translates to:
  /// **'Quick actions'**
  String get quickActions;

  /// No description provided for @askAboutMemories.
  ///
  /// In en, this message translates to:
  /// **'Ask about stored images'**
  String get askAboutMemories;

  /// No description provided for @askAboutMemoriesDescription.
  ///
  /// In en, this message translates to:
  /// **'Ask a question in English, French, or Arabic.'**
  String get askAboutMemoriesDescription;

  /// No description provided for @openLiveCamera.
  ///
  /// In en, this message translates to:
  /// **'Open live camera'**
  String get openLiveCamera;

  /// No description provided for @openLiveCameraDescription.
  ///
  /// In en, this message translates to:
  /// **'Review the camera controls and connection status.'**
  String get openLiveCameraDescription;

  /// No description provided for @open.
  ///
  /// In en, this message translates to:
  /// **'Open'**
  String get open;

  /// No description provided for @connectionStatus.
  ///
  /// In en, this message translates to:
  /// **'Backend connection'**
  String get connectionStatus;

  /// No description provided for @backendConfigured.
  ///
  /// In en, this message translates to:
  /// **'Backend address configured'**
  String get backendConfigured;

  /// No description provided for @backendNotConfigured.
  ///
  /// In en, this message translates to:
  /// **'Backend address not configured'**
  String get backendNotConfigured;

  /// No description provided for @configureInSettings.
  ///
  /// In en, this message translates to:
  /// **'Configure the FastAPI address in Settings before asking a question.'**
  String get configureInSettings;

  /// No description provided for @recentActivity.
  ///
  /// In en, this message translates to:
  /// **'Recent activity'**
  String get recentActivity;

  /// No description provided for @noRecentActivity.
  ///
  /// In en, this message translates to:
  /// **'No questions asked yet.'**
  String get noRecentActivity;

  /// No description provided for @historyItems.
  ///
  /// In en, this message translates to:
  /// **'{count} saved questions'**
  String historyItems(int count);

  /// No description provided for @liveCameraTitle.
  ///
  /// In en, this message translates to:
  /// **'Live camera'**
  String get liveCameraTitle;

  /// No description provided for @cameraPlaceholder.
  ///
  /// In en, this message translates to:
  /// **'Camera preview'**
  String get cameraPlaceholder;

  /// No description provided for @cameraNotConnected.
  ///
  /// In en, this message translates to:
  /// **'Camera not connected'**
  String get cameraNotConnected;

  /// No description provided for @streamingNotConnectedExplanation.
  ///
  /// In en, this message translates to:
  /// **'The camera is off. Start it to stream video securely to your configured backend.'**
  String get streamingNotConnectedExplanation;

  /// No description provided for @startCamera.
  ///
  /// In en, this message translates to:
  /// **'Start camera'**
  String get startCamera;

  /// No description provided for @stopCamera.
  ///
  /// In en, this message translates to:
  /// **'Stop camera'**
  String get stopCamera;

  /// No description provided for @cameraStarting.
  ///
  /// In en, this message translates to:
  /// **'Starting the camera…'**
  String get cameraStarting;

  /// No description provided for @cameraConnecting.
  ///
  /// In en, this message translates to:
  /// **'Connecting to the backend…'**
  String get cameraConnecting;

  /// No description provided for @cameraTransportConnected.
  ///
  /// In en, this message translates to:
  /// **'Connected to the backend. Waiting for camera video…'**
  String get cameraTransportConnected;

  /// No description provided for @cameraReconnecting.
  ///
  /// In en, this message translates to:
  /// **'The live connection was interrupted. Reconnecting…'**
  String get cameraReconnecting;

  /// No description provided for @cameraFallingBack.
  ///
  /// In en, this message translates to:
  /// **'The 1080p encoder did not start. Retrying once at 720p…'**
  String get cameraFallingBack;

  /// No description provided for @cameraStreaming.
  ///
  /// In en, this message translates to:
  /// **'Camera connected and streaming.'**
  String get cameraStreaming;

  /// No description provided for @cameraStopping.
  ///
  /// In en, this message translates to:
  /// **'Stopping the camera…'**
  String get cameraStopping;

  /// No description provided for @cameraPermissionDenied.
  ///
  /// In en, this message translates to:
  /// **'Camera access was denied. Allow camera access in iPhone Settings and try again.'**
  String get cameraPermissionDenied;

  /// No description provided for @cameraUnavailableMessage.
  ///
  /// In en, this message translates to:
  /// **'The camera is unavailable. Check that another app is not using it and try again.'**
  String get cameraUnavailableMessage;

  /// No description provided for @cameraConnectionFailed.
  ///
  /// In en, this message translates to:
  /// **'The live camera session ended unexpectedly. Start the camera again. If this repeats, check the connection diagnostics.'**
  String get cameraConnectionFailed;

  /// No description provided for @cameraRecoveryFailed.
  ///
  /// In en, this message translates to:
  /// **'The live camera could not reconnect within 10 seconds. Check Wi-Fi and start the camera again.'**
  String get cameraRecoveryFailed;

  /// No description provided for @cameraTerminalReconnectFailed.
  ///
  /// In en, this message translates to:
  /// **'The live camera session ended and its one automatic reconnection attempt did not succeed. Start the camera again.'**
  String get cameraTerminalReconnectFailed;

  /// No description provided for @cameraMediaNotFlowing.
  ///
  /// In en, this message translates to:
  /// **'The backend connection succeeded, but camera video did not start at 1080p or 720p. Stop the camera and try again.'**
  String get cameraMediaNotFlowing;

  /// No description provided for @askAiTitle.
  ///
  /// In en, this message translates to:
  /// **'Ask NORYA'**
  String get askAiTitle;

  /// No description provided for @askDescription.
  ///
  /// In en, this message translates to:
  /// **'Ask about previously captured images. Answers use semantic retrieval and grounded visual evidence.'**
  String get askDescription;

  /// No description provided for @questionLabel.
  ///
  /// In en, this message translates to:
  /// **'Your question'**
  String get questionLabel;

  /// No description provided for @questionHint.
  ///
  /// In en, this message translates to:
  /// **'For example: Where did I last see my phone?'**
  String get questionHint;

  /// No description provided for @english.
  ///
  /// In en, this message translates to:
  /// **'English'**
  String get english;

  /// No description provided for @french.
  ///
  /// In en, this message translates to:
  /// **'French'**
  String get french;

  /// No description provided for @arabic.
  ///
  /// In en, this message translates to:
  /// **'Arabic'**
  String get arabic;

  /// No description provided for @askButton.
  ///
  /// In en, this message translates to:
  /// **'Ask NORYA'**
  String get askButton;

  /// No description provided for @askingStatus.
  ///
  /// In en, this message translates to:
  /// **'Retrieving visual evidence and preparing an answer…'**
  String get askingStatus;

  /// No description provided for @answer.
  ///
  /// In en, this message translates to:
  /// **'Answer'**
  String get answer;

  /// No description provided for @uncertainAnswer.
  ///
  /// In en, this message translates to:
  /// **'The available evidence may be incomplete.'**
  String get uncertainAnswer;

  /// No description provided for @evidence.
  ///
  /// In en, this message translates to:
  /// **'Evidence'**
  String get evidence;

  /// No description provided for @frameEvidence.
  ///
  /// In en, this message translates to:
  /// **'Frame {frameId} · similarity {similarity}'**
  String frameEvidence(int frameId, String similarity);

  /// No description provided for @noEvidence.
  ///
  /// In en, this message translates to:
  /// **'No supporting frames were returned.'**
  String get noEvidence;

  /// No description provided for @askEmpty.
  ///
  /// In en, this message translates to:
  /// **'Enter a question before asking AI.'**
  String get askEmpty;

  /// No description provided for @invalidBackendUrl.
  ///
  /// In en, this message translates to:
  /// **'Enter a complete backend address beginning with http:// or https://.'**
  String get invalidBackendUrl;

  /// No description provided for @connectionFailed.
  ///
  /// In en, this message translates to:
  /// **'Could not reach the backend. Check the address and network connection.'**
  String get connectionFailed;

  /// No description provided for @dnsResolutionFailed.
  ///
  /// In en, this message translates to:
  /// **'Could not resolve the backend hostname. Check that the iPhone and Mac are on the same local network.'**
  String get dnsResolutionFailed;

  /// No description provided for @networkRoutingFailed.
  ///
  /// In en, this message translates to:
  /// **'Could not reach the backend over the current network. Check Wi-Fi and Local Network access.'**
  String get networkRoutingFailed;

  /// No description provided for @tlsValidationFailed.
  ///
  /// In en, this message translates to:
  /// **'Could not verify the backend HTTPS certificate. Confirm that the NORYA local CA is installed and fully trusted.'**
  String get tlsValidationFailed;

  /// No description provided for @connectionDiagnosticCode.
  ///
  /// In en, this message translates to:
  /// **'Diagnostic code: {code}'**
  String connectionDiagnosticCode(String code);

  /// No description provided for @invalidResponse.
  ///
  /// In en, this message translates to:
  /// **'The backend returned an unexpected response.'**
  String get invalidResponse;

  /// No description provided for @serviceUnavailable.
  ///
  /// In en, this message translates to:
  /// **'The AI service is currently unavailable.'**
  String get serviceUnavailable;

  /// No description provided for @requestTimedOut.
  ///
  /// In en, this message translates to:
  /// **'The request timed out. Please try again.'**
  String get requestTimedOut;

  /// No description provided for @requestFailed.
  ///
  /// In en, this message translates to:
  /// **'The request failed. Please try again.'**
  String get requestFailed;

  /// No description provided for @historyTitle.
  ///
  /// In en, this message translates to:
  /// **'Question history'**
  String get historyTitle;

  /// No description provided for @historyEmpty.
  ///
  /// In en, this message translates to:
  /// **'Your history is empty'**
  String get historyEmpty;

  /// No description provided for @historyEmptyDescription.
  ///
  /// In en, this message translates to:
  /// **'Successful questions and answers will be stored on this device.'**
  String get historyEmptyDescription;

  /// No description provided for @clearHistory.
  ///
  /// In en, this message translates to:
  /// **'Clear history'**
  String get clearHistory;

  /// No description provided for @clearHistoryConfirmTitle.
  ///
  /// In en, this message translates to:
  /// **'Clear all history?'**
  String get clearHistoryConfirmTitle;

  /// No description provided for @clearHistoryConfirmBody.
  ///
  /// In en, this message translates to:
  /// **'This removes saved questions and answers from this device.'**
  String get clearHistoryConfirmBody;

  /// No description provided for @cancel.
  ///
  /// In en, this message translates to:
  /// **'Cancel'**
  String get cancel;

  /// No description provided for @clear.
  ///
  /// In en, this message translates to:
  /// **'Clear'**
  String get clear;

  /// No description provided for @uncertain.
  ///
  /// In en, this message translates to:
  /// **'Uncertain'**
  String get uncertain;

  /// No description provided for @settingsTitle.
  ///
  /// In en, this message translates to:
  /// **'Settings'**
  String get settingsTitle;

  /// No description provided for @language.
  ///
  /// In en, this message translates to:
  /// **'Application language'**
  String get language;

  /// No description provided for @backendAddress.
  ///
  /// In en, this message translates to:
  /// **'FastAPI backend address'**
  String get backendAddress;

  /// No description provided for @backendAddressHint.
  ///
  /// In en, this message translates to:
  /// **'Example: http://192.168.1.20:8000'**
  String get backendAddressHint;

  /// No description provided for @backendAddressHelp.
  ///
  /// In en, this message translates to:
  /// **'Use your Mac\'s LAN address for a physical iPhone. Do not use localhost on the phone.'**
  String get backendAddressHelp;

  /// No description provided for @saveSettings.
  ///
  /// In en, this message translates to:
  /// **'Save settings'**
  String get saveSettings;

  /// No description provided for @settingsSaved.
  ///
  /// In en, this message translates to:
  /// **'Settings saved.'**
  String get settingsSaved;

  /// No description provided for @testConnection.
  ///
  /// In en, this message translates to:
  /// **'Test connection'**
  String get testConnection;

  /// No description provided for @testingConnection.
  ///
  /// In en, this message translates to:
  /// **'Testing backend connection…'**
  String get testingConnection;

  /// No description provided for @connected.
  ///
  /// In en, this message translates to:
  /// **'Connected to NORYA.'**
  String get connected;

  /// No description provided for @applicationVersion.
  ///
  /// In en, this message translates to:
  /// **'NORYA version {version} (build {buildNumber})'**
  String applicationVersion(String version, String buildNumber);

  /// No description provided for @accessibility.
  ///
  /// In en, this message translates to:
  /// **'Accessibility'**
  String get accessibility;

  /// No description provided for @accessibilityDescription.
  ///
  /// In en, this message translates to:
  /// **'The interface uses large controls, visible labels, high contrast, scalable text, and screen-reader semantics.'**
  String get accessibilityDescription;

  /// No description provided for @liveCameraPrivacy.
  ///
  /// In en, this message translates to:
  /// **'Video is sent without audio. The backend samples at most one frame per second for processing.'**
  String get liveCameraPrivacy;

  /// No description provided for @liveQuestionTitle.
  ///
  /// In en, this message translates to:
  /// **'Ask about the current view'**
  String get liveQuestionTitle;

  /// No description provided for @liveQuestionDescription.
  ///
  /// In en, this message translates to:
  /// **'Ask a question grounded only in a recent image from this active camera session.'**
  String get liveQuestionDescription;

  /// No description provided for @liveQuestionHint.
  ///
  /// In en, this message translates to:
  /// **'For example: What am I looking at right now?'**
  String get liveQuestionHint;

  /// No description provided for @askLiveButton.
  ///
  /// In en, this message translates to:
  /// **'Ask about this view'**
  String get askLiveButton;

  /// No description provided for @liveAskingStatus.
  ///
  /// In en, this message translates to:
  /// **'Inspecting the current camera image…'**
  String get liveAskingStatus;

  /// No description provided for @liveCameraNotReady.
  ///
  /// In en, this message translates to:
  /// **'A recent clear camera image is not ready yet. Keep the camera steady and try again.'**
  String get liveCameraNotReady;

  /// No description provided for @liveSessionEnded.
  ///
  /// In en, this message translates to:
  /// **'The live camera session ended. Start the camera and try again.'**
  String get liveSessionEnded;

  /// No description provided for @liveQuestionRecoveryFailed.
  ///
  /// In en, this message translates to:
  /// **'The question could not be completed because the camera did not reconnect in time.'**
  String get liveQuestionRecoveryFailed;

  /// No description provided for @liveQuestionStatusUncertain.
  ///
  /// In en, this message translates to:
  /// **'The camera disconnected while the question was being processed. It was not repeated automatically to avoid a duplicate answer.'**
  String get liveQuestionStatusUncertain;

  /// No description provided for @liveEvidenceCapturedAt.
  ///
  /// In en, this message translates to:
  /// **'Camera evidence captured at {timestamp}'**
  String liveEvidenceCapturedAt(String timestamp);

  /// No description provided for @liveEvidenceFrame.
  ///
  /// In en, this message translates to:
  /// **'Saved frame {frameId}'**
  String liveEvidenceFrame(int frameId);

  /// No description provided for @processing.
  ///
  /// In en, this message translates to:
  /// **'Processing'**
  String get processing;

  /// No description provided for @notConnected.
  ///
  /// In en, this message translates to:
  /// **'Not connected'**
  String get notConnected;

  /// No description provided for @askByVoice.
  ///
  /// In en, this message translates to:
  /// **'Ask NORYA by voice'**
  String get askByVoice;

  /// No description provided for @askByVoiceHint.
  ///
  /// In en, this message translates to:
  /// **'Starts listening and submits your question automatically when you finish speaking.'**
  String get askByVoiceHint;

  /// No description provided for @cancelVoiceQuestion.
  ///
  /// In en, this message translates to:
  /// **'Cancel voice question'**
  String get cancelVoiceQuestion;

  /// No description provided for @cancelVoiceQuestionHint.
  ///
  /// In en, this message translates to:
  /// **'Stops listening and keeps the current transcript editable.'**
  String get cancelVoiceQuestionHint;

  /// No description provided for @askAnotherVoiceQuestion.
  ///
  /// In en, this message translates to:
  /// **'Ask another voice question'**
  String get askAnotherVoiceQuestion;

  /// No description provided for @askAnotherVoiceQuestionHint.
  ///
  /// In en, this message translates to:
  /// **'Stops the current answer and starts listening for a new question.'**
  String get askAnotherVoiceQuestionHint;

  /// No description provided for @stopSpeaking.
  ///
  /// In en, this message translates to:
  /// **'Stop spoken answer'**
  String get stopSpeaking;

  /// No description provided for @voiceListening.
  ///
  /// In en, this message translates to:
  /// **'NORYA is listening. Speak your question now.'**
  String get voiceListening;

  /// No description provided for @voiceProcessing.
  ///
  /// In en, this message translates to:
  /// **'NORYA is processing your spoken question.'**
  String get voiceProcessing;

  /// No description provided for @voiceSpeaking.
  ///
  /// In en, this message translates to:
  /// **'NORYA is speaking the answer.'**
  String get voiceSpeaking;

  /// No description provided for @microphonePermissionDenied.
  ///
  /// In en, this message translates to:
  /// **'Microphone access was denied. Allow microphone access in iPhone Settings and try again.'**
  String get microphonePermissionDenied;

  /// No description provided for @speechRecognitionPermissionDenied.
  ///
  /// In en, this message translates to:
  /// **'Speech recognition access was denied or restricted. Allow it in iPhone Settings and try again.'**
  String get speechRecognitionPermissionDenied;

  /// No description provided for @speechLanguageUnavailable.
  ///
  /// In en, this message translates to:
  /// **'Speech recognition is not available for the selected language on this iPhone.'**
  String get speechLanguageUnavailable;

  /// No description provided for @speechVoiceUnavailable.
  ///
  /// In en, this message translates to:
  /// **'A spoken voice for the selected language is not installed on this iPhone.'**
  String get speechVoiceUnavailable;

  /// No description provided for @speechNetworkUnavailable.
  ///
  /// In en, this message translates to:
  /// **'Speech recognition is unavailable. Check the internet connection and try again.'**
  String get speechNetworkUnavailable;

  /// No description provided for @speechNotRecognized.
  ///
  /// In en, this message translates to:
  /// **'No speech was recognized. Tap the microphone and try again.'**
  String get speechNotRecognized;

  /// No description provided for @speechIncomplete.
  ///
  /// In en, this message translates to:
  /// **'The utterance did not finish reliably. Review the transcript and use the manual Ask button.'**
  String get speechIncomplete;

  /// No description provided for @speechBusy.
  ///
  /// In en, this message translates to:
  /// **'Speech recognition is busy. Wait a moment and try again.'**
  String get speechBusy;

  /// No description provided for @speechPlaybackFailed.
  ///
  /// In en, this message translates to:
  /// **'The spoken answer could not be played.'**
  String get speechPlaybackFailed;

  /// No description provided for @voiceSubmissionFailed.
  ///
  /// In en, this message translates to:
  /// **'The spoken question could not be answered. Review the displayed error and try again.'**
  String get voiceSubmissionFailed;

  /// No description provided for @voiceInteractionFailed.
  ///
  /// In en, this message translates to:
  /// **'Voice interaction failed. Please try again.'**
  String get voiceInteractionFailed;

  /// No description provided for @handsFreeNavigation.
  ///
  /// In en, this message translates to:
  /// **'Hands-Free'**
  String get handsFreeNavigation;

  /// No description provided for @handsFreeAssistantTitle.
  ///
  /// In en, this message translates to:
  /// **'Hands-Free Assistant'**
  String get handsFreeAssistantTitle;

  /// No description provided for @handsFreeAssistantDescription.
  ///
  /// In en, this message translates to:
  /// **'Choose stored visual memory or the live camera, then start a complete voice conversation with NORYA.'**
  String get handsFreeAssistantDescription;

  /// No description provided for @handsFreeMemoryMode.
  ///
  /// In en, this message translates to:
  /// **'Memory'**
  String get handsFreeMemoryMode;

  /// No description provided for @handsFreeLiveMode.
  ///
  /// In en, this message translates to:
  /// **'Live'**
  String get handsFreeLiveMode;

  /// No description provided for @handsFreeMemoryDescription.
  ///
  /// In en, this message translates to:
  /// **'Questions use previously stored images and the existing historical retrieval.'**
  String get handsFreeMemoryDescription;

  /// No description provided for @handsFreeLiveDescription.
  ///
  /// In en, this message translates to:
  /// **'Starts the camera and answers only from the active live session.'**
  String get handsFreeLiveDescription;

  /// No description provided for @startHandsFree.
  ///
  /// In en, this message translates to:
  /// **'Start Hands-Free'**
  String get startHandsFree;

  /// No description provided for @stopHandsFree.
  ///
  /// In en, this message translates to:
  /// **'Stop Hands-Free'**
  String get stopHandsFree;

  /// No description provided for @startHandsFreeHint.
  ///
  /// In en, this message translates to:
  /// **'Starts wake-phrase listening in the selected mode.'**
  String get startHandsFreeHint;

  /// No description provided for @stopHandsFreeHint.
  ///
  /// In en, this message translates to:
  /// **'Stops listening and releases the microphone and live camera.'**
  String get stopHandsFreeHint;

  /// No description provided for @handsFreeWakeGuidance.
  ///
  /// In en, this message translates to:
  /// **'Say Hello, NORYA, Hey NORYA, Nora, or Nuria'**
  String get handsFreeWakeGuidance;

  /// No description provided for @handsFreeVoiceCommandsHelp.
  ///
  /// In en, this message translates to:
  /// **'You can ask a visual question or say commands such as Start camera, Open memory, Switch to live mode, or Stop listening.'**
  String get handsFreeVoiceCommandsHelp;

  /// No description provided for @automaticHandsFreeListening.
  ///
  /// In en, this message translates to:
  /// **'Start Hands-Free automatically'**
  String get automaticHandsFreeListening;

  /// No description provided for @automaticHandsFreeListeningHelp.
  ///
  /// In en, this message translates to:
  /// **'When enabled, wake-phrase listening starts when you open Hands-Free. It stops when you leave the screen or NORYA goes to the background.'**
  String get automaticHandsFreeListeningHelp;

  /// No description provided for @microphoneActive.
  ///
  /// In en, this message translates to:
  /// **'Microphone active and listening'**
  String get microphoneActive;

  /// No description provided for @microphoneInactive.
  ///
  /// In en, this message translates to:
  /// **'Microphone inactive'**
  String get microphoneInactive;

  /// No description provided for @handsFreeTransitioning.
  ///
  /// In en, this message translates to:
  /// **'Preparing Hands-Free Assistant…'**
  String get handsFreeTransitioning;

  /// No description provided for @handsFreePreparingAnswer.
  ///
  /// In en, this message translates to:
  /// **'NORYA is preparing the answer…'**
  String get handsFreePreparingAnswer;

  /// No description provided for @handsFreeConversationTranscript.
  ///
  /// In en, this message translates to:
  /// **'Conversation transcript'**
  String get handsFreeConversationTranscript;

  /// No description provided for @recognizedQuestion.
  ///
  /// In en, this message translates to:
  /// **'Recognized question'**
  String get recognizedQuestion;

  /// No description provided for @noRecognizedQuestion.
  ///
  /// In en, this message translates to:
  /// **'No question recognized yet.'**
  String get noRecognizedQuestion;

  /// No description provided for @noHandsFreeAnswer.
  ///
  /// In en, this message translates to:
  /// **'No answer yet.'**
  String get noHandsFreeAnswer;

  /// No description provided for @handsFreeMode.
  ///
  /// In en, this message translates to:
  /// **'Hands-Free Mode'**
  String get handsFreeMode;

  /// No description provided for @handsFreeModeDescription.
  ///
  /// In en, this message translates to:
  /// **'Listens for a short wake phrase while NORYA is open. Wake-word audio is not sent to the backend.'**
  String get handsFreeModeDescription;

  /// No description provided for @handsFreeDisabled.
  ///
  /// In en, this message translates to:
  /// **'Hands-Free Mode is off.'**
  String get handsFreeDisabled;

  /// No description provided for @handsFreeStandby.
  ///
  /// In en, this message translates to:
  /// **'Hands-Free standby. Waiting for the microphone to become available.'**
  String get handsFreeStandby;

  /// No description provided for @handsFreeListening.
  ///
  /// In en, this message translates to:
  /// **'Hands-Free Mode is listening for a wake phrase.'**
  String get handsFreeListening;

  /// No description provided for @handsFreeAcknowledging.
  ///
  /// In en, this message translates to:
  /// **'Wake phrase recognized. NORYA is acknowledging you.'**
  String get handsFreeAcknowledging;

  /// No description provided for @handsFreeConversation.
  ///
  /// In en, this message translates to:
  /// **'Hands-Free Mode is listening for your question or preparing the answer.'**
  String get handsFreeConversation;

  /// No description provided for @handsFreeError.
  ///
  /// In en, this message translates to:
  /// **'Hands-Free Mode stopped because speech recognition failed. Turn it off and on to try again.'**
  String get handsFreeError;

  /// No description provided for @wakePhraseRecognized.
  ///
  /// In en, this message translates to:
  /// **'Recognized wake phrase: {phrase}'**
  String wakePhraseRecognized(String phrase);

  /// No description provided for @privacyAndData.
  ///
  /// In en, this message translates to:
  /// **'Privacy and data'**
  String get privacyAndData;

  /// No description provided for @privacyExplanation.
  ///
  /// In en, this message translates to:
  /// **'NORYA uses the camera and microphone for assistance. With your consent, accepted images, timestamps, detected objects, OCR text, and semantic embeddings are stored on your local NORYA server for visual memory and historical questions.'**
  String get privacyExplanation;

  /// No description provided for @visualMemoryConsent.
  ///
  /// In en, this message translates to:
  /// **'Persistent visual-memory capture'**
  String get visualMemoryConsent;

  /// No description provided for @visualMemoryConsentHelp.
  ///
  /// In en, this message translates to:
  /// **'Turning this off stops future observations from being saved. Existing history is not deleted, and live assistance remains available.'**
  String get visualMemoryConsentHelp;

  /// No description provided for @faceBlurring.
  ///
  /// In en, this message translates to:
  /// **'Blur faces in newly stored images'**
  String get faceBlurring;

  /// No description provided for @faceBlurringHelp.
  ///
  /// In en, this message translates to:
  /// **'Best effort only. Some faces may remain undetected. This applies only to newly stored images; existing images and backups are unchanged. Live video and live AI evidence remain original. Face blurring does not guarantee anonymity.'**
  String get faceBlurringHelp;

  /// No description provided for @privacyAccessKey.
  ///
  /// In en, this message translates to:
  /// **'Privacy access key'**
  String get privacyAccessKey;

  /// No description provided for @privacyAccessKeyHelp.
  ///
  /// In en, this message translates to:
  /// **'Enter the server administrator key to change privacy settings. NORYA does not save this key on the phone.'**
  String get privacyAccessKeyHelp;

  /// No description provided for @loadPrivacySettings.
  ///
  /// In en, this message translates to:
  /// **'Load privacy settings'**
  String get loadPrivacySettings;

  /// No description provided for @savePrivacySettings.
  ///
  /// In en, this message translates to:
  /// **'Save privacy settings'**
  String get savePrivacySettings;

  /// No description provided for @privacySettingsLoaded.
  ///
  /// In en, this message translates to:
  /// **'Privacy settings loaded.'**
  String get privacySettingsLoaded;

  /// No description provided for @privacySettingsSaved.
  ///
  /// In en, this message translates to:
  /// **'Privacy settings saved.'**
  String get privacySettingsSaved;

  /// No description provided for @privacyAdministrationDisabled.
  ///
  /// In en, this message translates to:
  /// **'Privacy administration is not configured on the server.'**
  String get privacyAdministrationDisabled;

  /// No description provided for @retention.
  ///
  /// In en, this message translates to:
  /// **'Retention'**
  String get retention;

  /// No description provided for @keepUntilDeleted.
  ///
  /// In en, this message translates to:
  /// **'Keep until manually deleted'**
  String get keepUntilDeleted;

  /// No description provided for @retentionDays.
  ///
  /// In en, this message translates to:
  /// **'{days} days'**
  String retentionDays(int days);

  /// No description provided for @retentionAutomaticDeletionHelp.
  ///
  /// In en, this message translates to:
  /// **'Choosing 7, 30, or 90 days authorizes the local server to automatically delete older visual-memory observations when automatic cleanup is activated. Keep until manually deleted is never removed automatically.'**
  String get retentionAutomaticDeletionHelp;

  /// No description provided for @manageBackupsOnDashboard.
  ///
  /// In en, this message translates to:
  /// **'Retention previews, confirmed deletion, backup, validation, and restore are available in the protected local NORYA dashboard.'**
  String get manageBackupsOnDashboard;

  /// No description provided for @proactiveObservations.
  ///
  /// In en, this message translates to:
  /// **'Proactive Observations'**
  String get proactiveObservations;

  /// No description provided for @proactiveObservationsHelp.
  ///
  /// In en, this message translates to:
  /// **'When live video is active, NORYA can announce confirmed people, chairs, and vehicles using the current camera view.'**
  String get proactiveObservationsHelp;

  /// No description provided for @proactiveObservationsDisclaimer.
  ///
  /// In en, this message translates to:
  /// **'Observations describe camera-view detections only. They are not navigation or safety guarantees and do not replace a cane, guide dog, or other mobility aid.'**
  String get proactiveObservationsDisclaimer;

  /// No description provided for @proactiveObservationsEnabled.
  ///
  /// In en, this message translates to:
  /// **'Proactive observations enabled'**
  String get proactiveObservationsEnabled;

  /// No description provided for @proactiveObservationsDisabled.
  ///
  /// In en, this message translates to:
  /// **'Proactive observations disabled'**
  String get proactiveObservationsDisabled;

  /// No description provided for @proactiveObservationsUnavailable.
  ///
  /// In en, this message translates to:
  /// **'Proactive observations are temporarily unavailable'**
  String get proactiveObservationsUnavailable;

  /// No description provided for @deviceSecurity.
  ///
  /// In en, this message translates to:
  /// **'Device security'**
  String get deviceSecurity;

  /// No description provided for @deviceSecuritySettingsHelp.
  ///
  /// In en, this message translates to:
  /// **'Pair this iPhone with your local NORYA server. The device credential is protected by the iOS Keychain and is separate from administrator access.'**
  String get deviceSecuritySettingsHelp;

  /// No description provided for @manageDevicePairing.
  ///
  /// In en, this message translates to:
  /// **'Manage device pairing'**
  String get manageDevicePairing;

  /// No description provided for @pairThisDevice.
  ///
  /// In en, this message translates to:
  /// **'Pair this iPhone'**
  String get pairThisDevice;

  /// No description provided for @devicePairingDescription.
  ///
  /// In en, this message translates to:
  /// **'Ask the NORYA administrator for a temporary eight-digit pairing code, then enter it below. The code can be used only once and expires quickly.'**
  String get devicePairingDescription;

  /// No description provided for @devicePairingChecking.
  ///
  /// In en, this message translates to:
  /// **'Checking this device\'s secure credential…'**
  String get devicePairingChecking;

  /// No description provided for @deviceNotPaired.
  ///
  /// In en, this message translates to:
  /// **'This iPhone is not paired. NORYA remains compatible while device authentication is optional.'**
  String get deviceNotPaired;

  /// No description provided for @devicePairingRequired.
  ///
  /// In en, this message translates to:
  /// **'Pair this iPhone with NORYA before accessing protected features.'**
  String get devicePairingRequired;

  /// No description provided for @devicePaired.
  ///
  /// In en, this message translates to:
  /// **'This iPhone is securely paired with NORYA.'**
  String get devicePaired;

  /// No description provided for @deviceCredentialExpired.
  ///
  /// In en, this message translates to:
  /// **'This device credential has expired. Pair the iPhone again with a new code.'**
  String get deviceCredentialExpired;

  /// No description provided for @deviceCredentialRevoked.
  ///
  /// In en, this message translates to:
  /// **'This device credential was revoked or is no longer valid. Pair the iPhone again.'**
  String get deviceCredentialRevoked;

  /// No description provided for @eightDigitPairingCode.
  ///
  /// In en, this message translates to:
  /// **'Eight-digit pairing code'**
  String get eightDigitPairingCode;

  /// No description provided for @pairingCodeHelp.
  ///
  /// In en, this message translates to:
  /// **'The administrator creates this temporary code on the trusted local NORYA server.'**
  String get pairingCodeHelp;

  /// No description provided for @deviceName.
  ///
  /// In en, this message translates to:
  /// **'Device name'**
  String get deviceName;

  /// No description provided for @pairDevice.
  ///
  /// In en, this message translates to:
  /// **'Pair device'**
  String get pairDevice;

  /// No description provided for @pairingDevice.
  ///
  /// In en, this message translates to:
  /// **'Pairing device…'**
  String get pairingDevice;

  /// No description provided for @unpairDevice.
  ///
  /// In en, this message translates to:
  /// **'Unpair this iPhone'**
  String get unpairDevice;

  /// No description provided for @unpairDeviceTitle.
  ///
  /// In en, this message translates to:
  /// **'Unpair this iPhone?'**
  String get unpairDeviceTitle;

  /// No description provided for @unpairDeviceConfirmation.
  ///
  /// In en, this message translates to:
  /// **'The device credential will be permanently removed from this iPhone\'s Keychain. Your settings and question history will remain unchanged. An administrator can separately revoke its server record.'**
  String get unpairDeviceConfirmation;

  /// No description provided for @pairingCodeInvalid.
  ///
  /// In en, this message translates to:
  /// **'Enter the valid eight-digit pairing code before it expires.'**
  String get pairingCodeInvalid;

  /// No description provided for @deviceNameInvalid.
  ///
  /// In en, this message translates to:
  /// **'Enter a device name between 1 and 80 characters.'**
  String get deviceNameInvalid;

  /// No description provided for @deviceCredentialStorageFailed.
  ///
  /// In en, this message translates to:
  /// **'The credential could not be accessed securely in the iOS Keychain.'**
  String get deviceCredentialStorageFailed;

  /// No description provided for @tooManyPairingAttempts.
  ///
  /// In en, this message translates to:
  /// **'Too many pairing attempts. Wait a moment and request a new code if needed.'**
  String get tooManyPairingAttempts;

  /// No description provided for @devicePairingUnavailable.
  ///
  /// In en, this message translates to:
  /// **'Device pairing is not available on the backend yet.'**
  String get devicePairingUnavailable;

  /// No description provided for @devicePairingFailed.
  ///
  /// In en, this message translates to:
  /// **'Device pairing failed. Check the code, HTTPS connection, and backend status.'**
  String get devicePairingFailed;

  /// No description provided for @deviceCredentialExpires.
  ///
  /// In en, this message translates to:
  /// **'Credential expires {date}'**
  String deviceCredentialExpires(String date);

  /// No description provided for @pairedDeviceDetails.
  ///
  /// In en, this message translates to:
  /// **'Paired device {name}. Credential expires {date}.'**
  String pairedDeviceDetails(String name, String date);

  /// No description provided for @devicePairingAdminSeparation.
  ///
  /// In en, this message translates to:
  /// **'Pairing grants ordinary application access only. It never stores or grants the administrator credential, and active WebRTC sessions continue using their separate session tokens.'**
  String get devicePairingAdminSeparation;

  /// No description provided for @appearanceAndLanguage.
  ///
  /// In en, this message translates to:
  /// **'Appearance and language'**
  String get appearanceAndLanguage;

  /// No description provided for @appearanceAndLanguageDescription.
  ///
  /// In en, this message translates to:
  /// **'Choose the application language and a stronger-contrast visual mode.'**
  String get appearanceAndLanguageDescription;

  /// No description provided for @highContrast.
  ///
  /// In en, this message translates to:
  /// **'High-contrast mode'**
  String get highContrast;

  /// No description provided for @highContrastHelp.
  ///
  /// In en, this message translates to:
  /// **'Strengthens text, boundaries, controls, and focus indicators without reducing content.'**
  String get highContrastHelp;

  /// No description provided for @connectionSettings.
  ///
  /// In en, this message translates to:
  /// **'Connection'**
  String get connectionSettings;

  /// No description provided for @connectionSettingsDescription.
  ///
  /// In en, this message translates to:
  /// **'Configure and test the trusted local NORYA server.'**
  String get connectionSettingsDescription;

  /// No description provided for @voiceAndObservations.
  ///
  /// In en, this message translates to:
  /// **'Voice and observations'**
  String get voiceAndObservations;

  /// No description provided for @voiceAndObservationsDescription.
  ///
  /// In en, this message translates to:
  /// **'Control proactive spoken observations and review their safety limits.'**
  String get voiceAndObservationsDescription;

  /// No description provided for @voiceDiagnostics.
  ///
  /// In en, this message translates to:
  /// **'Arabic voice diagnostics'**
  String get voiceDiagnostics;

  /// No description provided for @voiceDiagnosticsDescription.
  ///
  /// In en, this message translates to:
  /// **'Shows installed Arabic voices and the latest voice NORYA selected. No speech or personal content is recorded.'**
  String get voiceDiagnosticsDescription;

  /// No description provided for @voiceDiagnosticsUnavailable.
  ///
  /// In en, this message translates to:
  /// **'Voice diagnostics are unavailable on this device.'**
  String get voiceDiagnosticsUnavailable;

  /// No description provided for @selectedSynthesisVoice.
  ///
  /// In en, this message translates to:
  /// **'Latest selected voice'**
  String get selectedSynthesisVoice;

  /// No description provided for @availableArabicVoices.
  ///
  /// In en, this message translates to:
  /// **'Installed Arabic voices'**
  String get availableArabicVoices;

  /// No description provided for @voiceNotSelectedYet.
  ///
  /// In en, this message translates to:
  /// **'No synthesis voice has been selected yet.'**
  String get voiceNotSelectedYet;

  /// No description provided for @refreshVoiceDiagnostics.
  ///
  /// In en, this message translates to:
  /// **'Refresh voice diagnostics'**
  String get refreshVoiceDiagnostics;

  /// No description provided for @voiceQualityPremium.
  ///
  /// In en, this message translates to:
  /// **'Premium'**
  String get voiceQualityPremium;

  /// No description provided for @voiceQualityEnhanced.
  ///
  /// In en, this message translates to:
  /// **'Enhanced'**
  String get voiceQualityEnhanced;

  /// No description provided for @voiceQualityStandard.
  ///
  /// In en, this message translates to:
  /// **'Standard'**
  String get voiceQualityStandard;

  /// No description provided for @securityAndPrivacy.
  ///
  /// In en, this message translates to:
  /// **'Security and privacy'**
  String get securityAndPrivacy;

  /// No description provided for @securityAndPrivacyDescription.
  ///
  /// In en, this message translates to:
  /// **'Manage device pairing, consent, face blurring, and retention.'**
  String get securityAndPrivacyDescription;

  /// No description provided for @aboutNorya.
  ///
  /// In en, this message translates to:
  /// **'About NORYA'**
  String get aboutNorya;

  /// No description provided for @aboutNoryaDescription.
  ///
  /// In en, this message translates to:
  /// **'Accessibility commitments and application version.'**
  String get aboutNoryaDescription;

  /// No description provided for @searchHistory.
  ///
  /// In en, this message translates to:
  /// **'Search history'**
  String get searchHistory;

  /// No description provided for @searchHistoryHint.
  ///
  /// In en, this message translates to:
  /// **'Search questions and answers'**
  String get searchHistoryHint;

  /// No description provided for @allHistory.
  ///
  /// In en, this message translates to:
  /// **'All'**
  String get allHistory;

  /// No description provided for @uncertainHistory.
  ///
  /// In en, this message translates to:
  /// **'Uncertain'**
  String get uncertainHistory;

  /// No description provided for @historyToday.
  ///
  /// In en, this message translates to:
  /// **'Today'**
  String get historyToday;

  /// No description provided for @historyYesterday.
  ///
  /// In en, this message translates to:
  /// **'Yesterday'**
  String get historyYesterday;

  /// No description provided for @historyEarlier.
  ///
  /// In en, this message translates to:
  /// **'Earlier'**
  String get historyEarlier;

  /// No description provided for @noHistoryMatches.
  ///
  /// In en, this message translates to:
  /// **'No saved questions match this search or filter.'**
  String get noHistoryMatches;

  /// No description provided for @visualAiProvider.
  ///
  /// In en, this message translates to:
  /// **'Visual AI Provider'**
  String get visualAiProvider;

  /// No description provided for @visualAiProviderDescription.
  ///
  /// In en, this message translates to:
  /// **'Choose where NORYA processes visual questions. Provider changes do not interrupt the camera.'**
  String get visualAiProviderDescription;

  /// No description provided for @loadProviderSettings.
  ///
  /// In en, this message translates to:
  /// **'Load provider settings'**
  String get loadProviderSettings;

  /// No description provided for @currentProvider.
  ///
  /// In en, this message translates to:
  /// **'Current provider'**
  String get currentProvider;

  /// No description provided for @localAiName.
  ///
  /// In en, this message translates to:
  /// **'Local AI — Qwen'**
  String get localAiName;

  /// No description provided for @localAiDescription.
  ///
  /// In en, this message translates to:
  /// **'Processed on your Mac. Images and questions stay on your local NORYA system.'**
  String get localAiDescription;

  /// No description provided for @cloudAiName.
  ///
  /// In en, this message translates to:
  /// **'Cloud AI — OpenAI'**
  String get cloudAiName;

  /// No description provided for @cloudAiDescription.
  ///
  /// In en, this message translates to:
  /// **'Selected images and questions are sent to an external cloud service after explicit consent.'**
  String get cloudAiDescription;

  /// No description provided for @providerSelected.
  ///
  /// In en, this message translates to:
  /// **'Selected'**
  String get providerSelected;

  /// No description provided for @cloudConsentEnabled.
  ///
  /// In en, this message translates to:
  /// **'Cloud consent enabled'**
  String get cloudConsentEnabled;

  /// No description provided for @cloudConsentDisabled.
  ///
  /// In en, this message translates to:
  /// **'Cloud consent disabled'**
  String get cloudConsentDisabled;

  /// No description provided for @openAiConfigured.
  ///
  /// In en, this message translates to:
  /// **'OpenAI configured'**
  String get openAiConfigured;

  /// No description provided for @openAiNotConfigured.
  ///
  /// In en, this message translates to:
  /// **'OpenAI not configured'**
  String get openAiNotConfigured;

  /// No description provided for @providerTechnicalDetails.
  ///
  /// In en, this message translates to:
  /// **'Technical details and limits'**
  String get providerTechnicalDetails;

  /// No description provided for @providerModel.
  ///
  /// In en, this message translates to:
  /// **'Model: {model}'**
  String providerModel(String model);

  /// No description provided for @providerImagesPerRequest.
  ///
  /// In en, this message translates to:
  /// **'Maximum images per request: {count}'**
  String providerImagesPerRequest(int count);

  /// No description provided for @providerDailyRequests.
  ///
  /// In en, this message translates to:
  /// **'Daily request limit: {count}'**
  String providerDailyRequests(int count);

  /// No description provided for @providerMonthlyRequests.
  ///
  /// In en, this message translates to:
  /// **'Monthly request limit: {count}'**
  String providerMonthlyRequests(int count);

  /// No description provided for @providerDailySpend.
  ///
  /// In en, this message translates to:
  /// **'Daily spending limit: {amount}'**
  String providerDailySpend(String amount);

  /// No description provided for @providerMonthlySpend.
  ///
  /// In en, this message translates to:
  /// **'Monthly spending limit: {amount}'**
  String providerMonthlySpend(String amount);

  /// No description provided for @cloudConsentTitle.
  ///
  /// In en, this message translates to:
  /// **'Allow external visual processing?'**
  String get cloudConsentTitle;

  /// No description provided for @cloudConsentExplanation.
  ///
  /// In en, this message translates to:
  /// **'OpenAI requires external processing. Local Qwen remains available without cloud processing.'**
  String get cloudConsentExplanation;

  /// No description provided for @cloudProcessingDisclosureV1.
  ///
  /// In en, this message translates to:
  /// **'When OpenAI is explicitly selected, NORYA sends only the selected visual evidence, the question, capture times, and bounded advisory metadata to OpenAI for external processing. OpenAI\'s applicable API retention and abuse-monitoring policies apply. Local Qwen remains available separately. Consent can be withdrawn at any time and no cloud fallback is automatic.'**
  String get cloudProcessingDisclosureV1;

  /// No description provided for @cloudConsentAcknowledgement.
  ///
  /// In en, this message translates to:
  /// **'I understand that selected images and my questions will be transmitted to OpenAI for processing.'**
  String get cloudConsentAcknowledgement;

  /// No description provided for @activateCloudProvider.
  ///
  /// In en, this message translates to:
  /// **'Consent and activate OpenAI'**
  String get activateCloudProvider;

  /// No description provided for @providerSettingsLoaded.
  ///
  /// In en, this message translates to:
  /// **'Visual AI provider settings loaded.'**
  String get providerSettingsLoaded;

  /// No description provided for @localProviderActivated.
  ///
  /// In en, this message translates to:
  /// **'Local Qwen is active and cloud consent is disabled.'**
  String get localProviderActivated;

  /// No description provided for @cloudProviderActivated.
  ///
  /// In en, this message translates to:
  /// **'OpenAI is active with explicit cloud consent.'**
  String get cloudProviderActivated;

  /// No description provided for @providerAdministratorRequired.
  ///
  /// In en, this message translates to:
  /// **'Enter the administrator key to view or change the Visual AI provider.'**
  String get providerAdministratorRequired;

  /// No description provided for @providerAuthorizationRejected.
  ///
  /// In en, this message translates to:
  /// **'The administrator authorization was rejected.'**
  String get providerAuthorizationRejected;

  /// No description provided for @providerNotConfigured.
  ///
  /// In en, this message translates to:
  /// **'OpenAI is not configured on this server. Local Qwen remains available.'**
  String get providerNotConfigured;

  /// No description provided for @providerConsentRequired.
  ///
  /// In en, this message translates to:
  /// **'OpenAI requires explicit cloud-processing consent. Local Qwen remains available.'**
  String get providerConsentRequired;

  /// No description provided for @providerSpendingLimit.
  ///
  /// In en, this message translates to:
  /// **'The configured cloud spending or request limit was reached. Switch to Local Qwen or try again after the limit resets.'**
  String get providerSpendingLimit;

  /// No description provided for @providerRateLimited.
  ///
  /// In en, this message translates to:
  /// **'The cloud provider is temporarily rate limited. Try again later or select Local Qwen.'**
  String get providerRateLimited;

  /// No description provided for @providerUnavailable.
  ///
  /// In en, this message translates to:
  /// **'The selected provider is unavailable. No silent fallback was used.'**
  String get providerUnavailable;

  /// No description provided for @providerPrivacyFailure.
  ///
  /// In en, this message translates to:
  /// **'Cloud privacy preparation failed, so no image was sent.'**
  String get providerPrivacyFailure;

  /// No description provided for @providerInvalidResponse.
  ///
  /// In en, this message translates to:
  /// **'The selected provider returned an invalid response. No fallback was used.'**
  String get providerInvalidResponse;
}

class _AppLocalizationsDelegate
    extends LocalizationsDelegate<AppLocalizations> {
  const _AppLocalizationsDelegate();

  @override
  Future<AppLocalizations> load(Locale locale) {
    return SynchronousFuture<AppLocalizations>(lookupAppLocalizations(locale));
  }

  @override
  bool isSupported(Locale locale) =>
      <String>['ar', 'en', 'fr'].contains(locale.languageCode);

  @override
  bool shouldReload(_AppLocalizationsDelegate old) => false;
}

AppLocalizations lookupAppLocalizations(Locale locale) {
  // Lookup logic when only language code is specified.
  switch (locale.languageCode) {
    case 'ar':
      return AppLocalizationsAr();
    case 'en':
      return AppLocalizationsEn();
    case 'fr':
      return AppLocalizationsFr();
  }

  throw FlutterError(
    'AppLocalizations.delegate failed to load unsupported locale "$locale". This is likely '
    'an issue with the localizations generation tool. Please file an issue '
    'on GitHub with a reproducible sample app and the gen-l10n configuration '
    'that was used.',
  );
}
