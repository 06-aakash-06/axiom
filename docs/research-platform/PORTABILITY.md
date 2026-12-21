# Portability and data delivery

## Tested environments

| Environment | Result |
|---|---|
| macOS ARM64 native on the development Mac | A freshly installed archive started the workspace. Chromium exercised all 50 initial questions. |
| Linux ARM64 container in Colima on the same Mac | Compose built and started from a separate clean clone with a fresh capture install. The 554-file bundle and 139 economic source artifacts validated. The container reached healthy status and completed both frozen browser suites. A stopped validation container exited with status 0 after SIGTERM. The first Docker run exposed a PDF layout difference and the final run verified the corrected agricultural result. |
| Host-native Ollama from Linux ARM64 container | Colima reached the host via `host.lima.internal`. The packaged Transport live run accepted five local Ministral submissions. Qwen produced one confirmed Carrot proposal in the packaged browser. |
| Missing capture / model | Docker rejected startup without a capture manifest. A native packaged workspace with an unreachable Ollama endpoint retained deterministic and structured access and reported model failure. |
| Linux AMD64, Windows / WSL2 and a separate evaluator computer | Intended Compose environments. Pending hands-on validation. |
| Optional Ollama CPU container | Compose configuration parsed. Runtime and GPU configurations require platform testing. |

The image pins Python 3.13.11 by multi-platform OCI digest and pins the Python application dependencies in `requirements.lock`. Poppler comes from Debian Bookworm security repositories at build time. The app has a 2 GB memory limit and three CPU slots. The optional inference image is pinned separately with a 12 GB cap, four CPU slots and one loaded model at a time. A 16 GB Apple Silicon host with one native local model active was used for testing; this is an observed configuration. Provision around 3 GB of free disk for the source app, dependencies, capture and initial runtime. Each isolated restart can add roughly 0.4 GB for database copies. The model downloads add about 4.7 GB for Qwen and 6.0 GB for Ministral.

- Qwen tag `qwen2.5:7b-instruct-q4_K_M`, observed digest `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`.
- Transport tag `ministral-3:8b-instruct-2512-q4_K_M`, required digest `1922accd5827ebe6829e536369195db25eaf664528dc66206d646ea3bb386b71`.

Native Ollama is the tested Apple Silicon path. Linux and WSL2 GPU configurations depend on supported vendor drivers and container passthrough. [Ollama Docker guidance](https://docs.ollama.com/docker) · [Ollama platform FAQ](https://docs.ollama.com/faq)

## Distribution

The private versioned ZIP includes the CPI and complementary SQLite snapshots, reviewed semantic store, capture-backed publisher files and the selected documents and metadata required by Transport. It excludes application runtime directories and model weights. The setup tool validates the separately delivered archive checksum, checks each member against the internal manifest, rejects unexpected paths, and installs atomically into a fresh directory. Startup rechecks the installed manifest and the catalogue artifact lineage. The installed capture directory mounts read-only, while locally generated runtime state uses the named volume.

The frozen snapshots may contain materials governed by different publisher policies and data reuse conditions. MoSPI's policy distinguishes eligible data and third-party content. Kerala DES publishes a separate copyright policy. The exact archive, SQLite store and raw source captures require an approved evaluator transfer channel and applicable permission. Public source links identify the publisher and provide a route to current releases. The project also has an existing [complementary acquisition script](../../scripts/phase9b/acquire.py); refetching mutable sources yields a new snapshot. [MoSPI copyright policy](https://www.mospi.gov.in/CopyrightPolicy) · [Kerala DES copyright policy](https://ecostat.kerala.gov.in/page/copyright-policy) · [OEA WPI metadata](https://eaindustry.nic.in/pdf_files/Metadata_WPI.pdf)

## Hosted option assessment

| Mode | Cost and resources | Privacy and maintenance |
|---|---|---|
| Local Docker and native Ollama | Local hardware and storage. No model API fees. | Data and questions stay on evaluator-controlled machine under the default configuration. Snapshot and model setup are local. |
| Hosted app with remote inference | Hosting fees plus provider usage. Network and inference latency vary with the provider. | Questions and prompt context cross a service boundary. Requires authenticated access, storage permissions, and a provider and retention agreement. |
| Hosted app and CPU inference | Dedicated CPU/RAM allocation and slower generation for quantized 7–8B models. | Operator controls inference data. Requires reverse proxy, authentication, monitoring, application updates and model storage. |
| Hosted app and GPU inference | GPU allocation, idle time and storage increase ongoing costs. | Operator controls deployment and access. Driver, device availability and cache management add maintenance. |

Local Docker is the release target. A future hosted mode would require a multi-user request/session design, authorizations for captured data, and separate approval for deployment and expense.
