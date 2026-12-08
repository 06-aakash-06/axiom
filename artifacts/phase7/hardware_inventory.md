# Phase 7 hardware and runtime inventory

**Observed:** 2026-12-08, before Phase 7 inference. Inventory commands and local model metadata were read-only.

| Item | Observed value |
|---|---|
| Mac | MacBook Pro, Mac14,10 |
| CPU | Apple M2 Pro, 12 logical CPU cores reported by `sysctl` |
| GPU | 19-core Apple GPU; Metal 4 available |
| Memory | 16 GiB unified physical memory |
| Storage | 926 GiB APFS Data volume; 178 GiB available at inspection |
| OS | macOS 27.2 |
| Local runtime | Ollama 0.33.0; daemon listening on loopback |
| Runtime state | No model resident at inspection (`ollama ps` empty) |
| Existing Axiom provider | Local Ollama only; factual and investigation workflows inject `Ollama(model)` through the same proposal interface |
| Existing app generation settings | JSON Schema format, temperature 0, seed 719, 180 output tokens, context 4096; local HTTP timeout 180 seconds |

Six local tags were installed before this phase. Names, on-disk blob sizes, digests, parameter counts, quantization, upstream maximum context and Modelfile context are in [installed_models.json](installed_models.json). No serial numbers, device UUIDs, account names or credentials were collected.

## Practical capacity

The largest existing weights are approximately 4.9 GB. The 16 GiB unified-memory host can run a single 3–8B Q4 model at Axiom's 4096-token context while leaving working memory for macOS and SQLite. Larger 12–14B models would leave little headroom once runtime buffers and the OS are counted; 20B–27B Q4 weights do not fit comfortably alongside the OS. They were excluded instead of forcing memory pressure or swap. Models are loaded and evaluated sequentially; the process is stopped between candidates.

Four additional official Ollama tags were pulled serially. Their exact combined blob size is 18,326,658,059 bytes; after pulls, `df -h .` reported 161 GiB free, down from the pre-pull 178 GiB. No existing model was removed. Exact digests, quantization and context metadata are in [the runtime lock](stage-a-runtime-lock.json), and pull logs/timings are recorded in [downloads.json](downloads.json). Qwen3's pull duration was not measured; the other three measured 76.09 s, 175.78 s and 141.25 s.

## Reproduction commands

```sh
system_profiler SPHardwareDataType SPDisplaysDataType
sw_vers
sysctl -n hw.memsize hw.logicalcpu
df -h .
ollama --version
ollama list
ollama ps
ollama show --verbose MODEL_TAG
```
