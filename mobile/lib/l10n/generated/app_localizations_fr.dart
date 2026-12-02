// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for French (`fr`).
class AppLocalizationsFr extends AppLocalizations {
  AppLocalizationsFr([String locale = 'fr']) : super(locale);

  @override
  String get appTitle => 'NORYA';

  @override
  String get appSubtitle => 'Votre assistant visuel à commande vocale';

  @override
  String get home => 'Accueil';

  @override
  String get liveCamera => 'Caméra en direct';

  @override
  String get askAi => 'Interroger NORYA';

  @override
  String get history => 'Historique';

  @override
  String get settings => 'Réglages';

  @override
  String get homeHeadline => 'Découvrez NORYA';

  @override
  String get homeDescription =>
      'NORYA vous aide à comprendre ce qui vous entoure grâce aux souvenirs visuels enregistrés et à la caméra en direct.';

  @override
  String get quickActions => 'Actions rapides';

  @override
  String get askAboutMemories => 'Interroger les images enregistrées';

  @override
  String get askAboutMemoriesDescription =>
      'Posez une question en anglais, français ou arabe.';

  @override
  String get openLiveCamera => 'Ouvrir la caméra';

  @override
  String get openLiveCameraDescription =>
      'Consultez les commandes et l’état de connexion.';

  @override
  String get open => 'Ouvrir';

  @override
  String get connectionStatus => 'Connexion au backend';

  @override
  String get backendConfigured => 'Adresse du backend configurée';

  @override
  String get backendNotConfigured => 'Adresse du backend non configurée';

  @override
  String get configureInSettings =>
      'Configurez l’adresse FastAPI dans les réglages avant de poser une question.';

  @override
  String get recentActivity => 'Activité récente';

  @override
  String get noRecentActivity => 'Aucune question pour le moment.';

  @override
  String historyItems(int count) {
    return '$count questions enregistrées';
  }

  @override
  String get liveCameraTitle => 'Caméra en direct';

  @override
  String get cameraPlaceholder => 'Aperçu de la caméra';

  @override
  String get cameraNotConnected => 'Caméra non connectée';

  @override
  String get streamingNotConnectedExplanation =>
      'La caméra est éteinte. Démarrez-la pour envoyer la vidéo vers le backend configuré.';

  @override
  String get startCamera => 'Démarrer la caméra';

  @override
  String get stopCamera => 'Arrêter la caméra';

  @override
  String get cameraStarting => 'Démarrage de la caméra…';

  @override
  String get cameraConnecting => 'Connexion au backend…';

  @override
  String get cameraTransportConnected =>
      'Connexion au backend établie. En attente de la vidéo de la caméra…';

  @override
  String get cameraReconnecting =>
      'La connexion en direct a été interrompue. Reconnexion en cours…';

  @override
  String get cameraFallingBack =>
      'L’encodeur 1080p n’a pas démarré. Nouvelle tentative unique en 720p…';

  @override
  String get cameraStreaming => 'Caméra connectée et diffusion en cours.';

  @override
  String get cameraStopping => 'Arrêt de la caméra…';

  @override
  String get cameraPermissionDenied =>
      'L’accès à la caméra a été refusé. Autorisez-le dans les réglages de l’iPhone, puis réessayez.';

  @override
  String get cameraUnavailableMessage =>
      'La caméra est indisponible. Vérifiez qu’une autre application ne l’utilise pas, puis réessayez.';

  @override
  String get cameraConnectionFailed =>
      'La session de caméra en direct s’est terminée de manière inattendue. Redémarrez la caméra. Si le problème persiste, consultez les diagnostics de connexion.';

  @override
  String get cameraRecoveryFailed =>
      'La caméra n’a pas pu se reconnecter dans les 10 secondes. Vérifiez le Wi-Fi et redémarrez la caméra.';

