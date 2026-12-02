// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for Arabic (`ar`).
class AppLocalizationsAr extends AppLocalizations {
  AppLocalizationsAr([String locale = 'ar']) : super(locale);

  @override
  String get appTitle => 'NORYA';

  @override
  String get appSubtitle => 'مساعدك البصري المصمم للتفاعل الصوتي';

  @override
  String get home => 'الرئيسية';

  @override
  String get liveCamera => 'الكاميرا المباشرة';

  @override
  String get askAi => 'اسأل NORYA';

  @override
  String get history => 'السجل';

  @override
  String get settings => 'الإعدادات';

  @override
  String get homeHeadline => 'تعرّف على NORYA';

  @override
  String get homeDescription =>
      'تساعدك NORYA على فهم ما يحيط بك من خلال الذكريات البصرية المحفوظة والكاميرا المباشرة.';

  @override
  String get quickActions => 'إجراءات سريعة';

  @override
  String get askAboutMemories => 'اسأل عن الصور المحفوظة';

  @override
  String get askAboutMemoriesDescription =>
      'اطرح سؤالًا بالإنجليزية أو الفرنسية أو العربية.';

  @override
  String get openLiveCamera => 'فتح الكاميرا المباشرة';

  @override
  String get openLiveCameraDescription => 'راجع عناصر التحكم وحالة الاتصال.';

  @override
  String get open => 'فتح';

  @override
  String get connectionStatus => 'الاتصال بالخادم';

  @override
  String get backendConfigured => 'تم إعداد عنوان الخادم';

  @override
  String get backendNotConfigured => 'لم يتم إعداد عنوان الخادم';

  @override
  String get configureInSettings =>
      'أدخل عنوان FastAPI في الإعدادات قبل طرح سؤال.';

  @override
  String get recentActivity => 'النشاط الأخير';

  @override
  String get noRecentActivity => 'لم تُطرح أي أسئلة بعد.';

  @override
  String historyItems(int count) {
    return 'عدد الأسئلة المحفوظة: $count';
  }

  @override
  String get liveCameraTitle => 'الكاميرا المباشرة';

  @override
  String get cameraPlaceholder => 'معاينة الكاميرا';

  @override
  String get cameraNotConnected => 'الكاميرا غير متصلة';

  @override
  String get streamingNotConnectedExplanation =>
      'الكاميرا متوقفة. شغّلها لبث الفيديو إلى الخادم الذي تم إعداده.';

  @override
  String get startCamera => 'تشغيل الكاميرا';

  @override
  String get stopCamera => 'إيقاف الكاميرا';

  @override
  String get cameraStarting => 'جارٍ تشغيل الكاميرا…';

  @override
  String get cameraConnecting => 'جارٍ الاتصال بالخادم…';

  @override
  String get cameraTransportConnected =>
      'تم الاتصال بالخادم. جارٍ انتظار فيديو الكاميرا…';

  @override
  String get cameraReconnecting => 'انقطع الاتصال المباشر. جارٍ إعادة الاتصال…';

  @override
  String get cameraFallingBack =>
      'لم يبدأ ترميز 1080p. جارٍ إجراء محاولة واحدة بدقة 720p…';

  @override
  String get cameraStreaming => 'الكاميرا متصلة والبث جارٍ.';

  @override
  String get cameraStopping => 'جارٍ إيقاف الكاميرا…';

  @override
  String get cameraPermissionDenied =>
      'تم رفض الوصول إلى الكاميرا. اسمح به من إعدادات iPhone ثم حاول مجددًا.';

  @override
  String get cameraUnavailableMessage =>
      'الكاميرا غير متاحة. تحقق من أن تطبيقًا آخر لا يستخدمها ثم حاول مجددًا.';

  @override
  String get cameraConnectionFailed =>
      'انتهت جلسة الكاميرا المباشرة بشكل غير متوقع. شغّل الكاميرا مجددًا، وإذا تكرر ذلك فراجع تشخيصات الاتصال.';

  @override
  String get cameraRecoveryFailed =>
      'تعذرت إعادة اتصال الكاميرا المباشرة خلال 10 ثوانٍ. تحقق من شبكة Wi-Fi ثم شغّل الكاميرا مجددًا.';

