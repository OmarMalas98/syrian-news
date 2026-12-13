# Syrian news analysis pilot

This first benchmark checks whether a local model can distinguish a review, a planned change, an unchanged fare, and an implemented change. It also checks who is named in the input and whether the evidence quote appears verbatim.

## Example comparison for readers

**بعد خفض سعر المازوت، شو صار بأجرة السرفيس؟**

- **سانا** ركّزت على توجيه الوزير بإعادة دراسة التعرفة على مستوى المحافظات. [المصدر](https://sana.sy/locals/2637514/)
- **عنب بلدي** ركّزت على نية مديرية النقل في **ريف دمشق** تخفيض التعرفة بنسبة 20%. [المصدر](https://www.enabbaladi.net/833971/)
- **الثورة** ركّزت على استمرار الأجور القائمة في **مدينة دمشق** وقت إعداد تقريرها. [المصدر](https://thawra.sy/report/بعد-انخفاض-المازوت-أجور-المواصلات-ثاب/)

**الخلاصة:** التقارير تتناول مراجعة الأسعار من زوايا مختلفة. خبر نية التخفيض في الريف لا يثبت تطبيق تسعيرة جديدة في المدينة.

## Run the benchmark

With Ollama running locally, open a terminal in this folder and run:

```powershell
python benchmark.py qwen2.5:3b qwen-results.json
python benchmark.py gemma3:1b gemma-results.json
ollama pull hf.co/IFM/Jais-3-3.7B-GGUF:Q4_K_M
python benchmark.py hf.co/IFM/Jais-3-3.7B-GGUF:Q4_K_M jais-results.json
```

The six cases include four published headlines and two synthetic colloquial posts. One headline comes from November 2025 and shows an implemented change in an earlier event. Labels are preliminary human judgments made for this pilot. Quote matching tests literal fidelity to the supplied text. Assessing whether a quote supports the conclusion still requires review. This pilot scores extraction from individual snippets. Event matching, source independence, and political framing ratings need their own labeled cases.