  @override
  String get cameraTerminalReconnectFailed =>
      'La session caméra s’est terminée et l’unique tentative de reconnexion automatique a échoué. Redémarrez la caméra.';

  @override
  String get cameraMediaNotFlowing =>
      'La connexion au backend a réussi, mais la vidéo n’a démarré ni en 1080p ni en 720p. Arrêtez la caméra, puis réessayez.';

  @override
  String get askAiTitle => 'Interroger NORYA';

  @override
  String get askDescription =>
      'Interrogez les images capturées précédemment. Les réponses utilisent la recherche sémantique et des preuves visuelles.';

  @override
  String get questionLabel => 'Votre question';

  @override
  String get questionHint =>
      'Par exemple : Où ai-je vu mon téléphone pour la dernière fois ?';

  @override
  String get english => 'Anglais';

  @override
  String get french => 'Français';

  @override
  String get arabic => 'Arabe';

  @override
  String get askButton => 'Interroger NORYA';

  @override
  String get askingStatus =>
      'Recherche des preuves visuelles et préparation de la réponse…';

  @override
  String get answer => 'Réponse';

  @override
  String get uncertainAnswer =>
      'Les preuves disponibles peuvent être incomplètes.';

  @override
  String get evidence => 'Preuves';

  @override
  String frameEvidence(int frameId, String similarity) {
    return 'Image $frameId · similarité $similarity';
  }

  @override
  String get noEvidence => 'Aucune image justificative n’a été renvoyée.';

  @override
  String get askEmpty => 'Saisissez une question avant d’interroger l’IA.';

  @override
  String get invalidBackendUrl =>
      'Saisissez une adresse complète commençant par http:// ou https://.';

  @override
  String get connectionFailed =>
      'Impossible de joindre le backend. Vérifiez l’adresse et le réseau.';

  @override
  String get dnsResolutionFailed =>
      'Impossible de résoudre le nom du backend. Vérifiez que l’iPhone et le Mac sont sur le même réseau local.';

  @override
  String get networkRoutingFailed =>
      'Impossible de joindre le backend sur le réseau actuel. Vérifiez le Wi-Fi et l’accès au réseau local.';

  @override
  String get tlsValidationFailed =>
      'Impossible de vérifier le certificat HTTPS du backend. Vérifiez que l’autorité locale NORYA est installée et entièrement approuvée.';

  @override
  String connectionDiagnosticCode(String code) {
    return 'Code de diagnostic : $code';
  }

  @override
  String get invalidResponse => 'Le backend a renvoyé une réponse inattendue.';

  @override
  String get serviceUnavailable =>
      'Le service d’IA est actuellement indisponible.';

  @override
  String get requestTimedOut => 'La requête a expiré. Veuillez réessayer.';

  @override
  String get requestFailed => 'La requête a échoué. Veuillez réessayer.';

  @override
  String get historyTitle => 'Historique des questions';

  @override
  String get historyEmpty => 'Votre historique est vide';

  @override
  String get historyEmptyDescription =>
      'Les questions et réponses réussies seront enregistrées sur cet appareil.';

  @override
  String get clearHistory => 'Effacer l’historique';

  @override
  String get clearHistoryConfirmTitle => 'Effacer tout l’historique ?';

  @override
  String get clearHistoryConfirmBody =>
      'Cette action supprime les questions et réponses enregistrées sur cet appareil.';

  @override
  String get cancel => 'Annuler';

  @override
  String get clear => 'Effacer';

  @override
  String get uncertain => 'Incertain';

  @override
  String get settingsTitle => 'Réglages';

  @override
  String get language => 'Langue de l’application';

  @override
  String get backendAddress => 'Adresse du backend FastAPI';

  @override
  String get backendAddressHint => 'Exemple : http://192.168.1.20:8000';

  @override
  String get backendAddressHelp =>
      'Utilisez l’adresse réseau local de votre Mac pour un iPhone physique. N’utilisez pas localhost sur le téléphone.';

