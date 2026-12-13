import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import duckdb
from trial import map_passages

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from query_library import passages


class CitationTests(unittest.TestCase):
    def test_split_passage(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            with closing(duckdb.connect(str(directory / "puritas.duckdb"))) as db:
                db.execute("""create table passage_map as
                  select 'book' book_id,9 old_ordinal,ordinal new_ordinal,segment old_first_segment,
                         segment old_last_segment,x new_first_segment,x new_last_segment
                  from (values (3,5,2),(1,6,1)) t(ordinal,segment,x)""")
                db.execute("""create table passages as
                  select 'book' book_id,ordinal,start_segment,body as text
                  from (values (1,1,'second'),(3,2,'first')) t(ordinal,start_segment,body)""")
            args = SimpleNamespace(db_dir=directory, book_id="book", original_ordinals=True, start=9, limit=1)
            with closing(duckdb.connect()) as db:
                result = passages(db, args)
            self.assertEqual(
                result,
                [
                    {
                        "original_ordinal": 9,
                        "current_ordinals": [3, 1],
                        "text": "first\n\nsecond",
                        "truncated": False,
                    }
                ],
            )

    def test_reject_missing_text(self):
        raw = b'<html><body><div id="docpage"><p>One</p><p>Two</p></div></body></html>'
        old = [("book:1", "book", 1, "x", "", 1, 2, "One\n\nTwo", "")]
        new = [("book:1", "book", 1, "x", "", 1, 2, "One\n\nThree", "")]
        with self.assertRaisesRegex(ValueError, "no exact destination"):
            map_passages(raw, {"kept": [1], "copies": []}, old, new)
