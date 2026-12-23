# Evaluator Quickstart

**Phase 3 integration:** This older packaged-release guide has not been revalidated for the integration branch. See [integration status](../phase2/INTEGRATION-STATUS.md) for the current model configuration, verified retrieval slice, missing container secret injection and outstanding release blockers.

Read [Data access, acquisition and redistribution](DATA-ACCESS.md) before obtaining the captures. The v1 bundle is privately delivered and is not a public GitHub release asset.

1. Install Docker with Compose and Python 3.11 or newer. Clone `main` for the current workspace. To reproduce the original v0.1.0 source snapshot, substitute the immutable tag in the second command.

   ```sh
   git clone --branch main https://github.com/06-aakash-06/axiom.git
   cd axiom

   # Optional reproducibility checkout (instead of cloning main):
   # git clone --branch research-platform-v0.1.0 https://github.com/06-aakash-06/axiom.git
   ```

2. Acquire `axiom-research-data-v1.zip` through the approved private handoff and install it. The public repo does not include the bundle; official-source links and the scope of the partial acquisition script are in the data access guide. The value below is the privately delivered archive's SHA-256.

   ```sh
   python3 scripts/research_data.py install /path/to/axiom-research-data-v1.zip evaluator-data \
     --sha256 3adf7b02bf847a84063ef09351ce6ca993ee44dfd3fcb11a7c8c03ef8da3c416
   ```

3. Run `docker compose up --build --wait`. Open [Research Workspace](http://127.0.0.1:8765/ask). Use `docker compose logs -f axiom` for startup and request logs, and `docker compose stop` to stop while retaining the state volume.
4. Type a question or pick and edit an example. CPI questions use model proposal and deterministic binding, followed by plan confirmation; explicitly named non-CPI datasets retain the existing research route. The structured panel supports manual selection of dataset, native series and capture.
5. Expand the technical trace or source receipts, and export the full investigation JSON before restarting. **New question** clears the displayed result. An active job can finish in the background.

## Optional local models

Start host Ollama and run `ollama pull qwen2.5:7b-instruct-q4_K_M` for model interpretation. For **Live Demo**, also run `ollama pull ministral-3:8b-instruct-2512-q4_K_M`. The Transport workflow checks the latter's frozen model digest. [Ollama installation](https://ollama.com/download)

Docker Desktop can reach host Ollama via `http://host.docker.internal:11434`. The tested Colima setup used `http://host.lima.internal:11434`. Copy `.env.example` to `.env` and set `AXIOM_OLLAMA_URL` for your runtime. Keep the model service private. [Docker Desktop networking](https://docs.docker.com/desktop/features/networking/networking-how-tos/)

On Linux, the optional CPU container profile avoids publishing the inference port. Allow enough memory for the active model. It was configuration-checked. Apple Silicon testing used host-native inference.

```sh
docker compose -f compose.yaml -f compose.ollama.yaml up -d --build
docker compose -f compose.yaml -f compose.ollama.yaml exec ollama ollama pull qwen2.5:7b-instruct-q4_K_M
docker compose -f compose.yaml -f compose.ollama.yaml exec ollama ollama pull ministral-3:8b-instruct-2512-q4_K_M
```

## Portable native launcher

On macOS or a POSIX Linux environment with Python 3.13 and Poppler installed:

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python scripts/research_start.py
```

The native launcher defaults to `127.0.0.1:8765`, `./evaluator-data` and `./.axiom/research-platform`. Configure `AXIOM_PORT`, `AXIOM_BUNDLE_ROOT`, `AXIOM_RUNTIME_ROOT` and `AXIOM_OLLAMA_URL` as needed. The existing evaluator ZIP and branch are available as the prior fallback.
