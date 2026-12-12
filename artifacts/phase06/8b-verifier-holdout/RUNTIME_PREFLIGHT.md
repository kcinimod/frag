# Laptop startup check for #180

The RTX 5060 Laptop GPU reported 8,151 MiB total and 7,899 MiB free. The retained #169 startup logs report 3,829.66 MiB of Vulkan model, KV and compute buffers for 4B and 5,912.09 MiB for 8B. Their combined 9,741.75 MiB exceeds the available memory. The proposed freeze puts the shared 4B upstream model on CPU and each arm's disclosure verifier on Vulkan1.

Run from the isolated integration checkout in Windows PowerShell. Set `$modelRoot` to the checkout containing `.frag-model/challengers` and `build/llama-b6500-vulkan`.

```powershell
uv sync --locked --extra disclosure-review --offline
if ($LASTEXITCODE -ne 0) { throw 'Installing the locked environment failed.' }
$modelRoot = '../..'
$out = Join-Path build ('issue180-runtime-' + [guid]::NewGuid())
.venv/Scripts/python.exe -B scripts/preflight_8b_verifier_runtime.py --runtime-root $modelRoot $out
if ($LASTEXITCODE -ne 0) { throw 'The runtime startup check failed.' }
```

The check verifies the pinned settings archive, runtime binaries and both weight files. It starts and stops each pair in turn, checks loopback health and model identity, and records the exact server commands and logs in `$out`. It sends no prompts and reads no holdout inputs.

| Proposed arm | Upstream startup | Verifier startup | Result |
| --- | ---: | ---: | --- |
| 4B baseline | 4.93 s | 4.41 s | Both ready |
| 8B candidate | 3.10 s | 8.84 s | Both ready |

These are readiness measurements from the startup check. The approved experiment reports live lookup latency separately from startup, without a latency threshold.
