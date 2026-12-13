import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
STAGES = {
    "review": "دراسة التعرفة أو طلب مراجعتها، دون إعلان خطة خفض محددة",
    "planned": "نية أو توقع أو إشاعة بتخفيض مستقبلي",
    "unchanged": "الأجرة الحالية لم تتغير بحسب النص",
    "implemented": "بدأ بالفعل تطبيق تعرفة جديدة",
}
VOICES = {
    "official": "مسؤول أو جهة رسمية مذكورة كمصدر أو صاحبة الإجراء الأساسي",
    "rider": "راكب يصف ما حدث معه شخصياً",
    "unattributed": "الخبر أو الادعاء بلا مصدر محدد في المقطع",
}
SCHEMA = {
    "type": "object",
    "properties": {
        "stage": {"enum": list(STAGES)},
        "voice": {"enum": list(VOICES)},
        "quote": {"type": "string"},
    },
    "required": ["stage", "voice", "quote"],
    "additionalProperties": False,
}


def evaluate(model, case):
    prompt = (
        "حلل المقطع العربي أدناه بحسب ما يذكره فقط. "
        "اختر المرحلة الحالية ومصدر الخبر الأساسي. "
        "اقتبس عبارة حرفية متصلة من المقطع تدعم المرحلة. "
        "لا تضف معلومات أخرى. أعد JSON فقط.\n"
        f"stage: {json.dumps(STAGES, ensure_ascii=False)}\n"
        f"voice: {json.dumps(VOICES, ensure_ascii=False)}\n"
        f"المقطع: {case['text']}"
    )
    request = Request(
        "http://127.0.0.1:11434/api/chat",
        data=json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "format": SCHEMA,
            "stream": False,
            "options": {"temperature": 0, "seed": 42, "num_ctx": 2048},
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=90) as response:
        answer = json.load(response)["message"]["content"]
    result = json.loads(answer)
    quote = result.get("quote", "").strip()
    return {
        "id": case["id"],
        "expected": {key: case[key] for key in ("stage", "voice")},
        "answer": result,
        "stage_correct": result.get("stage") == case["stage"],
        "voice_correct": result.get("voice") == case["voice"],
        # AICODE-NOTE: A substring check verifies fidelity. A reviewer still
        # needs to assess whether the quote actually supports the observation.
        "quote_in_input": bool(quote) and quote in case["text"],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    results = []
    for case in cases:
        try:
            result = evaluate(args.model, case)
        except (OSError, ValueError, KeyError, TypeError) as error:
            result = {"id": case["id"], "error": str(error)}
        results.append(result)
        print(json.dumps(result, ensure_ascii=True), flush=True)

    summary = {
        metric: sum(row.get(metric, False) for row in results)
        for metric in ("stage_correct", "voice_correct", "quote_in_input")
    }
    report = {"model": args.model, "total": len(cases), **summary, "cases": results}
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"total": len(cases), **summary}))
    if any("error" in result for result in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
