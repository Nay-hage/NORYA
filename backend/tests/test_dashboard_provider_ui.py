import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = PROJECT_ROOT / "backend" / "app" / "templates" / "dashboard.html"
SCRIPT = PROJECT_ROOT / "backend" / "app" / "static" / "dashboard.js"
TRANSLATIONS = (
    PROJECT_ROOT / "backend" / "app" / "static" / "dashboard-i18n.js"
)


class DashboardProviderInterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = TEMPLATE.read_text(encoding="utf-8")
        cls.script = SCRIPT.read_text(encoding="utf-8")
        cls.translations = TRANSLATIONS.read_text(encoding="utf-8")

    def test_provider_controls_are_protected_and_never_request_an_api_key(self):
        self.assertIn('id="provider-panel"', self.template)
        self.assertIn('id="select-local-provider"', self.template)
        self.assertIn('id="select-cloud-provider"', self.template)
        self.assertIn('id="provider-consent-dialog"', self.template)
        self.assertIn('id="provider-cloud-consent" type="checkbox"', self.template)
        self.assertIn('id="provider-consent-confirm" type="button" disabled', self.template)
        self.assertNotIn("OPENAI_API_KEY", self.template)
        self.assertNotIn('name="api_key"', self.template)
        self.assertIn('requestJson("/api/v1/vision-provider")', self.script)
        self.assertIn('privacyState.unlocked && authenticationState.administrator', self.script)

    def test_consent_withdrawal_is_atomic_and_cloud_activation_is_explicit(self):
        self.assertIn('updateVisionProvider("ollama", false)', self.script)
        self.assertIn('updateVisionProvider("openai", true)', self.script)
        self.assertIn(
            'byId("provider-cloud-consent").checked !== true',
            self.script,
        )
        self.assertIn(
            'cloud_vision_consent: cloudConsent',
            self.script,
        )
        self.assertNotIn('updateVisionProvider("openai", false)', self.script)

    def test_provider_interface_preserves_viewport_and_localizes_rtl_content(self):
        self.assertIn("window.NoryaViewport.preserve", self.script)
        self.assertIn('{ keepVisible: byId("live-monitor") }', self.script)
        for text in (
            "Visual AI Provider",
            "Local AI — Qwen",
            "Cloud AI — OpenAI",
            "Allow external visual processing?",
            "Consent and activate OpenAI",
        ):
            self.assertGreaterEqual(self.translations.count(f'"{text}"'), 2)
        self.assertIn(
            'document.documentElement.dir = current.locale === "ar" ? "rtl" : "ltr"',
            self.translations,
        )

    def test_server_disclosure_is_localized_only_through_exact_source_lookup(self):
        disclosure = (
            "When OpenAI is explicitly selected, NORYA sends only the selected "
            "visual evidence, the question, capture times, and bounded advisory "
            "metadata to OpenAI for external processing. OpenAI's applicable API "
            "retention and abuse-monitoring policies apply. Local Qwen remains "
            "available separately. Consent can be withdrawn at any time and no "
            "cloud fallback is automatic."
        )
        self.assertIn(
            'textContent = t(settings.cloud_processing_disclosure)',
            self.script,
        )
        self.assertEqual(self.translations.count(f'"{disclosure}"'), 2)
        self.assertIn("Lorsque OpenAI est explicitement sélectionné", self.translations)
        self.assertIn("عند اختيار OpenAI صراحةً", self.translations)


if __name__ == "__main__":
    unittest.main()
