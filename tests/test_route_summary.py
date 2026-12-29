"""A combined report must use event counts, deduplicated projects and actual elapsed time."""
import pytest


def cohort(project, alerts, verified, pos, tp, negatives, fp):
    generated=len(alerts)
    method=dict(count=pos+negatives, positives=pos,negatives=negatives,
                tp=tp,fp=fp,generated=generated,verified=verified,
                total_ms=510.24,end_to_end_ms=730.15,review_ms=65.02,unresolved=1,suppressed=1)
    return dict(cases=[dict(project=project)]*method["count"], summary=dict(agent=method,previous=method))


def test_independent_cohorts_use_counts_instead_of_mean_of_rates():
    from evaluation.route_summary import pool
    data=pool([cohort("A",[],0,2,0,6,0),cohort("B",[1,2,3],2,3,2,2,1)])
    assert data["agent"]["recall"]==40 and data["agent"]["fpr"]==12.5
    assert data["agent"]["reproduction_rate"]==66.67
    assert data["agent"]["total_ms"]==1020.48 and data["agent"]["end_to_end_ms"]==1460.30
    assert data["agent"]["mean_ms"]==78.5


def test_disallow_overlapping_projects_and_no_fake_percentage():
    from evaluation.route_summary import pool
    a=cohort("A",[],0,2,0,6,0)
    assert pool([a])["agent"]["reproduction_rate"] is None
    with pytest.raises(ValueError):
        pool([a,a])