  @override
  String get saveSettings => 'Enregistrer';

  @override
  String get settingsSaved => 'Réglages enregistrés.';

  @override
  String get testConnection => 'Tester la connexion';

  @override
  String get testingConnection => 'Test de la connexion au backend…';

  @override
  String get connected => 'La connexion à NORYA est établie.';

  @override
  String applicationVersion(String version, String buildNumber) {
    return 'NORYA version $version (build $buildNumber)';
  }

  @override
  String get accessibility => 'Accessibilité';

  @override
  String get accessibilityDescription =>
      'L’interface utilise de grands contrôles, des libellés visibles, un contraste élevé, un texte adaptable et des informations pour les lecteurs d’écran.';

  @override
  String get liveCameraPrivacy =>
      'La vidéo est envoyée sans audio. Le backend traite au maximum une image par seconde.';

  @override
  String get liveQuestionTitle => 'Interroger la vue actuelle';

  @override
  String get liveQuestionDescription =>
      'Posez une question fondée uniquement sur une image récente de cette session caméra active.';

  @override
  String get liveQuestionHint =>
      'Par exemple : Qu’est-ce que je regarde en ce moment ?';

  @override
  String get askLiveButton => 'Interroger cette vue';

  @override
  String get liveAskingStatus => 'Analyse de l’image actuelle de la caméra…';

  @override
  String get liveCameraNotReady =>
      'Aucune image récente et nette n’est encore prête. Gardez la caméra stable et réessayez.';

  @override
  String get liveSessionEnded =>
      'La session caméra est terminée. Redémarrez la caméra et réessayez.';

  @override
  String get liveQuestionRecoveryFailed =>
      'La question n’a pas pu être terminée car la caméra ne s’est pas reconnectée à temps.';

  @override
  String get liveQuestionStatusUncertain =>
      'La caméra s’est déconnectée pendant le traitement de la question. Elle n’a pas été répétée automatiquement afin d’éviter une réponse en double.';

  @override
  String liveEvidenceCapturedAt(String timestamp) {
    return 'Image de preuve capturée à $timestamp';
  }

  @override
  String liveEvidenceFrame(int frameId) {
    return 'Image enregistrée $frameId';
  }

  @override
  String get processing => 'Traitement';

  @override
  String get notConnected => 'Non connecté';

  @override
  String get askByVoice => 'Interroger NORYA à voix haute';

  @override
  String get askByVoiceHint =>
      'Lance l’écoute et envoie automatiquement la question lorsque vous avez fini de parler.';

  @override
  String get cancelVoiceQuestion => 'Annuler la question vocale';

  @override
  String get cancelVoiceQuestionHint =>
      'Arrête l’écoute et conserve la transcription pour la modifier.';

  @override
  String get askAnotherVoiceQuestion => 'Poser une autre question vocale';

  @override
  String get askAnotherVoiceQuestionHint =>
      'Interrompt la réponse actuelle et lance l’écoute d’une nouvelle question.';

  @override
  String get stopSpeaking => 'Arrêter la réponse vocale';

  @override
  String get voiceListening =>
      'NORYA vous écoute. Posez votre question maintenant.';

  @override
  String get voiceProcessing => 'NORYA traite votre question vocale.';

  @override
  String get voiceSpeaking => 'NORYA lit la réponse à voix haute.';

  @override
  String get microphonePermissionDenied =>
      'L’accès au microphone a été refusé. Autorisez-le dans les réglages de l’iPhone, puis réessayez.';

  @override
  String get speechRecognitionPermissionDenied =>
      'L’accès à la reconnaissance vocale a été refusé ou restreint. Autorisez-le dans les réglages de l’iPhone, puis réessayez.';

  @override
  String get speechLanguageUnavailable =>
      'La reconnaissance vocale n’est pas disponible dans la langue sélectionnée sur cet iPhone.';

