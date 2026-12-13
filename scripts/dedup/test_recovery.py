import unittest

from recover import ERROR, fragments, render, repair
from structure import HEAD, TAIL, clean_document, parse, restore
from trial import map_passages
from verify_recovery import direct_text


class RecoveryTests(unittest.TestCase):
    def test_direct_text(self):
        node = parse(b"""<div xmlns="urn:test">
        <p>B<seg>ef</seg>o<g ref="char:EOLhyphen"/>re
        <note n="a">See <hi>John</hi> 1.</note> our <gap reason="illegible"
        extent="1 letter"><desc>*</desc></gap>yes <g ref="char:punc">.</g></p>
        <div><p>Do not copy this chapter</p></div><trailer>FINIS.</trailer></div>""")
        rendered = parse(("<p>" + render(node[0]) + "</p>").encode())
        self.assertEqual(
            " ".join("".join(rendered.itertext()).split()), "Before [a See John 1.] our 〈1 letter〉yes ."
        )
        self.assertEqual(direct_text(node), ["Before [a See John 1.] our 〈1 letter〉yes .", "FINIS."])

    def test_unknown_material(self):
        with self.assertRaisesRegex(ValueError, "Unknown glyph"):
            render(parse(b'<g ref="unknown"/>'))
        xml = (
            b'<doc xmlns="urn:test">'
            + b"<div/>" * 5
            + b"<div><p>Unexpected</p>"
            + b"<div/>" * 11
            + b"</div></doc>"
        )
        with self.assertRaisesRegex(ValueError, "Unexpected parent"):
            fragments(xml, "A88989")

    def test_no_double_copy_and_reversal(self):
        raw = b"<html><body>" + ERROR + HEAD + b"<p>Chapter</p>" + TAIL + b"</body></html>"
        clean, audit = clean_document(raw)
        xml = (
            b'<doc xmlns="urn:test">'
            + b"<div/>" * 3
            + b"<div><pb/><head>Heading</head>"
            + b"<div/>" * 23
            + b"</div></doc>"
        )
        fixed, audit["recoveries"] = repair(clean, xml, "A55363")
        self.assertEqual(fixed.count(b"Heading"), 1)
        self.assertNotIn(ERROR, fixed)
        self.assertEqual(restore(fixed, audit), raw)
        with self.assertRaisesRegex(ValueError, "Unexpected recovery"):
            restore(fixed.replace(b"Heading", b"Changed"), audit)
        with self.assertRaisesRegex(ValueError, "Unexpected gateway"):
            repair(fixed, xml, "A55363")

    def test_insertion_within_old_passage(self):
        page1 = HEAD + b"<p>First</p>" + TAIL
        page2 = HEAD + b"<p>Last</p>" + TAIL
        raw = b"<html><body>" + page1 + page2 + b"</body></html>"
        recovered = raw.replace(page2, b"<p>Restored</p>" + page2)
        old = [("b:1", "b", 1, "x", "", 1, 2, "First\n\nLast", "")]
        new = [("b:1", "b", 1, "x", "", 1, 3, "First\n\nRestored\n\nLast", "")]
        mapping = map_passages(raw, {"kept": [1, 2], "copies": []}, old, new, recovered=recovered)
        self.assertEqual(mapping, [[1, 1, 1, 1, 1, 1], [1, 1, 2, 2, 3, 3]])


class SummaryTests(unittest.TestCase):
    def test_literal_anchors(self):
        from refine import verbatim

        source = ["First, come and hear the word.", "Next a second passage."]
        self.assertEqual(verbatim("FIRST COME AND HEAR", source), "First, come and hear")
        self.assertEqual(verbatim("come and hear the word", source), "come and hear the word")
        self.assertIsNone(verbatim("hear the word Next a second", source))
        self.assertIsNone(verbatim("unrelated quotation from another page", source))

    def test_reject_invalid_scores_and_choices(self):
        from reassess import validate

        rubric = {
            "form": {"type": "choice", "criteria": {"sermon": "Sermon"}},
            "score": {"type": "score", "criteria": ["none", "some", "all"]},
        }
        data = {
            "answers": {"form": {"choice": "sermon", "confidence": 0.7}, "score": {"score": 2}},
            "why": "Sections 1 to 3 give the sermon.",
        }
        validate(data, rubric)
        data["answers"]["score"]["score"] = 3
        with self.assertRaisesRegex(ValueError, "score"):
            validate(data, rubric)
        data["answers"]["form"]["choice"] = "unknown"
        with self.assertRaisesRegex(ValueError, "form"):
            validate(data, rubric)
