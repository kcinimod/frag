# Live question interpretation check (#186)

The 12 held-back cases specify an expected request or clarification before
scoring. Both models ran locally on llama.cpp `b6500-a7a98e0f` with a
4,096-token context, temperature 0, and seed 42. The scorer checked the
interpreted fields before any filing search.

| Local model | Exact matches | Observed misses |
| --- | --- | --- |
| Qwen2.5-0.5B-Instruct Q4_K_M | 4 of 12 | Issuer, growth conditions, and quarterly, multiple-issuer, and dollar-change scope |
| Qwen3-4B-Instruct-2507 Q4_K_M | 12 of 12 | None in the held-back set |

The question model can use a separate loopback endpoint. These settings apply
to the shell that launches the CLI or browser server. The original filing
answer planner has its own existing endpoint.

```powershell
$env:FRAG_QUESTION_MODEL_PORT = '18089'
$env:FRAG_QUESTION_MODEL_ALIAS = 'frag-qwen3-4b'
```

The 4B server in the integration checkout used the preserved model in the
parent project and the runtime command below. The scored diagnostic sent the
original client's default request alias to the isolated 4B server. The
configured CLI check sent `frag-qwen3-4b` and saved that alias for replay.

```powershell
& ../../.frag-model/runtime/llama-server.exe --offline --model ../../.frag-model/challengers/Qwen3-4B-Instruct-2507-Q4_K_M.gguf --alias frag-qwen3-4b --host 127.0.0.1 --port 18089 --ctx-size 4096 --threads 4 --n-gpu-layers 0 --parallel 1 --log-disable
```

[Default 0.5B requests and replies](held-default.json.gz) · [4B requests and replies](held-4b.json.gz)

From the integration checkout, replay the recorded interpretations with the
locked Python environment. The replay makes no requests to the model or EDGAR.
This command uses the existing sibling worktree's Python environment.

```powershell
$env:PYTHONPATH = 'src'
../issues-180-181-integration/.venv/Scripts/python.exe -B artifacts/phase06/question-interpretation/replay.py
../issues-180-181-integration/.venv/Scripts/python.exe -B artifacts/phase06/question-interpretation/replay.py held-4b.json.gz
```

All 12 interpretations reproduced. The separate live NVIDIA check ran through
the collection API with the model and an empty source store. It selected SEC
accession `0001045810-23-000017`, returned USD 26,974,000,000 with five original
citations, and reused the same source when EDGAR requests were blocked.