  @override
  String get speechVoiceUnavailable =>
      'Aucune voix pour la langue sélectionnée n’est installée sur cet iPhone.';

  @override
  String get speechNetworkUnavailable =>
      'La reconnaissance vocale est indisponible. Vérifiez la connexion Internet, puis réessayez.';

  @override
  String get speechNotRecognized =>
      'Aucune parole n’a été reconnue. Touchez le microphone et réessayez.';

  @override
  String get speechIncomplete =>
      'La phrase ne s’est pas terminée de manière fiable. Vérifiez la transcription et utilisez le bouton manuel.';

  @override
  String get speechBusy =>
      'La reconnaissance vocale est occupée. Patientez un instant, puis réessayez.';

  @override
  String get speechPlaybackFailed => 'La réponse vocale n’a pas pu être lue.';

  @override
  String get voiceSubmissionFailed =>
      'La question vocale n’a pas pu recevoir de réponse. Consultez l’erreur affichée et réessayez.';

  @override
  String get voiceInteractionFailed =>
      'L’interaction vocale a échoué. Veuillez réessayer.';

  @override
  String get handsFreeNavigation => 'Mains libres';

  @override
  String get handsFreeAssistantTitle => 'Assistant mains libres';

  @override
  String get handsFreeAssistantDescription =>
      'Choisissez la mémoire visuelle enregistrée ou la caméra en direct, puis lancez une conversation vocale complète avec NORYA.';

  @override
  String get handsFreeMemoryMode => 'Mémoire';

  @override
  String get handsFreeLiveMode => 'Direct';

  @override
  String get handsFreeMemoryDescription =>
      'Les questions utilisent les images enregistrées et la recherche historique existante.';

  @override
  String get handsFreeLiveDescription =>
      'Démarre la caméra et répond uniquement à partir de la session en direct active.';

  @override
  String get startHandsFree => 'Démarrer le mode mains libres';

  @override
  String get stopHandsFree => 'Arrêter le mode mains libres';

  @override
  String get startHandsFreeHint =>
      'Commence l’écoute de la phrase d’activation dans le mode sélectionné.';

  @override
  String get stopHandsFreeHint =>
      'Arrête l’écoute et libère le microphone et la caméra en direct.';

  @override
  String get handsFreeWakeGuidance =>
      'Dites Bonjour, NORYA, Hey NORYA, Nora ou Nuria';

  @override
  String get handsFreeVoiceCommandsHelp =>
      'Vous pouvez poser une question visuelle ou dire des commandes comme Démarre la caméra, Ouvre la mémoire, Passe en mode direct ou Arrête d’écouter.';

  @override
  String get automaticHandsFreeListening =>
      'Démarrer automatiquement le mode mains libres';

  @override
  String get automaticHandsFreeListeningHelp =>
      'Lorsque cette option est activée, l’écoute de la phrase d’activation commence à l’ouverture du mode mains libres. Elle s’arrête lorsque vous quittez l’écran ou que NORYA passe en arrière-plan.';

  @override
  String get microphoneActive => 'Microphone actif et à l’écoute';

  @override
  String get microphoneInactive => 'Microphone inactif';

  @override
  String get handsFreeTransitioning =>
      'Préparation de l’assistant mains libres…';

  @override
  String get handsFreePreparingAnswer => 'NORYA prépare la réponse…';

  @override
  String get handsFreeConversationTranscript =>
      'Transcription de la conversation';

  @override
  String get recognizedQuestion => 'Question reconnue';

  @override
  String get noRecognizedQuestion => 'Aucune question reconnue pour le moment.';

  @override
  String get noHandsFreeAnswer => 'Aucune réponse pour le moment.';

  @override
  String get handsFreeMode => 'Mode mains libres';

  @override
  String get handsFreeModeDescription =>
      'Écoute une courte phrase d’activation lorsque NORYA est ouverte. L’audio d’activation n’est pas envoyé au backend.';

