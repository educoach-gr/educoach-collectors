"""python3 -m unittest collectors.test_observer"""
import datetime as dt
import unittest

from . import observer as o


class Refs(unittest.TestCase):
    def test_diavgeia_and_fek_like_the_other_collectors(self):
        self.assertEqual(o.ref_of('https://diavgeia.gov.gr/opendata/decisions/Ψ3ΘΡ46ΝΚΠΔ-5ΝΓ/document', 'x'), 'diavgeia-Ψ3ΘΡ46ΝΚΠΔ-5ΝΓ')
        self.assertEqual(o.ref_of('https://ia37rg02wpsa01.blob.core.windows.net/fek/02/2026/20260207685.pdf', 'x'), 'fek-2-2026-7685')
        self.assertEqual(o.ref_of('https://www.iky.gr/a/', 'abc'), 'observer-abc')
        self.assertEqual(o.ref_of('https://www.iky.gr/a/', ''), '')


class Filters(unittest.TestCase):
    today = dt.date(2026, 12, 20)

    def schol(self, **kw):
        x = {'status': 'open', 'deadline': '2027-02-01', 'levels': ['undergraduate'], 'provider_type': 'foundation'}
        x.update(kw)
        return o.why_not_scholarship(x, self.today)

    def test_scholarships(self):
        self.assertEqual(self.schol(), '')
        self.assertIn('too close', self.schol(deadline='2026-12-24'))
        self.assertEqual(self.schol(levels=['phd', 'postdoc']), 'PhD/postdoc only')
        self.assertIn('discount', self.schol(levels=['postgraduate'], provider_type='university'))

    def test_no_bequests_nor_origin(self):      # owner, 20/12/2026
        self.assertEqual(self.schol(provider_type='bequest'), 'a bequest')
        self.assertEqual(self.schol(criteria={'origin': {'required': True}}), 'tied to a place of origin')
        self.assertIn('surname', self.schol(criteria={'tags': ['specific_surname']}))
        self.assertEqual(self.schol(criteria={'tags': ['first_year', 'large_family']}), '')

    def test_same_call_from_two_sources(self):
        a = {'title': 'Υποτροφίες IE Foundation – Greek Talent Scholarship για Έλληνες μαθητές', 'deadline': '2027-03-31'}
        b = {'title': 'Υποτροφίες IE Foundation για προπτυχιακές σπουδές', 'deadline': '2027-03-31'}
        self.assertTrue(o.same_call(a, b))
        self.assertFalse(o.same_call(a, dict(b, deadline='2027-03-30')))

    def test_last_date_in_greek(self):
        self.assertEqual(o.last_date('διαδικτυακό συνέδριο στις 18 Δεκεμβρίου, εγγραφή έως 17 Δεκεμβρίου', 2026),
                         dt.date(2026, 12, 18))
        self.assertEqual(o.last_date('εκτός λειτουργίας έως και 4 Ιανουαρίου 2027', 2026), dt.date(2027, 1, 4))
        self.assertIsNone(o.last_date('χωρίς ημερομηνία', 2026))


if __name__ == '__main__':
    unittest.main()
