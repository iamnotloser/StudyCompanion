import os
import unittest
from unittest.mock import patch

from app import check_tracing


class TracingSetupTest(unittest.TestCase):
    def test_disabled_tracing_requires_explicit_opt_in(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(check_tracing, "load_dotenv"):
            self.assertEqual(check_tracing.main(), 1)

    def test_incomplete_settings_fail_before_any_call(self):
        with patch.dict(os.environ, {"APP_MODE": "openai", "LANGSMITH_TRACING": "true"}, clear=True), patch.object(check_tracing, "load_dotenv"):
            self.assertEqual(check_tracing.main(), 1)