  @override
  String get handsFreeDisabled => 'Le mode mains libres est désactivé.';

  @override
  String get handsFreeStandby =>
      'Mode mains libres en veille. En attente de la disponibilité du microphone.';

  @override
  String get handsFreeListening =>
      'Le mode mains libres écoute une phrase d’activation.';

  @override
  String get handsFreeAcknowledging =>
      'Phrase d’activation reconnue. NORYA vous répond.';

  @override
  String get handsFreeConversation =>
      'Le mode mains libres écoute votre question ou prépare la réponse.';

  @override
  String get handsFreeError =>
      'Le mode mains libres s’est arrêté à cause d’une erreur de reconnaissance vocale. Désactivez-le puis réactivez-le pour réessayer.';

  @override
  String wakePhraseRecognized(String phrase) {
    return 'Phrase d’activation reconnue : $phrase';
  }

  @override
  String get privacyAndData => 'Confidentialité et données';

  @override
  String get privacyExplanation =>
      'NORYA utilise la caméra et le microphone pour l’assistance. Avec votre consentement, les images acceptées, les horodatages, les objets détectés, le texte OCR et les embeddings sémantiques sont stockés sur votre serveur NORYA local pour la mémoire visuelle et les questions historiques.';

  @override
  String get visualMemoryConsent =>
      'Capture persistante de la mémoire visuelle';

  @override
  String get visualMemoryConsentHelp =>
      'La désactivation arrête l’enregistrement des futures observations. L’historique existant n’est pas supprimé et l’assistance en direct reste disponible.';

  @override
  String get faceBlurring =>
      'Flouter les visages dans les nouvelles images enregistrées';

  @override
  String get faceBlurringHelp =>
      'Protection au mieux : certains visages peuvent ne pas être détectés. Cela s’applique uniquement aux nouvelles images enregistrées ; les images et sauvegardes existantes restent inchangées. La vidéo en direct et les preuves utilisées par l’IA en direct restent originales. Le floutage des visages ne garantit pas l’anonymat.';

  @override
  String get privacyAccessKey => 'Clé d’accès à la confidentialité';

  @override
  String get privacyAccessKeyHelp =>
      'Saisissez la clé administrateur du serveur pour modifier les réglages. NORYA ne l’enregistre pas sur le téléphone.';

  @override
  String get loadPrivacySettings => 'Charger les réglages de confidentialité';

  @override
  String get savePrivacySettings =>
      'Enregistrer les réglages de confidentialité';

  @override
  String get privacySettingsLoaded => 'Réglages de confidentialité chargés.';

  @override
  String get privacySettingsSaved => 'Réglages de confidentialité enregistrés.';

  @override
  String get privacyAdministrationDisabled =>
      'L’administration de la confidentialité n’est pas configurée sur le serveur.';

  @override
  String get retention => 'Conservation';

  @override
  String get keepUntilDeleted => 'Conserver jusqu’à la suppression manuelle';

  @override
  String retentionDays(int days) {
    return '$days jours';
  }

  @override
  String get retentionAutomaticDeletionHelp =>
      'Choisir 7, 30 ou 90 jours autorise le serveur local à supprimer automatiquement les anciennes observations lorsque le nettoyage automatique est activé. L’option de conservation jusqu’à la suppression manuelle n’est jamais supprimée automatiquement.';

  @override
  String get manageBackupsOnDashboard =>
      'Les aperçus de conservation, la suppression confirmée, la sauvegarde, la validation et la restauration sont disponibles dans le tableau de bord NORYA local protégé.';

  @override
  String get proactiveObservations => 'Observations proactives';

  @override
  String get proactiveObservationsHelp =>
      'Lorsque la vidéo en direct est active, NORYA peut annoncer les personnes, les chaises et les véhicules confirmés dans l’image actuelle de la caméra.';

