import sys
import json
import shutil
import tempfile
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check import ROOT, check, lint_rules, read_lines, valid_rule
from build import build
from render import render


class ValidationTests(unittest.TestCase):
    def test_domain_scope_is_preserved(self):
        self.assertEqual(lint_rules({"Service": ["+.example.com"]}, [], set()), [])
        self.assertTrue(valid_rule("api.example.com"))
        self.assertTrue(valid_rule("+.bbc"))
        for value in ["+", "*", "*.example.com", "https://example.com", "example..com", "EXAMPLE.com", "example.com."]:
            self.assertFalse(valid_rule(value), value)

    def test_root_alias_is_a_conflict(self):
        errors = lint_rules({"A": ["+.example.com"], "B": ["example.com"]}, [], set())
        self.assertTrue(any("duplicate match example.com" in x for x in errors))

    def test_cross_service_identical_suffix_is_a_conflict(self):
        errors = lint_rules({"A": ["+.example.com"], "B": ["+.example.com"]}, [], set())
        self.assertEqual(sum("duplicate match" in x for x in errors), 2)

    def test_service_cannot_repeat_a_suffix_it_owns(self):
        for child in ("www.example.com", "+.a.b.example.com"):
            rules = {"A": sorted(["+.example.com", child])}
            approval = {"parent_service": "A", "parent_rule": "+.example.com",
                        "child_service": "A", "child_rule": child, "reason": "fixture"}
            for approvals in ([], [approval]):
                with self.subTest(child=child, approvals=approvals):
                    self.assertIn(f"A: redundant rule {child} covered by +.example.com",
                                  lint_rules(rules, approvals, set()))
        self.assertEqual(lint_rules({"A": ["+.example.com", "notexample.com"]}, [], set()), [])

    def test_specific_rule_can_reclaim_another_services_subdomain(self):
        for child in ("api.eu.example.com", "+.api.eu.example.com"):
            rules = {"A": sorted(["+.example.com", child]), "B": ["+.eu.example.com"]}
            approvals = [{"parent_service": "A", "parent_rule": "+.example.com",
                          "child_service": "B", "child_rule": "+.eu.example.com", "reason": "EU"},
                         {"parent_service": "B", "parent_rule": "+.eu.example.com",
                          "child_service": "A", "child_rule": child, "reason": "API"}]
            with self.subTest(child=child):
                self.assertEqual(lint_rules(rules, approvals, set()), [])
                self.assertTrue(lint_rules(rules, approvals[:1], set()))

    def test_nested_exception_requires_documented_approval(self):
        rules = {"Google": ["+.example.com"], "AI": ["api.example.com"]}
        self.assertTrue(lint_rules(rules, [], set()))
        approval = {"parent_service": "Google", "parent_rule": "+.example.com",
                    "child_service": "AI", "child_rule": "api.example.com", "reason": "specific service"}
        self.assertEqual(lint_rules(rules, [approval], set()), [])
        self.assertTrue(lint_rules({"Google": rules["Google"]}, [approval], set()))

    def test_removed_domain_cannot_be_reintroduced(self):
        for pattern in ["old.example.com", "+.old.example.com"]:
            self.assertTrue(lint_rules({"A": [pattern]}, [], {"old.example.com"}))
        # This policy removes entries; it is not a runtime domain denylist
        self.assertEqual(lint_rules({"A": ["+.example.com"]}, [], {"old.example.com"}), [])

    def test_ip_literals_are_not_domain_rules(self):
        for pattern in ["192.0.2.1", "+.192.0.2.1", "2001:db8::1", "192.0.2.0/24"]:
            self.assertFalse(valid_rule(pattern), pattern)
            self.assertTrue(lint_rules({"Service": [pattern]}, [], set()), pattern)
        self.assertTrue(valid_rule("192.0.2.1.example.com"))

    def test_render_requires_explicit_valid_bindings(self):
        output = render(["Netflix=SG", "AI=AI"], ref="a" * 40)
        self.assertIn("/" + "a" * 40 + "/services/Netflix.list", output)
        self.assertIn('region: "SG"', output)
        self.assertIn("\n  rules:\n", output)
        self.assertNotIn("\n  defined:\n", output)
        for bindings in [["Missing=SG"], ["Netflix=SG", "Netflix=JP"], ["Netflix="], ["Shared=CA"]]:
            with self.assertRaises(ValueError):
                render(bindings)
        self.assertIn("review/Shared.list", render(["Shared=CA"], include_review=True))

    def fixture(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve() / "rules"
        shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        return root

    def test_warp_lists_are_validated_without_service_ownership_conflicts(self):
        root = self.fixture()
        for name in ("warp-google", "warp-youtube"):
            path = root / name / "domains.list"
            path.write_text("+.google.com\n")
            entries, _, _ = check(root)
            self.assertNotIn(name, entries)
            path.write_text("+.google.*\n")
            with self.assertRaisesRegex(ValueError, f"{name}: invalid domain pattern"):
                check(root)
            path.write_text("+.google.com\n")

    def test_google_services_use_google_and_warp_keeps_general_scope(self):
        ai = read_lines(ROOT / "services/AI.list")
        google = read_lines(ROOT / "services/Google.list")
        antigravity = read_lines(ROOT / "services/Antigravity.list")
        warp = read_lines(ROOT / "warp-google/domains.list")
        youtube = read_lines(ROOT / "warp-youtube/domains.list")

        def matches(host, patterns):
            return any(rule == host or rule.startswith("+.") and
                       (host == rule[2:] or host.endswith("." + rule[2:]))
                       for rule in patterns)

        for host in ("bard.google.com", "gemini.google.com", "gemini.google",
                     "share.gemini.google", "geminiweb-pa.googleapis.com",
                     "apis.google.com", "play.google.com", "ogs.google.com",
                     "jnn-pa.googleapis.com", "waa-pa.clients6.google.com",
                     "maps.googleapis.com", "optimizationguide-pa.googleapis.com",
                     "streetviewpixels-pa.googleapis.com", "content-autofill.googleapis.com"):
            with self.subTest(web=host):
                self.assertFalse(matches(host, ai))
                self.assertTrue(matches(host, google))
                self.assertTrue(matches(host, warp))
        for host in ("opal.google",
                     "labs.google", "business.gemini.google",
                     "auth.business.gemini.google", "geller-pa.googleapis.com",
                     "proactivebackend-pa.googleapis.com", "robinfrontend-pa.googleapis.com",
                     "aisandbox-pa.googleapis.com", "ai.google.dev",
                     "jules.google", "jules.googleapis.com",
                     "deepmind.com", "deepmind.google", "generativeai.google",
                     "opal.goog", "opal.withgoogle.com",
                     "www.google.co.jp", "www.google.com.hk", "auth.cloud.google",
                     "notebooklm.cloud.google", "payments.cloud.google",
                     "vertexaisearch.cloud.google", "preview.scf.usercontent.goog"):
            with self.subTest(google=host):
                self.assertFalse(matches(host, ai))
                self.assertTrue(matches(host, google))
        self.assertIn("+.cloudcode-pa.googleapis.com", antigravity)
        self.assertTrue(set(antigravity).issubset(ai))
        for host in ("aistudio.google.com", "generativelanguage.googleapis.com",
                     "generativelanguage.mtls.googleapis.com", "makersuite.google.com",
                     "alkalicore-pa.clients6.google.com",
                     "alkalimakersuite-pa.clients6.google.com", "aida.googleapis.com",
                     "cloudcode-pa.googleapis.com", "daily-cloudcode-pa.sandbox.googleapis.com",
                     "aiplatform.mtls.googleapis.com", "businessaicode.eu.rep.googleapis.com",
                     "discoveryengine.googleapis.com"):
            with self.subTest(google_ai=host):
                self.assertTrue(matches(host, ai))
                self.assertTrue(matches(host, google))
        for host in ("notebook.google", "notebooklm.google", "notebook.google.com", "notebooklm.google.com"):
            with self.subTest(notebook=host):
                self.assertIn("+." + host, antigravity)
                self.assertTrue(matches(host, ai))
                self.assertEqual(matches(host, google), host.endswith(".google.com"))
        self.assertTrue(matches("antigravity.google", antigravity))
        self.assertFalse(matches("antigravity.google", google))
        self.assertTrue(matches("antigravity.google", ai))
        for host in ("redirector.googlevideo.com", "www.youtube.com", "www.google.co.jp",
                     "auth.cloud.google", "preview.scf.usercontent.goog",
                     "android-cdn-api.fitbit.com", "iphone-api.fitbit.com", "web-api.fitbit.com",
                     "fitbit-pa.googleapis.com", "health.googleapis.com", "fitbit.google.com"):
            with self.subTest(warp=host):
                self.assertTrue(matches(host, warp))
        for host in ("fitbit.com", "community.fitbit.com", "sub.iphone-api.fitbit.com",
                     "health.google", "www.fitbit.com"):
            with self.subTest(outside_health_api=host):
                self.assertFalse(matches(host, warp))
        for host in ("googlevideo.com", "rr1---sn-example.googlevideo.com",
                     "a.b.googlevideo.com", "notgooglevideo.com", "googlevideo.com.example.com"):
            with self.subTest(video=host):
                self.assertFalse(matches(host, warp))
        self.assertEqual(youtube, [
            "+.googlevideo.com", "+.youtu.be", "+.youtube-nocookie.com", "+.youtube.com",
            "+.youtubekids.com", "+.yt.be", "youtube.googleapis.com", "youtubei.googleapis.com",
        ])
        for host in ("googlevideo.com", "redirector.googlevideo.com", "r1.googlevideo.com", "www.youtube.com"):
            self.assertTrue(matches(host, youtube))
        for host in ("www.google.com", "i.ytimg.com",
                     "notgooglevideo.com", "googlevideo.com.example.com"):
            self.assertFalse(matches(host, youtube))
        for host in ("chatgpt.com", "claude.ai", "cursor.com", "muse.ai"):
            with self.subTest(other_service=host):
                self.assertTrue(matches(host, ai))
                self.assertFalse(matches(host, google))
        for host in ("gmail.com", "mail.gmail.com", "android.com", "unrelated.google",
                     "unrelated.goog", "unrelated.withgoogle.com", "www.gstatic.com",
                     "csp.withgoogle.com", "i.ytimg.com", "yt3.ggpht.com",
                     "lh3.googleusercontent.com", "pki.goog"):
            with self.subTest(unrelated=host):
                self.assertFalse(matches(host, warp))
                self.assertFalse(matches(host, google))

    def test_part_edit_updates_full_service_from_one_source(self):
        root = self.fixture()
        part = root / "parts/MyTVSuper/Core.list"
        values = read_lines(part) + ["+.new.example.invalid"]
        part.write_text("\n".join(sorted(values)) + "\n")
        with self.assertRaisesRegex(ValueError, "stale generated"):
            check(root)
        build(root)
        check(root)
        self.assertIn("+.new.example.invalid", read_lines(root / "services/MyTVSuper.list"))
        self.assertNotIn("+.new.example.invalid", read_lines(root / "parts/MyTVSuper/Analytics.list"))

    def test_duplicate_between_parts_is_rejected(self):
        root = self.fixture()
        part = root / "parts/MyTVSuper/Analytics.list"
        part.write_text("\n".join(sorted(read_lines(part) + ["+.tvb.com"])) + "\n")
        with self.assertRaisesRegex(ValueError, "duplicate match"):
            build(root)

    def test_nested_overlap_between_parts_is_rejected(self):
        for pattern in ["stream.tvb.com", "+.stream.tvb.com"]:
            with self.subTest(pattern=pattern):
                root = self.fixture()
                part = root / "parts/MyTVSuper/Analytics.list"
                part.write_text("\n".join(sorted(read_lines(part) + [pattern])) + "\n")
                with self.assertRaisesRegex(ValueError, "suffix overlap between parts"):
                    build(root)
                with self.assertRaisesRegex(ValueError, "suffix overlap between parts"):
                    check(root)

    def test_ai_reuses_standalone_antigravity(self):
        root = self.fixture()
        path = root / "services/Antigravity.list"
        host = "new.example.invalid"
        path.write_text("\n".join(sorted(read_lines(path) + [host])) + "\n")
        with self.assertRaisesRegex(ValueError, "stale generated"):
            check(root)
        build(root)
        check(root)
        self.assertIn(host, read_lines(root / "services/AI.list"))
        with self.assertRaisesRegex(ValueError, "overlapping selections"):
            render(["AI=US", "Antigravity=SG"])
        output = render(["AI_Core=US", "Antigravity=SG"])
        self.assertIn("parts/AI/Core.list", output)
        self.assertIn("services/Antigravity.list", output)

    def test_composed_subset_and_full_service_update_together(self):
        root = self.fixture()
        part = root / "parts/Unclassified/JapaneseSites.list"
        values = sorted(read_lines(part) + ["+.new.example.invalid"])
        part.write_text("\n".join(values) + "\n")
        build(root)
        check(root)
        for path in ["subsets/Unclassified/Japanese.list", "review/Unclassified.list"]:
            self.assertIn("+.new.example.invalid", read_lines(root / path))

    def test_subset_rejects_unknown_parts(self):
        root = self.fixture()
        path = root / "catalog.json"
        catalog = json.loads(path.read_text())
        service = next(s for s in catalog["services"] if s["id"] == "Unclassified")
        service["subsets"][0]["parts"] = ["Missing"]
        path.write_text(json.dumps(catalog))
        with self.assertRaisesRegex(ValueError, "invalid subset"):
            build(root)

    def test_render_disjoint_parts_and_reject_duplicate_selection(self):
        output = render(["CanalPlus_MyCanal=DE", "CanalPlus_Core=FR"])
        self.assertIn("parts/CanalPlus/MyCanal.list", output)
        self.assertIn('region: "FR"', output)
        with self.assertRaisesRegex(ValueError, "overlapping selections"):
            render(["CanalPlus=FR", "CanalPlus_Core=FR"])
        with self.assertRaisesRegex(ValueError, "overlapping selections"):
            render(["Unclassified_Japanese=JP", "Unclassified_JapaneseSites=JP"], include_review=True)

    def test_review_status_applies_to_parts_and_composed_subsets(self):
        for ruleset in ["Shared_ThePlatform", "Unclassified_Japanese"]:
            with self.assertRaisesRegex(ValueError, "include-review"):
                render([ruleset + "=US"])
        self.assertIn("subsets/Unclassified/Japanese.list",
                      render(["Unclassified_Japanese=JP"], include_review=True))


if __name__ == "__main__":
    unittest.main()