  @override
  String get cameraTerminalReconnectFailed =>
      'انتهت جلسة الكاميرا ولم تنجح محاولة إعادة الاتصال التلقائية الوحيدة. شغّل الكاميرا مجددًا.';

  @override
  String get cameraMediaNotFlowing =>
      'تم الاتصال بالخادم، لكن فيديو الكاميرا لم يبدأ بدقة 1080p أو 720p. أوقف الكاميرا ثم حاول مجددًا.';

  @override
  String get askAiTitle => 'اسأل NORYA';

  @override
  String get askDescription =>
      'اسأل عن الصور الملتقطة سابقًا. تعتمد الإجابات على البحث الدلالي والأدلة البصرية.';

  @override
  String get questionLabel => 'سؤالك';

  @override
  String get questionHint => 'مثال: أين رأيت هاتفي آخر مرة؟';

  @override
  String get english => 'الإنجليزية';

  @override
  String get french => 'الفرنسية';

  @override
  String get arabic => 'العربية';

  @override
  String get askButton => 'اسأل NORYA';

  @override
  String get askingStatus => 'جارٍ البحث عن أدلة بصرية وتحضير الإجابة…';

  @override
  String get answer => 'الإجابة';

  @override
  String get uncertainAnswer => 'قد تكون الأدلة المتاحة غير مكتملة.';

  @override
  String get evidence => 'الأدلة';

  @override
  String frameEvidence(int frameId, String similarity) {
    return 'الإطار $frameId · التشابه $similarity';
  }

  @override
  String get noEvidence => 'لم يتم إرجاع أي إطارات داعمة.';

  @override
  String get askEmpty => 'أدخل سؤالًا قبل سؤال الذكاء الاصطناعي.';

  @override
  String get invalidBackendUrl =>
      'أدخل عنوانًا كاملًا يبدأ بـ http:// أو https://.';

  @override
  String get connectionFailed =>
      'تعذر الوصول إلى الخادم. تحقق من العنوان واتصال الشبكة.';

  @override
  String get dnsResolutionFailed =>
      'تعذر العثور على اسم الخادم. تأكد من اتصال iPhone وMac بالشبكة المحلية نفسها.';

  @override
  String get networkRoutingFailed =>
      'تعذر الوصول إلى الخادم عبر الشبكة الحالية. تحقق من Wi-Fi وإذن الشبكة المحلية.';

  @override
  String get tlsValidationFailed =>
      'تعذر التحقق من شهادة HTTPS للخادم. تأكد من تثبيت سلطة NORYA المحلية والوثوق بها بالكامل.';

  @override
  String connectionDiagnosticCode(String code) {
    return 'رمز التشخيص: $code';
  }

  @override
  String get invalidResponse => 'أرسل الخادم استجابة غير متوقعة.';

  @override
  String get serviceUnavailable => 'خدمة الذكاء الاصطناعي غير متاحة حاليًا.';

  @override
  String get requestTimedOut => 'انتهت مهلة الطلب. حاول مرة أخرى.';

  @override
  String get requestFailed => 'فشل الطلب. حاول مرة أخرى.';

  @override
  String get historyTitle => 'سجل الأسئلة';

  @override
  String get historyEmpty => 'السجل فارغ';

  @override
  String get historyEmptyDescription =>
      'ستُحفظ الأسئلة والإجابات الناجحة على هذا الجهاز.';

  @override
  String get clearHistory => 'مسح السجل';

  @override
  String get clearHistoryConfirmTitle => 'هل تريد مسح السجل بالكامل؟';

  @override
  String get clearHistoryConfirmBody =>
      'سيؤدي ذلك إلى إزالة الأسئلة والإجابات المحفوظة من هذا الجهاز.';

  @override
  String get cancel => 'إلغاء';

  @override
  String get clear => 'مسح';

  @override
  String get uncertain => 'غير مؤكد';

  @override
  String get settingsTitle => 'الإعدادات';

  @override
  String get language => 'لغة التطبيق';

  @override
  String get backendAddress => 'عنوان خادم FastAPI';

  @override
  String get backendAddressHint => 'مثال: http://192.168.1.20:8000';

  @override
  String get backendAddressHelp =>
      'استخدم عنوان الشبكة المحلية لجهاز Mac عند التجربة على iPhone. لا تستخدم localhost على الهاتف.';

  @override
  String get saveSettings => 'حفظ الإعدادات';

