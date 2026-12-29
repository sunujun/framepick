"""Deterministic checks for the evidence behind local visual reviews."""

import io
import json

import pytest
from PIL import Image, ImageDraw

import visual_diff
import visual_review as review


def encode(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def view(color="#185394", offset=0):
    img = Image.new("RGB", (340, 300), "white")
    draw = ImageDraw.Draw(img)
    for x in (22, 32, 39, 49, 61):
        draw.rectangle((x + offset, 74, x + offset + 4, 90), fill=color)
    return img


def response(votes):
    return {"choices": [{"message": {"content": json.dumps(votes)}}]}


@pytest.fixture
def judge(monkeypatch):
    monkeypatch.setattr(review, "status", lambda: {"ready": True})
    monkeypatch.setattr(review.vision, "_vision", lambda image: ([], [], False))
    calls = []

    def run(requests):
        calls.extend(requests)
        return [
            response(
                dict.fromkeys(
                    q["response_format"]["json_schema"]["schema"]["required"], "same"
                )
            )
            for q in requests
        ]

    monkeypatch.setattr(review.vl_engine, "review_batches", run)
    return calls


def compare(first, second, details=None, masks=None):
    ref, actual = map(encode, (first, second))
    masks = masks or []
    report, _ = visual_diff.compare(ref, actual, masks)
    return review.analyze(
        ref,
        actual,
        report,
        details or {"elements": []},
        {"threshold": 26, "masks": masks},
    )


def test_matching_view_skips_ocr_and_model(judge, monkeypatch):
    monkeypatch.setattr(
        review,
        "status",
        lambda: {"ready": False, "message": "로컬 AI가 꺼져 있습니다."},
    )
    result = compare(view(), view())
    assert result["items"] == [] and not judge
    with pytest.raises(RuntimeError):
        compare(view(), view("#942510"))


def test_measured_alignment_overrides_same_vote_without_guessing_style(judge):
    details = {
        "elements": [
            {
                "x": 14,
                "y": 65,
                "w": 90,
                "h": 30,
                "label": "가격",
                "padding": "0px 0px 0px 12px",
                "gap": "normal",
            }
        ]
    }
    result = compare(view(), view(offset=12), details)
    item = result["items"][0]
    assert (item["category"], item["modelVote"]) == ("design", "same")
    assert "오른쪽으로 12px" in item["reason"]
    assert "padding-left" in item["suggestion"]
    assert "12px" in item["css"]
    assert len(judge) == 1
    manual = compare(view(), view(offset=12))["items"][0]
    assert manual["category"] == "design" and not manual["css"]


def test_same_shape_different_ink_and_rendered_css(judge):
    details = {
        "elements": [
            {
                "x": 10,
                "y": 65,
                "w": 100,
                "h": 30,
                "label": "뉴스",
                "color": "rgb(147, 19, 50)",
            }
        ]
    }
    item = compare(view(), view("#931332"), details)["items"][0]
    assert item["category"] == "design"
    assert "#185394" in item["reason"] and "#931332" in item["reason"]
    assert "color:" in item["css"]


@pytest.mark.parametrize(
    "issue", [{"blocked": 1}, {"unstable": [{"x": 11, "y": 70, "w": 70, "h": 50}]}]
)
def test_incomplete_capture_cannot_yield_design_fix(judge, issue):
    item = compare(view(), view("#931332"), {"elements": [], **issue})["items"][0]
    assert item["category"] == "uncertain" and not item["css"]


def test_no_mask_content_in_contact_sheet(judge):
    ref, live = view(), view("#931332")
    for img in (ref, live):
        ImageDraw.Draw(img).rectangle((22, 94, 40, 98), fill="#FF0011")
    settings = {"masks": [{"x": 22, "y": 94, "w": 19, "h": 5}], "threshold": 26}
    report, _ = visual_diff.compare(encode(ref), encode(live), settings["masks"])
    row = next(
        review._rows(encode(ref), encode(live), report, {"elements": []}, settings)
    )
    for crop in row["images"]:
        assert (255, 0, 17) not in set(crop.get_flattened_data())
        assert (202, 202, 202) in set(crop.get_flattened_data())


def test_bounded_sheet_and_keyed_output(judge):
    ref = Image.new("RGB", (340, 300), "white")
    live = ref.copy()
    for i in range(8):
        ImageDraw.Draw(live).rectangle(
            (20, 20 + i * 30, 60, 34 + i * 30), fill="#234259"
        )
    result = compare(ref, live)
    assert result["calls"] == len(judge) == 2
    assert [r["region"] for r in result["items"]] == list(range(1, 9))
    assert review._parse(response({"row2": "color", "row1": "same"}), 2) == [
        "same",
        "color",
    ]


@pytest.mark.parametrize(
    "payload",
    [{}, {"row1": "script"}, {"row2": "value"}, {"row1": "value", "extra": "test"}],
)
def test_invalid_or_missing_votes_are_not_cached_as_good_predictions(payload):
    with pytest.raises(RuntimeError):
        review._parse(response(payload), 1)


def test_time_and_date_are_matched_by_unit():
    assert review._changed_value(["12월 12일 9건", "12월 13일 9건"]) == (
        "12월 12일",
        "12월 13일",
    )
    assert review._changed_value(["16.5 ms", "19.6 ms"]) == ("16.5 ms", "19.6 ms")
    assert review._changed_value(["정확도 85%", "평균 25 ms"]) is None


def test_ocr_never_joins_left_and_right_versions(monkeypatch):
    row = {"images": [view(), view()], "target": (0, 0, 340, 300)}
    sheet = review._sheet([row])

    def read_sides(image):
        assert image.size == (review.SIDE, 2 * review.ROW)
        return (
            [],
            [
                {"text": "v2.3.8", "x": 0.38, "y": 0.2, "w": 0.19, "h": 0.08},
                {"text": "v2.3.9", "x": 0.38, "y": 0.7, "w": 0.19, "h": 0.08},
            ],
            True,
        )

    monkeypatch.setattr(review.vision, "_vision", read_sides)
    review._texts(sheet, [row])
    assert row["texts"] == ["v2.3.8", "v2.3.9"]
    assert review._changed_value(["9kb", "12kb"]) == ("9kb", "12kb")


@pytest.mark.parametrize("added", [False, True])
def test_underline_does_not_turn_link_text_invisible(added, judge):
    original = view()
    decorated = original.copy()
    ImageDraw.Draw(decorated).line((22, 93, 65, 93), fill="#185394")
    element = {
        "tag": "a",
        "label": "알림",
        "x": 21,
        "y": 70,
        "w": 48,
        "h": 26,
        "color": "rgb(24, 83, 148)",
        "textDecorationLine": "underline" if added else "none",
    }
    ref, live = (original, decorated) if added else (decorated, original)
    result = compare(ref, live, {"elements": [element]})["items"][0]
    assert result["category"] == "design"
    assert result["patch"] == {
        "property": "text-decoration-line",
        "value": "none" if added else "underline",
    }
    assert "patch" not in compare(ref, live)["items"][0]


def test_centered_padding_and_explicit_translation_take_priority():
    centered = {"textAlign": "center", "padding": "0px 0px 0px 19px"}
    assert review._move_advice(centered, 10, 0)[2] == {
        "property": "padding-left",
        "value": "0px",
    }
    offset = {**centered, "translate": "10px"}
    assert review._move_advice(offset, 10, 0)[2] == {
        "property": "translate",
        "value": "0px 0px",
    }
    assert review._move_advice({}, 0, 10)[2] is None


def neighbor(x, y, dx=0, dy=0):
    return {
        "area": {"x": x, "y": y, "w": 65, "h": 13},
        "measurement": {
            "shift": (dx, dy),
            "same": 0.97 if not dy else 0.1,
            "best": 0.99,
            "density": 0.18,
            "colors": None,
        },
    }


def test_number_reflow_requires_dom_support_and_preserves_real_color_change():
    count = neighbor(20, 50)
    count.update({"texts": ["9건", "12건"], "element": {"label": "13건"}})
    rows = [count, neighbor(140, 51), neighbor(140, 115), neighbor(240, 50)]
    independent = {"property": "color", "value": "#387241"}
    items = [
        {"region": 1, "category": "data", "aspect": "표시값"},
        {"region": 2, "category": "render", "aspect": "윤곽"},
        {"region": 3, "category": "render", "aspect": "윤곽"},
        {"region": 4, "category": "design", "aspect": "글자색", "patch": independent},
    ]
    review._relate(rows, items)
    assert items[1]["category"] == "render"
    count["element"]["label"] = "총 12건"
    review._relate(rows, items)
    assert items[1]["category"] == "data" and items[1]["targetRegion"] == 1
    assert items[2]["category"] == "render"
    assert items[3]["category"] == "design" and items[3]["patch"] == independent


def test_upstream_font_only_suggested_for_shared_downstream_motion():
    heading = neighbor(12, 30)
    heading["measurement"]["ink"] = ((48, 12), (64, 16))
    rows = [heading, neighbor(20, 72, 0, 6), neighbor(40, 112, 0, 6)]
    size = review._font_patch({"fontSize": "20px"}, 48, 64)
    items = [
        {
            "region": 1,
            "category": "design",
            "aspect": "글자 크기",
            "css": "font-size: 20px",
            "patch": size,
        },
        {"region": 2, "category": "design", "aspect": "위치"},
        {"region": 3, "category": "design", "aspect": "위치"},
    ]
    review._relate(rows[:2], items[:2])
    assert "patch" not in items[1]
    review._relate(rows, items)
    assert items[1]["targetRegion"] == items[2]["targetRegion"] == 1
    assert items[1]["patch"] == {"property": "font-size", "value": "15px"}


def test_same_number_different_product_needs_matching_live_text():
    row = {
        "texts": ["Build B128 available", "Build HX128 available"],
        "element": {"label": "Build HX128 available"},
    }
    assert review._token_replacement(row)
    row["element"]["label"] = "Build B128 available"
    assert not review._token_replacement(row)
    row["texts"] = ["2026", "B128"]
    assert not review._token_replacement(row)


def test_partial_font_change_needs_one_explanatory_child():
    row = neighbor(20, 50)
    row["element"] = {
        "tag": "h4",
        "label": "Export profile",
        "fontSize": "20px",
        "w": 240,
        "textAlign": "center",
    }
    row["texts"] = ["Export profile", "Export profile"]
    row["measurement"].update(
        {"shift": (5, 0), "ink": ((128, 20), (118, 20)), "best": 0.78, "same": 0.32}
    )
    leaf = {
        "tag": "span",
        "x": 40,
        "y": 48,
        "w": 40,
        "h": 23,
        "label": "profile",
        "fontSize": "16px",
    }
    assert review._inline_size(row, {"elements": [leaf]}) == leaf
    assert review._inline_size(row, {"elements": [leaf, leaf.copy()]}) is None
    leaf["fontSize"] = "19px"
    assert review._inline_size(row, {"elements": [leaf]}) is None


def test_casing_requires_label_support_and_no_css_transform():
    row = {
        "texts": ["Editing profiles", "Editing Profiles"],
        "element": {"label": "Editing Profiles"},
    }
    assert review._case_edit(row) == ("profiles", "Profiles")
    row["element"]["textTransform"] = "capitalize"
    assert review._case_edit(row) is None
    row["element"] = {"label": "Editing projects"}
    assert review._case_edit(row) is None


def test_modern_color_link_requires_an_actual_underline():
    row = neighbor(30, 85)
    row["area"]["h"] = 1
    row["element"] = {
        "tag": "a",
        "textDecorationLine": "underline",
        "color": "oklch(0.4 0.1 200)",
        "y": 70,
        "h": 20,
    }
    row["measurement"].update(
        {"density": 0.91, "colors": ("#FFFFFF", "#1F2345"), "ink": ((2, 1), (60, 1))}
    )
    row["texts"] = ["Details", "Details"]
    assert review._decoration(row) == "none"
    row["element"]["textDecorationLine"] = "none"
    assert review._decoration(row) is None
