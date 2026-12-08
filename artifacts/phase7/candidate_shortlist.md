# Phase 7 candidate shortlist

The first comparison uses seven named Ollama configurations: three existing base models and four new official models, spanning Qwen, Llama, Phi, Mistral and Gemma. Each is loaded sequentially and receives the same prompts through Axiom's existing `Ollama.propose` adapter. There is no production default change.

| Model | State / planned role | Size, context, quantization | License / basis | Exclusion or selection note |
|---|---|---|---|---|
| `qwen2.5:7b-instruct-q4_K_M` | Installed; production baseline | 7.6B, 4.68 GB, 32K context, Q4_K_M | Qwen official model family; Ollama library | Required baseline. |
| `llama3.2:3b` | Installed; small comparison | 3.2B, 2.02 GB, 128K, Q4_K_M | Meta Llama community license | Small practical local model; prior Phase 4/5 observations are not current-comparable. |
| `llama3.1:8b` | Installed; larger comparison | 8B, 4.92 GB, 128K, Q4_K_M | Meta Llama community license | Fits current host at 4K context; earlier agent performance was weak but on an older architecture. |
| `qwen3:8b-q4_K_M` | New local download | 8B, 5.2 GB, 40K context, Q4_K_M | Qwen3; official Ollama library lists tools and exact tag | Selected as newer Qwen-family candidate that fits without excessive swap. |
| `phi4-mini:3.8b-q4_K_M` | New local download | 3.84B, 2.5 GB, 128K, Q4_K_M | MIT; Microsoft model family, function calling documented | Selected as a small reasoning/structured-output candidate. |
| `ministral-3:8b-instruct-2512-q4_K_M` | New local download | 8B, 6.0 GB, 256K, Q4_K_M | Apache-2.0; Ollama documents JSON output and function calling | Selected near the local memory ceiling but fits as a sequential single-model load; installed Ollama 0.33 exceeds the documented minimum 0.13.1. |
| `gemma4:e2b-it-q4_K_M` | New local download | 4.65B total / E2B family, 4.6 GB, 128K, Q4_K_M | Apache-2.0; Google DeepMind, native function calling | Selected as an edge-oriented family with JSON/agentic capability. |

**Download plan:** pull the four new tags serially from the official Ollama registry, recording actual bytes, digests, manifest metadata and storage footprint. Do not use unpinned `latest` aliases for new downloads. Do not delete any installed model.

Official catalog pages: [Qwen3 8B](https://ollama.com/library/qwen3), [Phi-4-mini](https://ollama.com/library/phi4-mini), [Ministral 3](https://ollama.com/library/ministral-3), [Gemma 4](https://ollama.com/library/gemma4). The exact selected tags and their sizes/contexts are shown in the registry's [Qwen3 tag list](https://registry.ollama.com/library/qwen3/tags), [Phi-4-mini tag list](https://ollama.com/library/phi4-mini/tags), [Ministral 3 tag list](https://ollama.com/library/ministral-3/tags), and [Gemma 4 tag list](https://registry.ollama.com/library/gemma4/tags).

## Deliberately excluded

- Qwen3.8 27B and Groq's hosted 27B option: not locally feasible in 16 GiB once OS/runtime memory is included; hosted key absent.
- Three already-installed `*-hermes64k` template/fine-tune aliases: excluded from the seven-model screen to avoid spending the time budget on near-duplicate configurations. Their `num_ctx=65536` setting also exceeds the Qwen 2.5 model metadata limit. All six installed tags remain inventoried and are left untouched.
- GPT-OSS 20B: local Q4 size is about 14 GB before context/runtime overhead; poor fit alongside macOS.
- 12B+ dense / larger MoE local models: no sufficient headroom for reproducible, non-swapping execution on this host.
- OpenRouter random free router: model identity and routing change between requests; not a controlled candidate.
- OpenRouter explicit free Nemotron 3 Ultra: strict free endpoint exists but lacks schema-enforced JSON, has 50 requests/day, has volatile availability and requires a new API key.
- Hugging Face hosted inference: $0.10 monthly credit with pay-as-you-go beyond it; current balance/billing cannot be safely enforced.
- Cerebras: current free trial requires a valid payment method, prohibited by this task.
- Gemini Developer API and Groq: legitimate documented free tiers are promising, but no API credential/project quota is configured. No account changes are authorized.