  @override
  String get settingsSaved => 'تم حفظ الإعدادات.';

  @override
  String get testConnection => 'اختبار الاتصال';

  @override
  String get testingConnection => 'جارٍ اختبار الاتصال بالخادم…';

  @override
  String get connected => 'تم الاتصال بـ NORYA.';

  @override
  String applicationVersion(String version, String buildNumber) {
    return 'إصدار NORYA ‏$version (البنية $buildNumber)';
  }

  @override
  String get accessibility => 'إمكانية الوصول';

  @override
  String get accessibilityDescription =>
      'تستخدم الواجهة أزرارًا كبيرة وتسميات واضحة وتباينًا عاليًا ونصًا قابلًا للتكبير ودعمًا لقارئ الشاشة.';

  @override
  String get liveCameraPrivacy =>
      'يُرسل الفيديو من دون صوت. يعالج الخادم إطارًا واحدًا في الثانية كحد أقصى.';

  @override
  String get liveQuestionTitle => 'اسأل عن المشهد الحالي';

  @override
  String get liveQuestionDescription =>
      'اطرح سؤالًا يعتمد فقط على صورة حديثة من جلسة الكاميرا النشطة هذه.';

  @override
  String get liveQuestionHint => 'مثال: إلى ماذا أنظر الآن؟';

  @override
  String get askLiveButton => 'اسأل عن هذا المشهد';

  @override
  String get liveAskingStatus => 'جارٍ فحص صورة الكاميرا الحالية…';

  @override
  String get liveCameraNotReady =>
      'لا تتوفر بعد صورة حديثة وواضحة. ثبّت الكاميرا وحاول مجددًا.';

  @override
  String get liveSessionEnded =>
      'انتهت جلسة الكاميرا المباشرة. شغّل الكاميرا وحاول مجددًا.';

  @override
  String get liveQuestionRecoveryFailed =>
      'تعذر إكمال السؤال لأن الكاميرا لم تعد إلى الاتصال في الوقت المحدد.';

  @override
  String get liveQuestionStatusUncertain =>
      'انقطع اتصال الكاميرا أثناء معالجة السؤال. لم يُعَد السؤال تلقائيًا لتجنب إجابة مكررة.';

  @override
  String liveEvidenceCapturedAt(String timestamp) {
    return 'تم التقاط دليل الكاميرا في $timestamp';
  }

  @override
  String liveEvidenceFrame(int frameId) {
    return 'الإطار المحفوظ $frameId';
  }

  @override
  String get processing => 'جارٍ المعالجة';

  @override
  String get notConnected => 'غير متصل';

  @override
  String get askByVoice => 'اسأل NORYA بصوتك';

  @override
  String get askByVoiceHint =>
      'يبدأ الاستماع ويرسل سؤالك تلقائيًا عند انتهاء الكلام.';

  @override
  String get cancelVoiceQuestion => 'إلغاء السؤال الصوتي';

  @override
  String get cancelVoiceQuestionHint =>
      'يوقف الاستماع ويُبقي النص الحالي قابلًا للتعديل.';

  @override
  String get askAnotherVoiceQuestion => 'اطرح سؤالًا صوتيًا آخر';

  @override
  String get askAnotherVoiceQuestionHint =>
      'يوقف الإجابة الحالية ويبدأ الاستماع إلى سؤال جديد.';

  @override
  String get stopSpeaking => 'إيقاف الإجابة الصوتية';

  @override
  String get voiceListening => 'NORYA تستمع الآن. تكلّم بسؤالك.';

  @override
  String get voiceProcessing => 'تعالج NORYA سؤالك الصوتي.';

  @override
  String get voiceSpeaking => 'تقرأ NORYA الإجابة بصوت عالٍ.';

  @override
  String get microphonePermissionDenied =>
      'تم رفض الوصول إلى الميكروفون. اسمح به من إعدادات iPhone ثم حاول مجددًا.';

  @override
  String get speechRecognitionPermissionDenied =>
      'تم رفض الوصول إلى التعرّف على الكلام أو تقييده. اسمح به من إعدادات iPhone ثم حاول مجددًا.';

  @override
  String get speechLanguageUnavailable =>
      'التعرّف على الكلام غير متاح باللغة المحددة على هذا iPhone.';

  @override
  String get speechVoiceUnavailable =>
      'لا يوجد صوت مثبت للغة المحددة على هذا iPhone.';

