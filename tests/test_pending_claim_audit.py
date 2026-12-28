import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import public_registry_common as registry

class PendingClaimAuditTest(unittest.TestCase):
    def test_absent_is_not_started_and_incomplete_result_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(registry,'ROOT',Path(tmp)):
            self.assertEqual(registry.build_claim_verification('nuclear-submarine')['status'],'not_started')
            p=Path(tmp)/'scripts/nuclear_submarine_fact_checks.py';p.parent.mkdir();p.write_text('FACT_CHECKS = []\n')
            with self.assertRaises(registry.RegistryError):
                registry.build_claim_verification('nuclear-submarine')

if __name__=='__main__':unittest.main()
