import json
import unittest

from structure import HEAD, INNER, TAIL, clean_document, restore


def page(content):
    return HEAD + content + TAIL


def section(text):
    return INNER + b"\n<h3>Grace</h3>\n<p>\n  " + text + b"\n</p>\n</div>"


def book(*contents):
    return b"<html><body>" + b"".join(contents) + b"</body></html>"


class StructureTests(unittest.TestCase):
    chapter = section(b"Same words, same punctuation.")
    volume = page(b"<h2>Volume</h2>" + chapter)

    def test_round_trip(self):
        extra = b"<h1>504 Gateway Time-out</h1>"
        original = book(self.volume, page(self.chapter.replace(b"  Same", b"    Same")), extra)
        clean, audit = clean_document(original)
        self.assertEqual(clean, book(self.volume, extra))
        self.assertEqual(restore(clean, json.loads(json.dumps(audit))), original)
        self.assertEqual(clean_document(clean)[0], clean)
        with self.assertRaises(ValueError):
            restore(clean.replace(b"Grace", b"Peace"), audit)

    def test_partial_matches(self):
        for variant in [
            self.chapter.replace(b"words", b"writings"),
            self.chapter.replace(b"Grace", b"Peace"),
            self.chapter.replace(b"</p>", b" More.</p>"),
            self.chapter.replace(b"</p>", b'<span class="note">Note</span></p>'),
            self.chapter + b"<p>Postscript</p>",
            self.chapter + b"Comment",
        ]:
            original = book(self.volume, page(variant))
            self.assertEqual(clean_document(original)[0], original)

    def test_ambiguous_and_intentional_repetitions(self):
        for original in [
            book(page(self.chapter), page(self.chapter)),
            book(self.volume, self.volume, page(self.chapter)),
            book(page(b"<h2>One</h2>" + self.chapter + self.chapter), page(self.chapter)),
            book(page(b"<h2>One</h2>" + self.chapter), page(b"<h2>Two</h2>" + self.chapter)),
        ]:
            self.assertEqual(clean_document(original)[0], original)

    def test_reviewed_pair(self):
        identical = book(page(self.chapter), page(self.chapter))
        clean, audit = clean_document(identical, {1})
        self.assertEqual(clean, book(page(self.chapter)))
        self.assertEqual(restore(clean, audit), identical)
        with self.assertRaises(ValueError):
            clean_document(book(page(self.chapter), page(section(b"New sentence."))), {1})

    def test_nested(self):
        a = INNER + b"<h3>Chapter</h3>" + self.chapter + b"</div>"
        body = page(b"<h2>Volume</h2>" + a)
        src = book(body, page(a), page(self.chapter))
        clean, audit = clean_document(src)
        self.assertEqual(clean, book(body))
        self.assertEqual(restore(clean, audit), src)


if __name__ == "__main__":
    unittest.main()