  @override
  String get speechNetworkUnavailable =>
      'التعرّف على الكلام غير متاح. تحقق من اتصال الإنترنت ثم حاول مجددًا.';

  @override
  String get speechNotRecognized =>
      'لم يتم التعرّف على أي كلام. اضغط على الميكروفون وحاول مجددًا.';

  @override
  String get speechIncomplete =>
      'لم تنتهِ العبارة بشكل موثوق. راجع النص واستخدم زر السؤال اليدوي.';

  @override
  String get speechBusy =>
      'التعرّف على الكلام مشغول. انتظر قليلًا ثم حاول مجددًا.';

  @override
  String get speechPlaybackFailed => 'تعذر تشغيل الإجابة الصوتية.';

  @override
  String get voiceSubmissionFailed =>
      'تعذر الحصول على إجابة للسؤال الصوتي. راجع الخطأ الظاهر وحاول مجددًا.';

  @override
  String get voiceInteractionFailed => 'فشل التفاعل الصوتي. حاول مجددًا.';

  @override
  String get handsFreeNavigation => 'دون لمس';

  @override
  String get handsFreeAssistantTitle => 'المساعد دون لمس';

  @override
  String get handsFreeAssistantDescription =>
      'اختر الذاكرة البصرية المحفوظة أو الكاميرا المباشرة، ثم ابدأ محادثة صوتية كاملة مع NORYA.';

  @override
  String get handsFreeMemoryMode => 'الذاكرة';

  @override
  String get handsFreeLiveMode => 'مباشر';

  @override
  String get handsFreeMemoryDescription =>
      'تستخدم الأسئلة الصور المحفوظة والبحث التاريخي الحالي.';

  @override
  String get handsFreeLiveDescription =>
      'يشغّل الكاميرا ويجيب اعتمادًا على الجلسة المباشرة النشطة فقط.';

  @override
  String get startHandsFree => 'تشغيل المساعد دون لمس';

  @override
  String get stopHandsFree => 'إيقاف المساعد دون لمس';

  @override
  String get startHandsFreeHint =>
      'يبدأ الاستماع إلى عبارة التنبيه في الوضع المحدد.';

  @override
  String get stopHandsFreeHint =>
      'يوقف الاستماع ويحرر الميكروفون والكاميرا المباشرة.';

  @override
  String get handsFreeWakeGuidance =>
      'قل مرحبًا أو NORYA أو Hey NORYA أو Nora أو Nuria';

  @override
  String get handsFreeVoiceCommandsHelp =>
      'يمكنك طرح سؤال بصري أو قول أوامر مثل شغّل الكاميرا، افتح الذاكرة، انتقل للوضع المباشر، أو أوقف الاستماع.';

  @override
  String get automaticHandsFreeListening => 'تشغيل وضع دون لمس تلقائيًا';

  @override
  String get automaticHandsFreeListeningHelp =>
      'عند تفعيل هذا الخيار، يبدأ الاستماع لعبارة التنبيه عند فتح شاشة الاستخدام دون لمس. يتوقف عند مغادرة الشاشة أو انتقال NORYA إلى الخلفية.';

  @override
  String get microphoneActive => 'الميكروفون نشط ويستمع';

  @override
  String get microphoneInactive => 'الميكروفون غير نشط';

  @override
  String get handsFreeTransitioning => 'جارٍ تجهيز المساعد دون لمس…';

  @override
  String get handsFreePreparingAnswer => 'NORYA تحضّر الإجابة…';

  @override
  String get handsFreeConversationTranscript => 'نص المحادثة';

  @override
  String get recognizedQuestion => 'السؤال الذي تم التعرّف عليه';

  @override
  String get noRecognizedQuestion => 'لم يتم التعرّف على سؤال بعد.';

  @override
  String get noHandsFreeAnswer => 'لا توجد إجابة بعد.';

  @override
  String get handsFreeMode => 'وضع الاستخدام دون لمس';

  @override
  String get handsFreeModeDescription =>
      'يستمع إلى عبارة تنبيه قصيرة عندما يكون تطبيق NORYA مفتوحًا. لا يُرسل صوت التنبيه إلى الخادم.';

  @override
  String get handsFreeDisabled => 'وضع الاستخدام دون لمس متوقف.';

