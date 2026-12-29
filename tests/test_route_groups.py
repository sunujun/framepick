from evaluation import route_benchmark as b
import pytest


def test_disjoint_inputs_and_reference_for_each_held_out_split():
    assert b.corpus(False)==('fgh',b.WORK/'reference.json')
    assert b.corpus(True)==('ij',b.WORK/'holdout.json')
    assert b.corpus(False,additional=True)==('klm',b.WORK/'additional.json')
    with pytest.raises(ValueError):
        b.corpus(True,additional=True)