  @override
  String get proactiveObservationsDisclaimer =>
      'Les observations décrivent uniquement les détections dans l’image de la caméra. Elles ne garantissent ni la navigation ni la sécurité et ne remplacent pas une canne, un chien-guide ou une autre aide à la mobilité.';

  @override
  String get proactiveObservationsEnabled => 'Observations proactives activées';

  @override
  String get proactiveObservationsDisabled =>
      'Observations proactives désactivées';

  @override
  String get proactiveObservationsUnavailable =>
      'Les observations proactives sont temporairement indisponibles';

  @override
  String get deviceSecurity => 'Sécurité de l’appareil';

  @override
  String get deviceSecuritySettingsHelp =>
      'Associez cet iPhone à votre serveur NORYA local. L’identifiant de l’appareil est protégé par le trousseau iOS et reste distinct de l’accès administrateur.';

  @override
  String get manageDevicePairing => 'Gérer l’association de l’appareil';

  @override
  String get pairThisDevice => 'Associer cet iPhone';

  @override
  String get devicePairingDescription =>
      'Demandez à l’administrateur NORYA un code temporaire à huit chiffres, puis saisissez-le ci-dessous. Ce code est à usage unique et expire rapidement.';

  @override
  String get devicePairingChecking =>
      'Vérification de l’identifiant sécurisé de cet appareil…';

  @override
  String get deviceNotPaired =>
      'Cet iPhone n’est pas associé. NORYA reste compatible tant que l’authentification de l’appareil est facultative.';

  @override
  String get devicePairingRequired =>
      'Associez cet iPhone à NORYA avant d’accéder aux fonctions protégées.';

  @override
  String get devicePaired =>
      'Cet iPhone est associé à NORYA de manière sécurisée.';

  @override
  String get deviceCredentialExpired =>
      'L’identifiant de cet appareil a expiré. Associez de nouveau l’iPhone avec un nouveau code.';

  @override
  String get deviceCredentialRevoked =>
      'L’identifiant de cet appareil a été révoqué ou n’est plus valide. Associez de nouveau l’iPhone.';

  @override
  String get eightDigitPairingCode => 'Code d’association à huit chiffres';

  @override
  String get pairingCodeHelp =>
      'L’administrateur crée ce code temporaire sur le serveur NORYA local de confiance.';

  @override
  String get deviceName => 'Nom de l’appareil';

  @override
  String get pairDevice => 'Associer l’appareil';

  @override
  String get pairingDevice => 'Association de l’appareil…';

  @override
  String get unpairDevice => 'Dissocier cet iPhone';

  @override
  String get unpairDeviceTitle => 'Dissocier cet iPhone ?';

  @override
  String get unpairDeviceConfirmation =>
      'L’identifiant sera définitivement supprimé du trousseau de cet iPhone. Vos réglages et votre historique de questions resteront inchangés. Un administrateur peut révoquer séparément son enregistrement sur le serveur.';

  @override
  String get pairingCodeInvalid =>
      'Saisissez le code d’association valide à huit chiffres avant son expiration.';

  @override
  String get deviceNameInvalid =>
      'Saisissez un nom d’appareil comprenant entre 1 et 80 caractères.';

  @override
  String get deviceCredentialStorageFailed =>
      'L’identifiant n’a pas pu être consulté de manière sécurisée dans le trousseau iOS.';

  @override
  String get tooManyPairingAttempts =>
      'Trop de tentatives d’association. Patientez, puis demandez un nouveau code si nécessaire.';

  @override
  String get devicePairingUnavailable =>
      'L’association des appareils n’est pas encore disponible sur le serveur.';

  @override
  String get devicePairingFailed =>
      'L’association a échoué. Vérifiez le code, la connexion HTTPS et l’état du serveur.';

  @override
  String deviceCredentialExpires(String date) {
    return 'L’identifiant expire le $date';
  }