  @override
  String get handsFreeStandby =>
      'وضع الاستخدام دون لمس في حالة انتظار حتى يصبح الميكروفون متاحًا.';

  @override
  String get handsFreeListening =>
      'وضع الاستخدام دون لمس يستمع إلى عبارة التنبيه.';

  @override
  String get handsFreeAcknowledging =>
      'تم التعرّف على عبارة التنبيه. تردّ NORYA الآن.';

  @override
  String get handsFreeConversation =>
      'وضع الاستخدام دون لمس يستمع إلى سؤالك أو يجهّز الإجابة.';

  @override
  String get handsFreeError =>
      'توقف وضع الاستخدام دون لمس بسبب خطأ في التعرّف على الكلام. أوقفه وشغّله للمحاولة مجددًا.';

  @override
  String wakePhraseRecognized(String phrase) {
    return 'عبارة التنبيه التي تم التعرّف عليها: $phrase';
  }

  @override
  String get privacyAndData => 'الخصوصية والبيانات';

  @override
  String get privacyExplanation =>
      'تستخدم NORYA الكاميرا والميكروفون للمساعدة. بعد موافقتك، تُحفظ الصور المقبولة والتوقيتات والأشياء المكتشفة ونص OCR والتضمينات الدلالية على خادم NORYA المحلي لاستخدام الذاكرة البصرية والأسئلة السابقة.';

  @override
  String get visualMemoryConsent => 'حفظ الذاكرة البصرية بشكل دائم';

  @override
  String get visualMemoryConsentHelp =>
      'إيقاف هذا الخيار يمنع حفظ المشاهد الجديدة. لا يحذف السجل الموجود، وتبقى المساعدة المباشرة متاحة.';

  @override
  String get faceBlurring => 'تمويه الوجوه في الصور الجديدة المحفوظة';

  @override
  String get faceBlurringHelp =>
      'هذه حماية بأفضل جهد ممكن؛ قد لا تُكتشف بعض الوجوه. ينطبق ذلك فقط على الصور الجديدة المحفوظة، ولا تتغير الصور والنسخ الاحتياطية الموجودة. يبقى الفيديو المباشر ودليل الذكاء الاصطناعي المباشر بصورته الأصلية. لا يضمن تمويه الوجوه إخفاء الهوية.';

  @override
  String get privacyAccessKey => 'مفتاح الوصول إلى الخصوصية';

  @override
  String get privacyAccessKeyHelp =>
      'أدخل مفتاح مسؤول الخادم لتغيير إعدادات الخصوصية. لا تحفظ NORYA هذا المفتاح على الهاتف.';

  @override
  String get loadPrivacySettings => 'تحميل إعدادات الخصوصية';

  @override
  String get savePrivacySettings => 'حفظ إعدادات الخصوصية';

  @override
  String get privacySettingsLoaded => 'تم تحميل إعدادات الخصوصية.';

  @override
  String get privacySettingsSaved => 'تم حفظ إعدادات الخصوصية.';

  @override
  String get privacyAdministrationDisabled =>
      'إدارة الخصوصية غير مفعّلة على الخادم.';

  @override
  String get retention => 'مدة الاحتفاظ';

  @override
  String get keepUntilDeleted => 'الاحتفاظ حتى الحذف اليدوي';

  @override
  String retentionDays(int days) {
    return '$days أيام';
  }

  @override
  String get retentionAutomaticDeletionHelp =>
      'اختيار 7 أو 30 أو 90 يومًا يسمح للخادم المحلي بحذف مشاهد الذاكرة البصرية الأقدم تلقائيًا عند تفعيل التنظيف التلقائي. خيار الاحتفاظ حتى الحذف اليدوي لا يُحذف تلقائيًا أبدًا.';

  @override
  String get manageBackupsOnDashboard =>
      'تتوفر معاينة الاحتفاظ والحذف المؤكد والنسخ الاحتياطي والتحقق والاستعادة في لوحة NORYA المحلية المحمية.';

  @override
  String get proactiveObservations => 'الملاحظات الاستباقية';

  @override
  String get proactiveObservationsHelp =>
      'عند تشغيل الفيديو المباشر، تستطيع NORYA الإعلان عن الأشخاص والكراسي والمركبات المؤكدة في مجال الكاميرا الحالي.';

