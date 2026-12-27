import unittest
from scripts.prepare_nuclear_submarine_release import dates,theme_block

class NuclearReleaseDatesTest(unittest.TestCase):
    def test_dates_follow_new_opinion_threshold(self):
        self.assertEqual(dates('2026-12-28',166),('2026-12-28','2027-01-04'))
        self.assertEqual(dates('2026-12-28',49),('2026-12-28','2027-01-11'))
        with self.assertRaises(ValueError):dates('not-a-date',166)
    def test_update_only_requested_theme(self):
        source='themes:\n  nuclear-submarine:\n    published: todo\n  other:\n    collect_at: 2026-01-01\n'
        out=theme_block(source,'2026-12-28','2027-01-04')
        self.assertIn('    collect_at: 2027-01-04',out)
        self.assertIn('  other:\n    collect_at: 2026-01-01',out)
        self.assertIn('    published: todo',out)

if __name__=='__main__':unittest.main()
