"""Separate requested input events from their expected effects, before grounding."""
import re

KEYS = ("Escape", "ArrowDown", "ArrowUp", "ArrowRight", "ArrowLeft", "Tab", "Shift+Tab", "Home", "End")
MAX_STEPS = 6
_EXPECT = re.compile(r"\b(?:should|must|expect(?:ed)?|verify|check (?:that|whether)|ensure)\b|"
                     r"야 (?:합니다|함|해요)|확인|기대|되어야", re.I)
_CLICK = r"click|tap|select|open|choose|activate"
_KEY = r"press|hit"
_VERB = f"(?:{_CLICK}|{_KEY})"
_SEP = re.compile(r"(?:[.,;]\s+(?:(?:and )?then |and )?|\s+(?:and then|and|then)\s+)"
                  r"(?=" + _VERB + r"\s+)", re.I)
_KEY_NAMES = {key.casefold():key for key in KEYS} | {"esc":"Escape"}
_REPEAT = {"once":1, "twice":2, "three times":3}


def clauses(goal):
    """Leave free-form tasks intact if there is no clear sentence boundary."""
    parts = re.split(r'(?<=[.!?。])\s+|\n+', goal.strip())
    for i, part in enumerate(parts[1:],1):
        if _EXPECT.search(part):
            return " ".join(parts[:i]), " ".join(parts[i:])
    return goal, ""


def instructions(text):
    """Bind explicit imperative clauses to slots, never infer an input from an assertion.

    Free-form goals and other languages go to the full Qwen planner. The returned
    labels are descriptions only. A live screen and a model choice are still required.
    """
    result = []
    if _EXPECT.search(text):
        return None
    if re.search("[가-힣]",text) and not re.match(_VERB+r"\s+",text,re.I):
        return _quoted_korean(text)
    for part in _SEP.split(text.strip().rstrip(".!?")):
        verb, _, label = part.partition(" ")
        verb = verb.casefold()
        if re.fullmatch(_KEY,verb):
            key = re.fullmatch(r"(?:the )?([\w+]+)(?: key)?(?: (once|twice|three times|\d+ times))?",
                               label.strip(), re.I)
            if not key or key[1].casefold() not in _KEY_NAMES:
                return None
            suffix = (key[2] or "once").casefold()
            count = _REPEAT.get(suffix) or int(suffix.partition(" ")[0])
            if not 1 <= count <= MAX_STEPS:
                raise ValueError("한 번에 최대 6단계까지 탐색할 수 있습니다.")
            result.extend([_KEY_NAMES[key[1].casefold()]] * count)
        elif (re.fullmatch(_CLICK,verb) and 1<=len(label.strip())<=70
              and not re.search(r"\b(?:and|then)\s+(?:fill|type|write|scroll|drag|swipe)\b",label,re.I)):
            label = label.strip()
            # "Click Tab" is a button label, not a keyboard instruction.
            result.append("Click "+label if label.casefold() in _KEY_NAMES else label)
        else:
            return None
    if len(result)>MAX_STEPS:
        raise ValueError("한 번에 최대 6단계까지 탐색할 수 있습니다.")
    return result or None


def _quoted_korean(text):
    """Support quoted button names and keyboard instructions without translating labels."""
    parts = re.split(r"(?:하고|누르고|한 뒤|누른 뒤|한 다음|누른 다음)[, ]+",text.strip().rstrip(".!"))
    events = []
    for part in parts:
        button = re.fullmatch(r"""["“‘']([^"”’']{1,64})["”’'](?:\s*(?:버튼|링크|메뉴))?[을를]?\s*(?:클릭|선택|탭|클릭하세요|누르세요|눌러 주세요)?""",part)
        key = re.fullmatch(r"([a-zA-Z+]+)(?:\s*키)?[을를]?\s*(?:(한|두|세)\s*번)?\s*(?:누르세요|눌러 주세요|누릅니다)?",part)
        if button:
            label = button[1].strip()
            events.append("Click "+label if label.casefold() in _KEY_NAMES else label)
        elif key and key[1].casefold() in _KEY_NAMES:
            events.extend([_KEY_NAMES[key[1].casefold()]]*{"두":2,"세":3}.get(key[2],1))
        else:
            return None
    if len(events)>MAX_STEPS:
        raise ValueError("한 번에 최대 6단계까지 탐색할 수 있습니다.")
    return events or None