  @override
  String get proactiveObservationsDisclaimer =>
      'تصف الملاحظات ما اكتشفته الكاميرا فقط. وهي ليست ضمانًا للملاحة أو السلامة ولا تحل محل العصا أو كلب الإرشاد أو أي وسيلة مساعدة على التنقل.';

  @override
  String get proactiveObservationsEnabled => 'الملاحظات الاستباقية مفعّلة';

  @override
  String get proactiveObservationsDisabled => 'الملاحظات الاستباقية متوقفة';

  @override
  String get proactiveObservationsUnavailable =>
      'الملاحظات الاستباقية غير متاحة مؤقتًا';

  @override
  String get deviceSecurity => 'أمان الجهاز';

  @override
  String get deviceSecuritySettingsHelp =>
      'اربط هذا الـ iPhone بخادم NORYA المحلي. تُحمى بيانات اعتماد الجهاز داخل سلسلة مفاتيح iOS وتبقى منفصلة عن صلاحيات المسؤول.';

  @override
  String get manageDevicePairing => 'إدارة ربط الجهاز';

  @override
  String get pairThisDevice => 'ربط هذا الـ iPhone';

  @override
  String get devicePairingDescription =>
      'اطلب من مسؤول NORYA رمز ربط مؤقتًا من ثمانية أرقام، ثم أدخله أدناه. يُستخدم الرمز مرة واحدة وتنتهي صلاحيته بسرعة.';

  @override
  String get devicePairingChecking =>
      'جارٍ التحقق من بيانات اعتماد الجهاز الآمنة…';

  @override
  String get deviceNotPaired =>
      'هذا الـ iPhone غير مربوط. تبقى NORYA متوافقة ما دامت مصادقة الجهاز اختيارية.';

  @override
  String get devicePairingRequired =>
      'اربط هذا الـ iPhone بـ NORYA قبل الوصول إلى الميزات المحمية.';

  @override
  String get devicePaired => 'تم ربط هذا الـ iPhone بـ NORYA بأمان.';

  @override
  String get deviceCredentialExpired =>
      'انتهت صلاحية بيانات اعتماد هذا الجهاز. أعد ربط الـ iPhone باستخدام رمز جديد.';

  @override
  String get deviceCredentialRevoked =>
      'تم إلغاء بيانات اعتماد هذا الجهاز أو لم تعد صالحة. أعد ربط الـ iPhone.';

  @override
  String get eightDigitPairingCode => 'رمز ربط من ثمانية أرقام';

  @override
  String get pairingCodeHelp =>
      'ينشئ المسؤول هذا الرمز المؤقت على خادم NORYA المحلي الموثوق.';

  @override
  String get deviceName => 'اسم الجهاز';

  @override
  String get pairDevice => 'ربط الجهاز';

  @override
  String get pairingDevice => 'جارٍ ربط الجهاز…';

  @override
  String get unpairDevice => 'إلغاء ربط هذا الـ iPhone';

  @override
  String get unpairDeviceTitle => 'هل تريد إلغاء ربط هذا الـ iPhone؟';

  @override
  String get unpairDeviceConfirmation =>
      'ستُحذف بيانات الاعتماد نهائيًا من سلسلة مفاتيح هذا الـ iPhone. ستبقى إعداداتك وسجل أسئلتك من دون تغيير. يمكن للمسؤول إلغاء سجلها على الخادم بشكل منفصل.';

  @override
  String get pairingCodeInvalid =>
      'أدخل رمز الربط الصحيح المكوّن من ثمانية أرقام قبل انتهاء صلاحيته.';

  @override
  String get deviceNameInvalid =>
      'أدخل اسمًا للجهاز يتراوح طوله بين حرف واحد و80 حرفًا.';

  @override
  String get deviceCredentialStorageFailed =>
      'تعذر الوصول إلى بيانات الاعتماد بأمان في سلسلة مفاتيح iOS.';

  @override
  String get tooManyPairingAttempts =>
      'تم إجراء محاولات ربط كثيرة. انتظر قليلًا واطلب رمزًا جديدًا عند الحاجة.';

  @override
  String get devicePairingUnavailable => 'ربط الأجهزة غير متاح على الخادم بعد.';

  @override
  String get devicePairingFailed =>
      'فشل ربط الجهاز. تحقق من الرمز واتصال HTTPS وحالة الخادم.';

