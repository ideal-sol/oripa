import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[3]


class AccountClosureContractTest(unittest.TestCase):
    def test_closure_is_authenticated_sms_gated_and_mutations_require_csrf(self):
        doc = json.loads((ROOT / 'openapi/bundled/public.openapi.json').read_text())
        for path, method in [('/me/account-closure', 'get'), ('/me/account-closure', 'post'), ('/me/account-closure/email-code', 'post')]:
            operation = doc['paths'][path][method]
            self.assertEqual(operation['security'], [{'userSession': []}])
            self.assertEqual(operation['x-sms-verification'], 'required')
            self.assertEqual(operation['x-cache-policy'], 'private-no-store')
            if method == 'post':
                self.assertIn('419', operation['responses'])
        request = doc['components']['schemas']['AccountClosureRequest']
        self.assertFalse(request['additionalProperties'])
        self.assertEqual(len(request['oneOf']), 2)
        self.assertTrue(request['properties']['password']['writeOnly'])
        self.assertTrue(request['properties']['email_code']['writeOnly'])
        preview = doc['components']['schemas']['AccountClosurePreviewResponse']['properties']['data']
        self.assertNotIn('closure_kind', preview['properties'])
        self.assertNotIn('phone_hmac', preview['properties'])

    def test_released_history_is_not_reissued(self):
        ledger = json.loads((ROOT / 'manifests/storefront-contract-releases.json').read_text())
        alpha52 = next(row for row in ledger['immutable_history'] if row['bundle_version'] == '2.0.0-alpha.52')
        self.assertFalse(alpha52['breaking_change'])
        if ledger['candidate'] is not None:
            self.assertNotIn(ledger['candidate']['bundle_version'],
                             [release['bundle_version'] for release in ledger['immutable_history']])
        latest = ledger['latest_immutable']
        if latest['bundle_version'] == '2.0.0-alpha.62':
            self.assertEqual(latest['release_mode'], 'contract-breaking')
            self.assertIs(latest['breaking_change'], True)
        else:
            self.assertFalse(latest['breaking_change'])
        self.assertTrue(next(row for row in ledger['immutable_history']
                             if row['bundle_version'] == '2.0.0-alpha.51')['breaking_change'])
