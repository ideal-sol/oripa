import json
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARTIFACT = runpy.run_path(str(ROOT / 'scripts/release/storefront_contract_artifact.py'))


class LineAlpha54ReleaseTest(unittest.TestCase):
    def test_verified_release_preserves_predecessors_and_exact_identity(self):
        value = ARTIFACT['governance'](ROOT)
        source = json.loads(subprocess.check_output(['git', 'show',
            '457ca5edd918441368717e4974f588dcf0079bba:manifests/storefront-contract-releases.json'], cwd=ROOT))
        history = [row for row in value['immutable_history']
                   if int(row['bundle_version'].rsplit('.', 1)[1]) <= 54]
        self.assertEqual(history[:-1], source['immutable_history'])
        latest = history[-1]
        self.assertEqual(latest['bundle_version'], '2.0.0-alpha.54')
        self.assertEqual(latest['source_commit'], '457ca5edd918441368717e4974f588dcf0079bba')
        self.assertEqual(latest['handoff_status'], 'released')
        self.assertEqual(latest['contract_versions'], {'public': '2.0.0-alpha.50', 'admin': '2.0.0-alpha.47', 'webhook': '2.0.0-alpha.47'})
        self.assertEqual(latest['public_openapi']['operation_count'], 97)
        self.assertEqual(latest['release_mode'], 'contract-additive')
        self.assertFalse(latest['breaking_change'])
        self.assertEqual(latest['packages']['@oripa/site-schema'], source['latest_immutable']['packages']['@oripa/site-schema'])
        self.assertEqual(latest['manifest_sha256'], 'a7cf5e66d5e9ca883a35a90fc7c99716cc63a8d9d0198449dab67a1f9d36f3ab')
        self.assertEqual(latest['public_openapi']['sha256'], 'e78444e7671b3bc5a21d0702a298965ec43c3bfc9690941081f599c048b739ac')
        self.assertEqual(latest['packages']['@oripa/storefront-client']['sha256'], '5e67bb1dfad593a735d132eb646673c87406209ce8bd19aa049a71a432bf1a91')
        self.assertEqual(latest['packages']['@oripa/storefront-testkit']['sha256'], 'f98f313c3d1441f46bc66f97f4d89555a1b6f7bb74a4b89bd2f7add8eba65eb2')
        self.assertEqual(latest['publication'], {'workflow_run_id': 45406520533, 'workflow_run_attempt': 1, 'artifact_id': 14926246450, 'artifact_name': 'oripa-storefront-contract-2.0.0-alpha.54', 'github_digest': 'sha256:5c198214e0ebf989a68280897c832a06f27ecaaaf09ee18c4d07300314f6fb7a', 'sha256sums_sha256': 'b214c82d2aef8516e4e12dee6fe7f0e921694da2e7d84d0e63e8abcde80dc7ef'})

    def test_published_alpha54_source_cannot_be_republished(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        released = Path(directory.name) / 'alpha54'
        subprocess.run(['git', 'clone', '--quiet', '--shared', '--no-checkout',
                        str(ROOT), str(released)], check=True)
        subprocess.run(['git', 'checkout', '--quiet', '--detach',
                        '776264704734e1282802ff5695c6abcab87df6ed'], cwd=released, check=True)
        value = ARTIFACT['governance'](released)
        self.assertEqual(value['latest_immutable']['bundle_version'], '2.0.0-alpha.54')
        self.assertEqual(value['latest_immutable'], value['immutable_history'][-1])
        self.assertIsNone(value['candidate'])
        self.assertEqual(ARTIFACT['validate_source'](released)['release_state'], 'released')
        with self.assertRaisesRegex(ARTIFACT['ArtifactError'], 'no pending Storefront artifact candidate'):
            ARTIFACT['pending_candidate'](released)

    def test_stripe_candidate_and_rejection_of_every_published_version(self):
        value = ARTIFACT['governance'](ROOT)
        history = value['immutable_history']
        versions = [row['bundle_version'] for row in history]
        latest = versions[-1]
        target = ARTIFACT['verification_target'](value)
        source = ARTIFACT['validate_source'](ROOT)
        self.assertEqual(source['bundle_version'], target['bundle_version'])
        if value['candidate'] is None:
            self.assertEqual(source['release_state'], 'released')
            self.assertEqual(target['bundle_version'], latest)
            with self.assertRaisesRegex(ARTIFACT['ArtifactError'], 'no pending Storefront artifact candidate'):
                ARTIFACT['pending_candidate'](ROOT)
        else:
            self.assertEqual(source['release_state'], 'pending')
            self.assertEqual(ARTIFACT['pending_candidate'](ROOT), target)
            self.assertEqual(target['predecessor_bundle_version'], latest)
            self.assertNotIn(target['bundle_version'], versions)

        # The immediate successor to alpha.54 moves from candidate to history at publication.
        successor = versions.index('2.0.0-alpha.54') + 1
        if successor == len(history):
            self.assertIsNotNone(value['candidate'])
            stripe_version = target['bundle_version']
            public_operations = target['public_api_operation_count']
        else:
            stripe_version = history[successor]['bundle_version']
            public_operations = history[successor]['public_openapi']['operation_count']
        self.assertEqual(stripe_version, '2.0.0-alpha.55')
        self.assertEqual(public_operations, 100)
        for row in value['immutable_history']:
            version = row['bundle_version']
            with self.subTest(version=version):
                reissue = {**value, 'candidate': {**target, 'release_state': 'pending',
                           'predecessor_bundle_version': latest, 'bundle_version': version}}
                with self.assertRaisesRegex(ARTIFACT['ArtifactError'], 'immutable existing version reissue prohibited'):
                    ARTIFACT['validate_governance'](reissue)

    def test_stripe_alpha55_matches_published_artifact_and_predecessors(self):
        history = ARTIFACT['governance'](ROOT)['immutable_history']
        source = json.loads(subprocess.check_output([
            'git', 'show', '8696021fb45b968ff2f77aa8915e2ab967764adf:manifests/storefront-contract-releases.json',
        ], cwd=ROOT))
        index = len(source['immutable_history'])
        self.assertEqual(history[:index], source['immutable_history'])
        release = history[index]
        self.assertEqual(release['bundle_version'], '2.0.0-alpha.55')
        self.assertEqual(release['source_commit'], '8696021fb45b968ff2f77aa8915e2ab967764adf')
        self.assertEqual(release['manifest_sha256'], '1b819d2401ef23bb19fa0747eec5419b703082809fba35853dbe9267911cca2d')
        self.assertEqual(release['publication']['artifact_id'], 15185489903)
        self.assertEqual(release['publication']['github_digest'], 'sha256:425d7d945f51e589d75cb49275d9a16d5149c7d6ac29c46b62dbf5d4ea746cb9')
        self.assertEqual(release['publication']['sha256sums_sha256'], '58fd9d86624c1cd6203ef8d7326510f7e76c003f2e00c8c47491ea7ecc086fa7')
        self.assertEqual(release['public_openapi']['sha256'], 'c6b772ec130d18e2293cd0d23b44a7aa922abcf91ffeedc868e519e58bc626a1')
        self.assertEqual(release['packages']['@oripa/storefront-client']['sha256'], 'f1cb940e1e712fc7e2d41d3a63595d289fc084d4299205454169972dd6e2e6b6')
        self.assertEqual(release['packages']['@oripa/storefront-testkit']['sha256'], '3d94069ddeeba8fa59ccc893d07fde59731544cec8d3ad7f8a85af4f2c887cac')
        self.assertEqual(release['packages']['@oripa/site-schema'], source['latest_immutable']['packages']['@oripa/site-schema'])

    def test_pending_payment_alpha56_matches_published_artifact_and_predecessors(self):
        history = ARTIFACT['governance'](ROOT)['immutable_history']
        source = json.loads(subprocess.check_output([
            'git', 'show', '536a02e8f600c1ee68696245f9133558601973f8:manifests/storefront-contract-releases.json',
        ], cwd=ROOT))
        index = len(source['immutable_history'])
        self.assertEqual(history[:index], source['immutable_history'])
        release = history[index]
        self.assertEqual(release['bundle_version'], '2.0.0-alpha.56')
        self.assertEqual(release['source_commit'], '536a02e8f600c1ee68696245f9133558601973f8')
        self.assertEqual(release['manifest_sha256'], 'ca4b577f9c25d33269a002f2899ddd72498678aaf666417e628d5ed59b12531b')
        self.assertEqual(release['publication']['artifact_id'], 15210212345)
        self.assertEqual(release['publication']['github_digest'], 'sha256:da317cd1c67395b9027127776fa794fd0cdc6f5eaa272d259cb8467e2231fc01')
        self.assertEqual(release['publication']['sha256sums_sha256'], '8bf1df43a9ba812934e031c6737d7634950cf361bff5b53d243e3aa6394f8685')
        self.assertEqual(release['public_openapi']['sha256'], 'a880f2fb866b230c39d4781048b87dc81f511360cbdc0104e2bd135d8878d2c5')
        self.assertEqual(release['packages']['@oripa/storefront-client']['sha256'], '86f1a7b3a4495993ba4d3c9c366d00b0f2b443eebc8cfb02dd2f0a10d4686220')
        self.assertEqual(release['packages']['@oripa/storefront-testkit']['sha256'], '91626babe41664d03a3eb6d5eca1f6a822406cc5267a48496b9dc2dc0acaeaf6')
        self.assertEqual(release['packages']['@oripa/site-schema'], source['latest_immutable']['packages']['@oripa/site-schema'])

    def test_stripe_client_alpha57_matches_published_artifact_and_predecessors(self):
        history = ARTIFACT['governance'](ROOT)['immutable_history']
        source = json.loads(subprocess.check_output([
            'git', 'show', '8b0b1aa5b8fba7c0a14155ac34740eba6f1e22ce:manifests/storefront-contract-releases.json',
        ], cwd=ROOT))
        index = len(source['immutable_history'])
        self.assertEqual(history[:index], source['immutable_history'])
        release = history[index]
        self.assertEqual(release['bundle_version'], '2.0.0-alpha.57')
        self.assertEqual(release['source_commit'], '8b0b1aa5b8fba7c0a14155ac34740eba6f1e22ce')
        self.assertEqual(release['manifest_sha256'], 'cf1b5d0b60877b881e951baa4d88b160d63847af61acb6e60b23272a0190db00')
        self.assertEqual(release['publication']['artifact_id'], 15465140137)
        self.assertEqual(release['publication']['github_digest'], 'sha256:883aa730bacfbe5b0905135a7a8fc38becdcb6b94e3912fd3e182016887c8366')
        self.assertEqual(release['publication']['sha256sums_sha256'], '121932bde71db733c6e36ebb4cb3b007f49a6d3f029bbc61feebeece41773948')
        self.assertEqual(release['public_openapi']['sha256'], 'a880f2fb866b230c39d4781048b87dc81f511360cbdc0104e2bd135d8878d2c5')
        self.assertEqual(release['packages']['@oripa/storefront-client']['sha256'], '4ffe0e7691ade9a029df3626fd6e29315b61b9b4e09d11bf912c727fc79e080c')
        self.assertEqual(release['packages']['@oripa/storefront-testkit']['sha256'], 'f9c867bfde978fba838d8a663874d441c8aab921e6079188f067c7dfab0e4d45')
        self.assertEqual(release['packages']['@oripa/site-schema'], source['latest_immutable']['packages']['@oripa/site-schema'])

    def test_stripe_link_alpha58_matches_published_artifact_and_predecessors(self):
        history = ARTIFACT['governance'](ROOT)['immutable_history']
        source = json.loads(subprocess.check_output([
            'git', 'show', '305e96ab565aa61d6e36fffb6ad0cd870d726b20:manifests/storefront-contract-releases.json',
        ], cwd=ROOT))
        index = len(source['immutable_history'])
        self.assertEqual(history[:index], source['immutable_history'])
        release = history[index]
        self.assertEqual(release['bundle_version'], '2.0.0-alpha.58')
        self.assertEqual(release['source_commit'], '305e96ab565aa61d6e36fffb6ad0cd870d726b20')
        self.assertEqual(release['manifest_sha256'], '744988df7d8f201df0ec472916f515f17cfe00f3e29f8feaa135f40f038359f7')
        self.assertEqual(release['publication']['artifact_id'], 15621835745)
        self.assertEqual(release['publication']['github_digest'], 'sha256:52dc442b78ee44fad11373f9d5d67a07d26d34178e4835ebfec9af7028de005b')
        self.assertEqual(release['publication']['sha256sums_sha256'], '42cb77d99cb446f55010c314aab0eb0dd6d70fd81646080a9e3cb17a9e8f9c98')
        self.assertEqual(release['public_openapi']['sha256'], 'a880f2fb866b230c39d4781048b87dc81f511360cbdc0104e2bd135d8878d2c5')
        self.assertEqual(release['packages']['@oripa/storefront-client']['sha256'], 'd1507eff975b33643b0866d6c37fed745fb6d25345cc15b6e2c8d5b8c512e4c2')
        self.assertEqual(release['packages']['@oripa/storefront-testkit']['sha256'], 'fa4ee05d9f0ce7f9821664f1703b6b361f01b90eed4e9f5e4b81b41e3973e806')
        self.assertEqual(release['packages']['@oripa/site-schema'], source['latest_immutable']['packages']['@oripa/site-schema'])

    def test_line_subject_alpha59_matches_published_artifact_and_predecessors(self):
        history = ARTIFACT['governance'](ROOT)['immutable_history']
        source = json.loads(subprocess.check_output([
            'git', 'show', '45539dd8e1f156d04a81560acdcc4d3d3fc9edb9:manifests/storefront-contract-releases.json',
        ], cwd=ROOT))
        index = len(source['immutable_history'])
        self.assertEqual(history[:index], source['immutable_history'])
        release = history[index]
        self.assertEqual(release['bundle_version'], '2.0.0-alpha.59')
        self.assertEqual(release['source_commit'], '45539dd8e1f156d04a81560acdcc4d3d3fc9edb9')
        self.assertEqual(release['manifest_sha256'], 'be9e4becf58e858c3570fe1065d7a3f1cf93fed5e7c453a3d444da1f30fdda85')
        self.assertEqual(release['publication']['artifact_id'], 15827601978)
        self.assertEqual(release['publication']['github_digest'], 'sha256:82b8908259b5acf61f81a768a40f9cfd32b858cb46c80a40e3dbef6f21d03657')
        self.assertEqual(release['publication']['sha256sums_sha256'], '97d809a23339dada4b05b953d9b23e05dc6a664b1c1ca8eede7b1a626774a6ce')
        self.assertEqual(release['public_openapi']['sha256'], '99e9bea0900edd062cea1a1017274002357ca73dfddc104f419585bb49817cc6')
        self.assertEqual(release['packages']['@oripa/storefront-client']['sha256'], '80477dfee6493bfbb5141b8cc81cd200b3e1850d39024bdf4cfc92a14a2beb7a')
        self.assertEqual(release['packages']['@oripa/storefront-testkit']['sha256'], '7895a24856e700404d2b8710b69537a1259836110081017e9c43402886bc6df7')
        self.assertEqual(release['packages']['@oripa/site-schema'], source['latest_immutable']['packages']['@oripa/site-schema'])

    def test_line_callback_guidance_alpha60_matches_published_artifact_and_predecessors(self):
        history = ARTIFACT['governance'](ROOT)['immutable_history']
        source = json.loads(subprocess.check_output([
            'git', 'show', '570f13cae4e57df4466a69af3842cee406ef6af6:manifests/storefront-contract-releases.json',
        ], cwd=ROOT))
        index = len(source['immutable_history'])
        self.assertEqual(history[:index], source['immutable_history'])
        release = history[index]
        self.assertEqual(release['bundle_version'], '2.0.0-alpha.60')
        self.assertEqual(release['source_commit'], '570f13cae4e57df4466a69af3842cee406ef6af6')
        self.assertEqual(release['manifest_sha256'], '3ed4d1a9479176fd326871ad9da14ccbd72d5373e4ff6e32f6c1ec6a993e7dea')
        self.assertEqual(release['publication']['artifact_id'], 16235794306)
        self.assertEqual(release['publication']['github_digest'], 'sha256:80f7b5264c99fb3ff6ef45119865e1af5ed173bd7d36da15c1f1744de51d54f6')
        self.assertEqual(release['publication']['sha256sums_sha256'], 'd1a657b56e9bae70dfa389f68346fede2b69ec6c7e943073e78349ce2710e524')
        self.assertEqual(release['public_openapi']['sha256'], '7bbc4a3a04f144bf00959709230151195230379e406e63e7a0c3bb76df7eb5bd')
        self.assertEqual(release['packages']['@oripa/storefront-client']['sha256'], '41cf36136a05c02f01a4bd56b64292fd173854a6bd6d6b5832b847cc7a43194a')
        self.assertEqual(release['packages']['@oripa/storefront-testkit']['sha256'], '6f88ea66cabfada500e6781ef6a2dcd94219d918f280304d8e9395b24f9ec6ff')
        self.assertEqual(release['packages']['@oripa/site-schema'], source['latest_immutable']['packages']['@oripa/site-schema'])

    def test_version_prize_display_alpha61_matches_published_artifact_and_predecessors(self):
        history = ARTIFACT['governance'](ROOT)['immutable_history']
        source = json.loads(subprocess.check_output([
            'git', 'show', '19e5f282521944cd7d2ca6ad2bc02db4b286b65c:manifests/storefront-contract-releases.json',
        ], cwd=ROOT))
        index = len(source['immutable_history'])
        self.assertEqual(history[:index], source['immutable_history'])
        release = history[index]
        self.assertEqual(release['bundle_version'], '2.0.0-alpha.61')
        self.assertEqual(release['source_commit'], '19e5f282521944cd7d2ca6ad2bc02db4b286b65c')
        self.assertEqual(release['manifest_sha256'], '7a3edfbb6539fc1c5d4c03a75e01556284700743f6a1e7021e33a8203fbff0a2')
        self.assertEqual(release['publication']['artifact_id'], 16734958906)
        self.assertEqual(release['publication']['github_digest'], 'sha256:012ea7ed9227bfccfb63396e15687a90e4968624500f52127a0c3f2d0d3256af')
        self.assertEqual(release['publication']['sha256sums_sha256'], 'dce4eeb58caab4a49e6e5a59f2f7b29afadf36d456a16fcf9e03e4c08a0e69dd')
        self.assertEqual(release['public_openapi']['sha256'], 'aab2dcf346e406b64691a22162b1598390177e52e836c5d1747140c70add34c9')
        self.assertEqual(release['packages']['@oripa/storefront-client']['sha256'], 'd6c9ae61e07c80ba35c92f679a7feeb587711992831f22e2edb5e3fc2ebc100e')
        self.assertEqual(release['packages']['@oripa/storefront-testkit']['sha256'], '49c7809310f9ee8475a2e66b3915e0f38777c738ed93dcdb2a5be4479864450f')
        self.assertEqual(release['packages']['@oripa/site-schema'], source['latest_immutable']['packages']['@oripa/site-schema'])

    def test_draw_grade_snapshot_alpha62_matches_published_artifact_and_predecessors(self):
        history = ARTIFACT['governance'](ROOT)['immutable_history']
        source = json.loads(subprocess.check_output([
            'git', 'show', '1f4672a833a59f9aac58a15ccd8ded942d557046:manifests/storefront-contract-releases.json',
        ], cwd=ROOT))
        index = len(source['immutable_history'])
        self.assertEqual(history[:index], source['immutable_history'])
        release = history[index]
        self.assertEqual(release['bundle_version'], '2.0.0-alpha.62')
        self.assertTrue(release['breaking_change'])
        self.assertEqual(release['release_mode'], 'contract-breaking')
        self.assertEqual(release['source_commit'], '1f4672a833a59f9aac58a15ccd8ded942d557046')
        self.assertEqual(release['manifest_sha256'], '8f77ff7129b2768328ad00974a5445306817a3d0bd3c1e3eb712b978dfd61d5a')
        self.assertEqual(release['publication']['artifact_id'], 16752385417)
        self.assertEqual(release['publication']['github_digest'], 'sha256:986fb9bc690d19185bd9e33822524a68b99fba9abed6e6870ac0f501ef3f4a06')
        self.assertEqual(release['publication']['sha256sums_sha256'], 'cdae31dd28cae9996199230aa4b0490754e22c4c0395d099d6b509d0b42ed201')
        self.assertEqual(release['public_openapi']['sha256'], '3abeaa9b649c17a84ec8390c43af58ad94161947697f61f6dca16078dba749de')
        self.assertEqual(release['packages']['@oripa/storefront-client']['sha256'], 'a98414f41d4d864fbe15bd799ab40f02c375072fa99f5c7cd97dfb5fe45af299')
        self.assertEqual(release['packages']['@oripa/storefront-testkit']['sha256'], '3736343756575a7c09827ca2b18bfaa71e90fc7ec7ef1a0757b762def360c2de')
        self.assertEqual(release['packages']['@oripa/site-schema'], source['latest_immutable']['packages']['@oripa/site-schema'])

    def test_charge_oripa_alpha63_matches_published_artifact_and_predecessors(self):
        history = ARTIFACT['governance'](ROOT)['immutable_history']
        source = json.loads(subprocess.check_output([
            'git', 'show', '7102daca526a3f2ce3bf23ccf16b90b0ddde0025:manifests/storefront-contract-releases.json',
        ], cwd=ROOT))
        index = len(source['immutable_history'])
        self.assertEqual(history[:index], source['immutable_history'])
        release = history[index]
        self.assertEqual(release['bundle_version'], '2.0.0-alpha.63')
        self.assertIs(release['breaking_change'], False)
        self.assertEqual(index, 42)
        self.assertEqual(release['handoff_status'], 'released')
        self.assertEqual(release['publication']['workflow_run_id'], 49989171019)
        self.assertEqual(release['publication']['workflow_run_attempt'], 1)
        self.assertEqual(release['publication']['artifact_name'], 'oripa-storefront-contract-2.0.0-alpha.63')
        self.assertEqual(release['contract_versions'], source['candidate']['contract_versions'])
        self.assertEqual(release['public_openapi']['operation_count'], 101)
        self.assertEqual(release['packages']['@oripa/storefront-client']['minimum_public_api_contract'], '2.0.0-alpha.57')
        self.assertEqual(release['packages']['@oripa/storefront-testkit']['storefront_client_version'], release['bundle_version'])
        self.assertEqual(release['release_mode'], 'contract-additive')
        self.assertEqual(release['source_commit'], '7102daca526a3f2ce3bf23ccf16b90b0ddde0025')
        self.assertEqual(release['manifest_sha256'], 'a9741dcd5e5eb0d36a038b0d7311efb6febb6f60f4145763acdf94996bd1cb4f')
        self.assertEqual(release['publication']['artifact_id'], 17085837754)
        self.assertEqual(release['publication']['github_digest'], 'sha256:2913175668973bbcf1a5bc0fea2e302455abcd078062aadd411d721b1194d931')
        self.assertEqual(release['publication']['sha256sums_sha256'], 'fde83ef695612317e8b754a812208c15e2803f7a7597d9e486f893dec57e884a')
        self.assertEqual(release['public_openapi']['sha256'], '1d92a0d0b558ecfc6d552c4da7783408f00bfc7f9532061c59865c6fd1f99c54')
        self.assertEqual(release['packages']['@oripa/storefront-client']['sha256'], '0e1336e2f3c1c1cd57ac247e3366e93e7534f5636603793aa18773006f08f941')
        self.assertEqual(release['packages']['@oripa/storefront-testkit']['sha256'], '4aae60e9c86a543270e9b845421b3c494885e481fccf4eeeeef0def4009f0ddb')
        self.assertEqual(release['packages']['@oripa/site-schema'], source['latest_immutable']['packages']['@oripa/site-schema'])

    def test_game_alpha64_matches_published_artifact_and_predecessors(self):
        history = ARTIFACT['governance'](ROOT)['immutable_history']
        source = json.loads(subprocess.check_output([
            'git', 'show', 'f3f2ee3c04f42dafaaacf5bd6cf6e893de0d1897:manifests/storefront-contract-releases.json',
        ], cwd=ROOT))
        index = len(source['immutable_history'])
        self.assertEqual(history[:index], source['immutable_history'])
        self.assertIs(history[index - 2]['breaking_change'], True)
        self.assertEqual(history[index - 2]['bundle_version'], '2.0.0-alpha.62')
        release = history[index]
        self.assertEqual(release['bundle_version'], '2.0.0-alpha.64')
        self.assertIs(release['breaking_change'], False)
        self.assertEqual(index, 43)
        self.assertEqual(release['handoff_status'], 'released')
        self.assertEqual(release['publication']['workflow_run_id'], 50605478260)
        self.assertEqual(release['publication']['workflow_run_attempt'], 1)
        self.assertEqual(release['publication']['artifact_name'], 'oripa-storefront-contract-2.0.0-alpha.64')
        self.assertEqual(release['contract_versions'], source['candidate']['contract_versions'])
        self.assertEqual(release['public_openapi']['operation_count'], 111)
        self.assertEqual(release['packages']['@oripa/storefront-client']['minimum_public_api_contract'], '2.0.0-alpha.58')
        self.assertEqual(release['packages']['@oripa/storefront-testkit']['storefront_client_version'], release['bundle_version'])
        released = dict(immutable_history=history[:index + 1], latest_immutable=release, candidate=None)
        target = ARTIFACT['verification_target'](released)
        self.assertEqual(target['release_state'], 'released')
        self.assertEqual(target['source_commit'], release['source_commit'])
        self.assertEqual(target['manifest_sha256'], release['manifest_sha256'])
        candidate = source['candidate']
        for field, expected in candidate.items():
            if field not in ('release_state', 'packages'):
                self.assertEqual(target[field], expected, field)
        for name, expected in candidate['packages'].items():
            for field, value in expected.items():
                self.assertEqual(target['packages'][name][field], value, (name, field))
        self.assertEqual(release['release_mode'], 'contract-additive')
        self.assertEqual(release['source_commit'], 'f3f2ee3c04f42dafaaacf5bd6cf6e893de0d1897')
        self.assertEqual(release['manifest_sha256'], '3e4e3a97c0df39d7f74267eec6d6bf509c0a7d057f272b21749b3e0c6c912ec5')
        self.assertEqual(release['publication']['artifact_id'], 17357264450)
        self.assertEqual(release['publication']['github_digest'], 'sha256:4d9e96cef8744d557e3fa15088d098bc96856cb59a994358eb70039409ca5ed0')
        self.assertEqual(release['publication']['sha256sums_sha256'], 'addf1b314c32a706618052478b1186d764e0de269b945d00df0fd29052e5c327')
        self.assertEqual(release['public_openapi']['sha256'], '7a436155d16aa6dd058f4a2d1af8c53b72b94a07dec641941573c65f3974ce13')
        self.assertEqual(release['packages']['@oripa/storefront-client']['sha256'], '90714ecbab6937f3e92d0faa92c91ba629d380526af0b73ba93937ea55cd0bb8')
        self.assertEqual(release['packages']['@oripa/storefront-testkit']['sha256'], '445b62b0cc56ce1ef68f141113808e99181467ab376561d1f3e4a93afa0ebad8')
        self.assertEqual(release['packages']['@oripa/site-schema'], source['latest_immutable']['packages']['@oripa/site-schema'])