  @override
  String deviceCredentialExpires(String date) {
    return 'تنتهي صلاحية بيانات الاعتماد في $date';
  }

  @override
  String pairedDeviceDetails(String name, String date) {
    return 'الجهاز المربوط: $name. تنتهي صلاحية بيانات الاعتماد في $date.';
  }

  @override
  String get devicePairingAdminSeparation =>
      'يمنح الربط صلاحية الاستخدام العادي للتطبيق فقط. لا تُحفظ بيانات اعتماد المسؤول ولا تُمنح للجهاز، وتواصل جلسات WebRTC النشطة استخدام رموز الجلسات المنفصلة الخاصة بها.';

  @override
  String get appearanceAndLanguage => 'المظهر واللغة';

  @override
  String get appearanceAndLanguageDescription =>
      'اختر لغة التطبيق ووضعًا مرئيًا بتباين أقوى.';

  @override
  String get highContrast => 'وضع التباين العالي';

  @override
  String get highContrastHelp =>
      'يعزّز وضوح النصوص والحدود وعناصر التحكم ومؤشرات التركيز من دون تقليل المحتوى.';

  @override
  String get connectionSettings => 'الاتصال';

  @override
  String get connectionSettingsDescription =>
      'اضبط خادم NORYA المحلي الموثوق واختبره.';

  @override
  String get voiceAndObservations => 'الصوت والملاحظات';

  @override
  String get voiceAndObservationsDescription =>
      'تحكّم في الملاحظات الاستباقية المنطوقة وراجع حدود السلامة الخاصة بها.';

  @override
  String get voiceDiagnostics => 'تشخيص الأصوات العربية';

  @override
  String get voiceDiagnosticsDescription =>
      'يعرض الأصوات العربية المثبتة وآخر صوت اختارته NORYA. لا يتم تسجيل الكلام أو أي محتوى شخصي.';

  @override
  String get voiceDiagnosticsUnavailable =>
      'تشخيص الأصوات غير متاح على هذا الجهاز.';

  @override
  String get selectedSynthesisVoice => 'آخر صوت تم اختياره';

  @override
  String get availableArabicVoices => 'الأصوات العربية المثبتة';

  @override
  String get voiceNotSelectedYet => 'لم يتم اختيار صوت للنطق بعد.';

  @override
  String get refreshVoiceDiagnostics => 'تحديث تشخيص الأصوات';

  @override
  String get voiceQualityPremium => 'مميّز';

  @override
  String get voiceQualityEnhanced => 'محسّن';

  @override
  String get voiceQualityStandard => 'أساسي';

  @override
  String get securityAndPrivacy => 'الأمان والخصوصية';

  @override
  String get securityAndPrivacyDescription =>
      'أدِر ربط الجهاز والموافقة وطمس الوجوه والاحتفاظ بالبيانات.';

  @override
  String get aboutNorya => 'حول NORYA';

  @override
  String get aboutNoryaDescription => 'التزامات إمكانية الوصول وإصدار التطبيق.';

  @override
  String get searchHistory => 'البحث في السجل';

  @override
  String get searchHistoryHint => 'ابحث في الأسئلة والإجابات';

  @override
  String get allHistory => 'الكل';

  @override
  String get uncertainHistory => 'غير مؤكدة';

  @override
  String get historyToday => 'اليوم';

  @override
  String get historyYesterday => 'أمس';

  @override
  String get historyEarlier => 'أقدم';

  @override
  String get noHistoryMatches =>
      'لا توجد أسئلة محفوظة تطابق هذا البحث أو عامل التصفية.';

  @override
  String get visualAiProvider => 'مزوّد الذكاء الاصطناعي البصري';

  @override
  String get visualAiProviderDescription =>
      'اختر مكان معالجة NORYA للأسئلة البصرية. لا يؤدي تغيير المزوّد إلى إيقاف الكاميرا.';

  @override
  String get loadProviderSettings => 'تحميل إعدادات المزوّد';

  @override
  String get currentProvider => 'المزوّد الحالي';

  @override
  String get localAiName => 'ذكاء اصطناعي محلي — Qwen';

  @override
  String get localAiDescription =>
      'تتم المعالجة على جهاز Mac. تبقى الصور والأسئلة ضمن نظام NORYA المحلي.';

  @override
  String get cloudAiName => 'ذكاء اصطناعي سحابي — OpenAI';