  @override
  String pairedDeviceDetails(String name, String date) {
    return 'Appareil associé : $name. L’identifiant expire le $date.';
  }

  @override
  String get devicePairingAdminSeparation =>
      'L’association accorde uniquement l’accès ordinaire à l’application. Elle n’enregistre ni n’accorde jamais l’identifiant administrateur, et les sessions WebRTC actives continuent d’utiliser leurs jetons de session distincts.';

  @override
  String get appearanceAndLanguage => 'Apparence et langue';

  @override
  String get appearanceAndLanguageDescription =>
      'Choisissez la langue de l’application et un mode visuel à contraste renforcé.';

  @override
  String get highContrast => 'Mode contraste élevé';

  @override
  String get highContrastHelp =>
      'Renforce le texte, les contours, les commandes et les indicateurs de focus sans réduire le contenu.';

  @override
  String get connectionSettings => 'Connexion';

  @override
  String get connectionSettingsDescription =>
      'Configurez et testez le serveur NORYA local de confiance.';

  @override
  String get voiceAndObservations => 'Voix et observations';

  @override
  String get voiceAndObservationsDescription =>
      'Contrôlez les observations vocales proactives et consultez leurs limites de sécurité.';

  @override
  String get voiceDiagnostics => 'Diagnostic des voix arabes';

  @override
  String get voiceDiagnosticsDescription =>
      'Affiche les voix arabes installées et la dernière voix sélectionnée par NORYA. Aucun contenu vocal ou personnel n’est enregistré.';

  @override
  String get voiceDiagnosticsUnavailable =>
      'Le diagnostic vocal n’est pas disponible sur cet appareil.';

  @override
  String get selectedSynthesisVoice => 'Dernière voix sélectionnée';

  @override
  String get availableArabicVoices => 'Voix arabes installées';

  @override
  String get voiceNotSelectedYet =>
      'Aucune voix de synthèse n’a encore été sélectionnée.';

  @override
  String get refreshVoiceDiagnostics => 'Actualiser le diagnostic vocal';

  @override
  String get voiceQualityPremium => 'Premium';

  @override
  String get voiceQualityEnhanced => 'Améliorée';

  @override
  String get voiceQualityStandard => 'Standard';

  @override
  String get securityAndPrivacy => 'Sécurité et confidentialité';

  @override
  String get securityAndPrivacyDescription =>
      'Gérez l’association de l’appareil, le consentement, le floutage des visages et la conservation.';

  @override
  String get aboutNorya => 'À propos de NORYA';

  @override
  String get aboutNoryaDescription =>
      'Engagements d’accessibilité et version de l’application.';

  @override
  String get searchHistory => 'Rechercher dans l’historique';

  @override
  String get searchHistoryHint => 'Rechercher dans les questions et réponses';

  @override
  String get allHistory => 'Tout';

  @override
  String get uncertainHistory => 'Incertain';

  @override
  String get historyToday => 'Aujourd’hui';

  @override
  String get historyYesterday => 'Hier';

  @override
  String get historyEarlier => 'Plus ancien';

  @override
  String get noHistoryMatches =>
      'Aucune question enregistrée ne correspond à cette recherche ou à ce filtre.';

  @override
  String get visualAiProvider => 'Fournisseur d’IA visuelle';

  @override
  String get visualAiProviderDescription =>
      'Choisissez où NORYA traite les questions visuelles. Le changement de fournisseur n’interrompt pas la caméra.';

  @override
  String get loadProviderSettings => 'Charger les réglages du fournisseur';

  @override
  String get currentProvider => 'Fournisseur actuel';

  @override
  String get localAiName => 'IA locale — Qwen';

  @override
  String get localAiDescription =>
      'Traitement sur votre Mac. Les images et les questions restent sur votre système NORYA local.';

  @override
  String get cloudAiName => 'IA cloud — OpenAI';

  @override
  String get cloudAiDescription =>
      'Les images sélectionnées et les questions sont envoyées à un service cloud externe après consentement explicite.';

