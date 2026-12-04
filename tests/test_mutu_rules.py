import importlib.util
import pathlib
import unittest

path=pathlib.Path(__file__).resolve().parents[1]/'custom_addons/mutu_design/models/rules.py'
spec=importlib.util.spec_from_file_location('mutu_rules',path)
rules=importlib.util.module_from_spec(spec); spec.loader.exec_module(rules)

class TestRules(unittest.TestCase):
    def test_new_round_below_limit(self): self.assertEqual(rules.new_round_state(1,2),'active')
    def test_boundary_pending(self): self.assertEqual(rules.new_round_state(2,2),'pending')
    def test_zero_limit(self): self.assertEqual(rules.new_round_state(0,0),'pending')
    def test_negative_invalid(self):
        with self.assertRaises(ValueError): rules.new_round_state(-1,2)
    def test_remaining_never_negative(self): self.assertEqual(rules.remaining(4,2),0)
    def test_start_allowed(self): self.assertTrue(rules.can_update_status('queue','work',True,True,False))
    def test_unauthorized(self): self.assertFalse(rules.can_update_status('queue','work',False,True,False))
    def test_missing_terms(self): self.assertFalse(rules.can_update_status('queue','work',True,False,False))
    def test_pending_not_bypassed(self): self.assertFalse(rules.can_update_status('pending','work',True,True,True))
    def test_approval_not_manually_set(self): self.assertFalse(rules.can_update_status('work','approved',True,True,True))
    def test_review_requires_uploaded_version(self): self.assertFalse(rules.can_update_status('review','review',True,True,False))
    def test_reporting_buckets(self):
        self.assertEqual([rules.status_bucket(s) for s in ['brief','queue','work','review','revision','pending','approved']],['Belum dikerjakan','Belum dikerjakan','Sedang dikerjakan','Sedang dikerjakan','Sedang dikerjakan','Sedang dikerjakan','Selesai'])

if __name__=='__main__': unittest.main()