  @override
  String get cloudAiDescription =>
      'تُرسل الصور المحددة والأسئلة إلى خدمة سحابية خارجية بعد موافقة صريحة.';

  @override
  String get providerSelected => 'محدد';

  @override
  String get cloudConsentEnabled => 'الموافقة السحابية مفعّلة';

  @override
  String get cloudConsentDisabled => 'الموافقة السحابية معطّلة';

  @override
  String get openAiConfigured => 'تم إعداد OpenAI';

  @override
  String get openAiNotConfigured => 'لم يتم إعداد OpenAI';

  @override
  String get providerTechnicalDetails => 'التفاصيل التقنية والحدود';

  @override
  String providerModel(String model) {
    return 'النموذج: $model';
  }

  @override
  String providerImagesPerRequest(int count) {
    return 'الحد الأقصى للصور في الطلب: $count';
  }

  @override
  String providerDailyRequests(int count) {
    return 'حد الطلبات اليومي: $count';
  }

  @override
  String providerMonthlyRequests(int count) {
    return 'حد الطلبات الشهري: $count';
  }

  @override
  String providerDailySpend(String amount) {
    return 'حد الإنفاق اليومي: $amount';
  }

  @override
  String providerMonthlySpend(String amount) {
    return 'حد الإنفاق الشهري: $amount';
  }

  @override
  String get cloudConsentTitle => 'هل تسمح بالمعالجة البصرية الخارجية؟';

  @override
  String get cloudConsentExplanation =>
      'يتطلب OpenAI معالجة خارجية. يبقى Qwen المحلي متاحًا من دون معالجة سحابية.';

  @override
  String get cloudProcessingDisclosureV1 =>
      'عند اختيار OpenAI صراحةً، ترسل NORYA إلى OpenAI للمعالجة الخارجية فقط الأدلة البصرية المحددة، والسؤال، وأوقات الالتقاط، وبيانات وصفية إرشادية محدودة. وتُطبَّق سياسات OpenAI السارية للاحتفاظ ببيانات واجهة API ومراقبة إساءة الاستخدام. يبقى Qwen المحلي متاحًا بشكل منفصل. يمكن سحب الموافقة في أي وقت، ولا يحدث أي تبديل تلقائي إلى السحابة.';

  @override
  String get cloudConsentAcknowledgement =>
      'أفهم أن الصور المحددة وأسئلتي ستُرسل إلى OpenAI لمعالجتها.';

  @override
  String get activateCloudProvider => 'الموافقة وتفعيل OpenAI';

  @override
  String get providerSettingsLoaded =>
      'تم تحميل إعدادات مزوّد الذكاء الاصطناعي البصري.';

  @override
  String get localProviderActivated =>
      'Qwen المحلي مفعّل والموافقة السحابية معطّلة.';

  @override
  String get cloudProviderActivated => 'OpenAI مفعّل مع موافقة سحابية صريحة.';

  @override
  String get providerAdministratorRequired =>
      'أدخل مفتاح المسؤول لعرض مزوّد الذكاء الاصطناعي البصري أو تغييره.';

  @override
  String get providerAuthorizationRejected => 'رُفض تفويض المسؤول.';

  @override
  String get providerNotConfigured =>
      'لم يتم إعداد OpenAI على هذا الخادم. يبقى Qwen المحلي متاحًا.';

  @override
  String get providerConsentRequired =>
      'يتطلب OpenAI موافقة صريحة على المعالجة السحابية. يبقى Qwen المحلي متاحًا.';

  @override
  String get providerSpendingLimit =>
      'تم بلوغ حد الإنفاق أو الطلبات السحابية. اختر Qwen المحلي أو حاول بعد إعادة تعيين الحد.';

  @override
  String get providerRateLimited =>
      'يفرض المزوّد السحابي حدًا مؤقتًا على الطلبات. حاول لاحقًا أو اختر Qwen المحلي.';

  @override
  String get providerUnavailable =>
      'المزوّد المحدد غير متاح. لم يحدث أي تبديل صامت.';

  @override
  String get providerPrivacyFailure =>
      'فشل إعداد الخصوصية السحابي، لذلك لم تُرسل أي صورة.';

  @override
  String get providerInvalidResponse =>
      'أعاد المزوّد المحدد استجابة غير صالحة. لم يحدث أي تبديل.';
}