  @override
  String get providerSelected => 'Sélectionné';

  @override
  String get cloudConsentEnabled => 'Consentement cloud activé';

  @override
  String get cloudConsentDisabled => 'Consentement cloud désactivé';

  @override
  String get openAiConfigured => 'OpenAI configuré';

  @override
  String get openAiNotConfigured => 'OpenAI non configuré';

  @override
  String get providerTechnicalDetails => 'Détails techniques et limites';

  @override
  String providerModel(String model) {
    return 'Modèle : $model';
  }

  @override
  String providerImagesPerRequest(int count) {
    return 'Nombre maximal d’images par requête : $count';
  }

  @override
  String providerDailyRequests(int count) {
    return 'Limite quotidienne de requêtes : $count';
  }

  @override
  String providerMonthlyRequests(int count) {
    return 'Limite mensuelle de requêtes : $count';
  }

  @override
  String providerDailySpend(String amount) {
    return 'Plafond de dépenses quotidien : $amount';
  }

  @override
  String providerMonthlySpend(String amount) {
    return 'Plafond de dépenses mensuel : $amount';
  }

  @override
  String get cloudConsentTitle => 'Autoriser le traitement visuel externe ?';

  @override
  String get cloudConsentExplanation =>
      'OpenAI nécessite un traitement externe. Qwen local reste disponible sans traitement cloud.';

  @override
  String get cloudProcessingDisclosureV1 =>
      'Lorsque OpenAI est explicitement sélectionné, NORYA envoie uniquement les éléments visuels sélectionnés, la question, les heures de capture et des métadonnées consultatives limitées à OpenAI pour traitement externe. Les politiques applicables d’OpenAI relatives à la conservation des données de l’API et à la surveillance des abus s’appliquent. Qwen local reste disponible séparément. Le consentement peut être retiré à tout moment et aucun basculement automatique vers le cloud n’est effectué.';

  @override
  String get cloudConsentAcknowledgement =>
      'Je comprends que les images sélectionnées et mes questions seront transmises à OpenAI pour traitement.';

  @override
  String get activateCloudProvider => 'Consentir et activer OpenAI';

  @override
  String get providerSettingsLoaded =>
      'Les réglages du fournisseur d’IA visuelle sont chargés.';

  @override
  String get localProviderActivated =>
      'Qwen local est actif et le consentement cloud est désactivé.';

  @override
  String get cloudProviderActivated =>
      'OpenAI est actif avec un consentement cloud explicite.';

  @override
  String get providerAdministratorRequired =>
      'Saisissez la clé administrateur pour consulter ou modifier le fournisseur d’IA visuelle.';

  @override
  String get providerAuthorizationRejected =>
      'L’autorisation administrateur a été refusée.';

  @override
  String get providerNotConfigured =>
      'OpenAI n’est pas configuré sur ce serveur. Qwen local reste disponible.';

  @override
  String get providerConsentRequired =>
      'OpenAI nécessite un consentement explicite au traitement cloud. Qwen local reste disponible.';

  @override
  String get providerSpendingLimit =>
      'La limite de dépenses ou de requêtes cloud configurée est atteinte. Sélectionnez Qwen local ou réessayez après sa réinitialisation.';

  @override
  String get providerRateLimited =>
      'Le fournisseur cloud limite temporairement les requêtes. Réessayez plus tard ou sélectionnez Qwen local.';

  @override
  String get providerUnavailable =>
      'Le fournisseur sélectionné est indisponible. Aucun basculement silencieux n’a été effectué.';

  @override
  String get providerPrivacyFailure =>
      'La préparation de confidentialité cloud a échoué ; aucune image n’a été envoyée.';

  @override
  String get providerInvalidResponse =>
      'Le fournisseur sélectionné a renvoyé une réponse non valide. Aucun basculement n’a été effectué.';
}
