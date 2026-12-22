import copy
import json
from hashlib import sha256

import pytest
from compare_local import compare, summary


def example(tmp_path):
    label = tmp_path / "cases.json"
    label.write_text(
        json.dumps(
            [
                {
                    "id": "01",
                    "primary": "상세",
                    "alternatives": ["목록"],
                    "reason": "정보를 봅니다.",
                },
                {
                    "id": "02",
                    "primary": "편집",
                    "alternatives": [],
                    "reason": "내용을 씁니다.",
                },
            ]
        )
    )
    directory = tmp_path / "images"
    directory.mkdir()
    first = {
        "version": "old",
        "labels": sha256(label.read_bytes()).hexdigest(),
        "model": "A",
        "items": {},
    }
    for key in ("01", "02"):
        (directory / f"{key}.png").write_bytes(key.encode())
        first["items"][key] = {
            "image": "img" + key,
            "ocr": "ocr" + key,
            "elapsed_ms": 8000,
            "original": sha256(key.encode()).hexdigest(),
            "output_tokens": 300,
            "result": {"category": "목록", "purpose": "내용 확인", "findings": [{}]},
        }
    second = copy.deepcopy(first)
    second["version"] = "new"
    second["items"]["01"]["elapsed_ms"] = 4000
    second["items"]["01"]["result"].update(category="상세", model_category="목록")
    second["items"]["02"]["result"]["category"] = "편집"
    return first, second, label, directory


def test_comparison_counts_only_primary_and_keeps_original_prediction(tmp_path):
    rows = compare(*example(tmp_path))
    assert [r["primary"] for r in rows] == ["상세", "편집"]
    stats = summary(rows)
    assert (stats["before"], stats["after"], stats["raw_after"]) == (0, 2, 1)
    assert (
        stats["ms"] == [8000, 6000]
        and stats["faster"] == 1
        and stats["reduction"] == 0.25
    )


@pytest.mark.parametrize(
    "corruption",
    ["ocr", "image", "model", "labels", "extra", "cached", "original", "missing"],
)
def test_do_not_score_unpaired_or_cached_results(tmp_path, corruption):
    a, b, label, directory = example(tmp_path)
    if corruption in ("model", "labels"):
        b[corruption] = "changed"
    elif corruption == "extra":
        b["items"]["03"] = b["items"]["02"]
    elif corruption == "missing":
        a["items"].pop("01")
    elif corruption == "cached":
        b["items"]["02"]["timings"] = {"cache_n": 640}
    elif corruption == "original":
        (directory / "01.png").write_bytes(b"changed")
    else:
        b["items"]["02"][corruption] = "different"
    with pytest.raises(ValueError):
        compare(a, b, label, directory)


def test_compare_old_nine_types_with_new_tools_without_giving_credit_for_abstention(
    tmp_path,
):
    rows = compare(*example(tmp_path))
    rows[0].update(primary="도구", before="기타", after="기타", raw_after="기타")
    rows[1].update(primary="도구", before="편집", after="도구", raw_after="도구")
    normal = summary(rows)
    assert normal["before"] == 0 and "after_nine_types" not in normal
    old = summary(rows, legacy_before=True)
    assert old["before"] == 1 and old["after"] == 1
    assert old["after_nine_types"] == 2
