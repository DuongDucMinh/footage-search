import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('controlled_review', Path(__file__).resolve().parents[1] / 'scripts/golden_v4_controlled_review.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_controlled_cases_require_explicit_human_approval():
    manifest = {'cases': [{'id': 'q1--v', 'query': 'áo trắng'}, {'id': 'q2--v', 'query': 'đi qua'}]}
    reviewed = [{'query_id': 'q1', 'reviewed_by': 'human', 'handling': 'supported', 'criteria': [['áo trắng', 'white shirt']]},
                {'query_id': 'q2', 'reviewed_by': 'human', 'handling': 'needs_clarification', 'criteria': [['đi qua', 'walk']]}]
    cases = mod.controlled_manifest(manifest, reviewed)['cases']
    assert len(cases) == 1 and cases[0]['criteria'] == [['áo trắng', 'white shirt']]
    reviewed[0]['reviewed_by'] = ''
    with pytest.raises(ValueError):
        mod.controlled_manifest(manifest, reviewed)
