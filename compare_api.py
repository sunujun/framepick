"""Views and replay of frozen local comparison runs. Never resolve paths from the manifest."""

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

import compare_boards
import compare_run as runner
import compare_store as store
from compare_jobs import installed, jobs
from compare_models import NAMES


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    models: list[str] = Field(min_length=2, max_length=len(NAMES))


class BoardSelection(Selection):
    version: str = Field(pattern=r"^[a-f0-9]{64}$")
    verified: int = Field(ge=1, le=store.MAX_SAMPLES, strict=True)


def comparison_routes(get_data):
    router = APIRouter(prefix="/api/comparisons")

    def get(run_id):
        try:
            return store.load_report(get_data(), run_id)
        except (OSError, ValueError, TypeError, KeyError):
            raise HTTPException(404, "비교 기록을 찾을 수 없습니다.") from None

    def recent():
        folder = get_data() / "comparisons"
        for path in sorted(folder.glob("*/report.json"), reverse=True):
            try:
                yield store.brief(store.load_report(get_data(), path.parent.name))
            except (OSError, KeyError, ValueError, TypeError):
                # A damaged experiment must not hide other valid ones.
                continue

    @router.get("")
    def runs():
        return {"runs": list(recent())}

    def active_id():
        if jobs.current:
            return jobs.current
        if store.runner_active(get_data()):
            return next(
                (r["id"] for r in recent() if r["status"] == "running"), None
            )
        return None

    @router.get("/active")
    def activity():
        # A completed view only needs to know when controls can be re-enabled.
        return {"active_id": active_id()}

    @router.get("/{run_id}")
    def report(run_id: str):
        view = store.expose(get(run_id))
        return {
            **view,
            "available_models": installed(),
            "can_stop": jobs.current == run_id and view["status"] == "running",
            "active_id": run_id if view["status"] == "running" else active_id(),
        }

    @router.get("/sources/boards")
    def boards():
        return {
            "boards": compare_boards.boards(get_data()),
            "available_models": installed(),
            "active_id": active_id(),
        }

    @router.post("/sources/boards/{board_id}", status_code=202)
    def from_board(board_id: int, selection: BoardSelection):
        if not 0 < board_id < 2**63:
            raise HTTPException(400, "보드를 확인하세요.")
        data = get_data()
        return start(
            data,
            selection.models,
            lambda: runner.from_board(
                data, board_id, selection.models, selection.verified, selection.version
            ),
        )

    @router.post("/{run_id}/repeat", status_code=202)
    def repeat(run_id: str, selection: Selection):
        data = get_data()
        source = get(run_id)
        return start(
            data,
            selection.models,
            lambda: runner.replay(data, source, selection.models),
        )

    def start(data, keys, create):
        try:
            key = jobs.start(data, keys, create)
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
        except OSError:
            raise HTTPException(
                409, "입력 이미지 또는 저장 공간을 확인하세요."
            ) from None
        return {"id": key, "status": "running"}

    @router.post("/{run_id}/stop")
    def stop(run_id: str):
        try:
            jobs.stop(run_id)
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
        return {"status": "stopping"}

    @router.get("/{run_id}/results.csv")
    def results(run_id: str):
        return Response(
            content=store.csv_output(get(run_id)),
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="framepick-{run_id}.csv"'
            },
        )

    @router.get("/{run_id}/images/{key}.jpg")
    def screenshot(run_id: str, key: str):
        data = get(run_id)
        sample = next((s for s in data["samples"] if s["id"] == key), None)
        missing = HTTPException(404, "원본을 찾을 수 없습니다.")
        if not sample or not store.ID.fullmatch(key):
            raise missing
        folder = get_data() / "comparisons" / run_id
        path = folder / "images" / (key + ".jpg")
        if path.is_symlink() or path.parent.is_symlink():
            raise missing
        try:
            raw = store.model_image(folder, sample)
        except (ValueError, OSError):
            raise missing from None
        return Response(content=raw, media_type="image/jpeg")

    return router
