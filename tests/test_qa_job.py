import json
import pytest


def test_failed_browser_event_does_not_become_a_clean_run():
    import qa_jobs
    with pytest.raises(RuntimeError):
        qa_jobs.traces([{"event":"planned","total":2},{"event":"failed","message":"작업이 중단됐습니다."}])


def test_incomplete_capture_invalidates_entire_batch():
    import qa_jobs
    with pytest.raises(RuntimeError):
        qa_jobs.traces([{"event":"planned","total":2},{"event":"case","row":{"id":"001"}},
                       {"event":"done","browser_ms":10}])


def test_old_interrupted_run_and_traversal(tmp_path):
    import qa_jobs
    folder=tmp_path/"qa"/"20261228-024530-00000000"
    folder.mkdir(parents=True)
    (folder/"report.json").write_text(json.dumps(dict(id=folder.name,status="running",cases=[])))
    assert qa_jobs.load(tmp_path,folder.name)["status"]=="failed"
    with pytest.raises(FileNotFoundError):
        qa_jobs.load(tmp_path,"../not-a-report")
