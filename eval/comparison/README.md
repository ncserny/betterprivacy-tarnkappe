# Four-language detector smoke test

48 short fictional prompts, 12 per language, with 14 annotated spans and two negative prompts per language. Exact type and Unicode boundaries must match. Only PERSON, LOCATION, ORG and EMAIL count. The examples share templates across languages. This small, public regression set cannot establish a general accuracy ranking or a release threshold. For example, Tarnkappe also marked the German verb “Buche” as a location.

## Independent runs by language · 20 December 2026

Each row starts a fresh process. Peak RSS includes model loading and runtime allocations. Presidio loads all four spaCy pipelines in each process, reflecting a multilingual service. Timing includes only warmed predictions. The shared CPU, implementation differences and tiny sample count limit comparisons. Repeated trials can produce different medians.

| Detector | Language | Precision | Recall | F1 | Median ms | Peak RSS MiB |
|---|---|---:|---:|---:|---:|---:|
| Tarnkappe | en | 1.000 | 1.000 | 1.000 | 5.76 | 191.9 |
| Tarnkappe | de | 0.933 | 1.000 | 0.966 | 1.30 | 191.0 |
| Tarnkappe | fr | 1.000 | 1.000 | 1.000 | 2.65 | 191.0 |
| Tarnkappe | es | 0.929 | 0.929 | 0.929 | 1.34 | 190.8 |
| GLiNER | en | 1.000 | 0.929 | 0.963 | 453.46 | 2745.1 |
| GLiNER | de | 0.917 | 0.786 | 0.846 | 435.04 | 2745.3 |
| GLiNER | fr | 0.929 | 0.929 | 0.929 | 428.30 | 2744.9 |
| GLiNER | es | 0.917 | 0.786 | 0.846 | 423.61 | 2745.4 |
| Presidio | en | 0.923 | 0.857 | 0.889 | 11.63 | 791.2 |
| Presidio | de | 0.650 | 0.929 | 0.765 | 8.66 | 789.7 |
| Presidio | fr | 0.750 | 0.857 | 0.800 | 14.50 | 789.6 |
| Presidio | es | 0.765 | 0.929 | 0.839 | 12.46 | 789.5 |

For a candidate, repeat the same loop with the new model directory and the candidate engine. Record the model revision and rerun the baselines on the same host. The new model is still pending.

```sh
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
for lang in en de fr es; do
  python eval/comparison/run.py current --lang "$lang" --binary rust/target/release/tarnkappe --model rust/target/model
  python eval/comparison/run.py presidio --lang "$lang"
  python eval/comparison/run.py gliner --lang "$lang"
done
```

## Original combined run used in the portal demo

| Detector | Language | Precision | Recall | F1 | Median ms | Peak MiB per process |
|---|---|---:|---:|---:|---:|---:|
| Tarnkappe | en | 1.000 | 1.000 | 1.000 | 2.84 | 190.5 |
| Tarnkappe | de | 0.933 | 1.000 | 0.966 | 3.42 | 190.5 |
| Tarnkappe | fr | 1.000 | 1.000 | 1.000 | 4.44 | 190.5 |
| Tarnkappe | es | 0.929 | 0.929 | 0.929 | 2.75 | 190.5 |
| GLiNER | en | 1.000 | 0.929 | 0.963 | 466.55 | 2798.5 |
| GLiNER | de | 0.917 | 0.786 | 0.846 | 456.20 | 2798.5 |
| GLiNER | fr | 0.929 | 0.929 | 0.929 | 454.58 | 2798.5 |
| GLiNER | es | 0.917 | 0.786 | 0.846 | 448.45 | 2798.5 |
| Presidio | en | 0.923 | 0.857 | 0.889 | 13.44 | 860.1 |
| Presidio | de | 0.650 | 0.929 | 0.765 | 14.80 | 860.1 |
| Presidio | fr | 0.750 | 0.857 | 0.800 | 7.97 | 860.1 |
| Presidio | es | 0.765 | 0.929 | 0.839 | 10.85 | 860.1 |

## Reproduce

Linux on a shared AMD EPYC CPU. One warm-up per language, one timed call per prompt. Local Rust uses a persistent stdio MCP child and includes JSON overhead. Python uses in-process calls. Peak RSS covers all languages together, including all four spaCy pipelines for Presidio. The trials exclude network and model startup from latency. They do not measure hosted API performance.

Use the [Rust build instructions](../../rust/) with the ONNX Runtime shared library alongside the model. The tested tagger SHA-256 was `bc9d144d1a0993d6e712e7d91a2c59f893b84b1d5248c7377992553075ec0930`. Use a Python environment with gliner 0.2.30, torch 2.8.0 CPU, transformers 4.57.6, protobuf, sentencepiece, presidio-analyzer 2.2.366 and spaCy 3.8.21. Install version 3.8.0 of en_core_web_sm, de_core_news_sm, fr_core_news_sm and es_core_news_sm. GLiNER uses urchade/gliner_multi_pii-v1 at the revision in run.py with microsoft/mdeberta-v3-base tokenizer and threshold 0.5. Tokenizer conversion warned about byte fallback, which may affect unusual characters.

```sh
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python eval/comparison/run.py current --binary rust/target/release/tarnkappe --model rust/target/model
python eval/comparison/run.py presidio
python eval/comparison/run.py gliner
# After staging a compatible replacement model and runtime
python eval/comparison/run.py candidate --binary rust/target/release/tarnkappe --model "$CANDIDATE_DIR"
```

Record the candidate revision separately. No retrained candidate is included here.
