# Data access, acquisition and redistribution

## Distribution decision

`axiom-research-data-v1.zip` is not a public release asset. Its SHA-256 is `3adf7b02bf847a84063ef09351ce6ca993ee44dfd3fcb11a7c8c03ef8da3c416`. The reviewed local archive is 176,639,489 bytes (about 169 MiB), with 554 manifest-listed files and 492,258,585 uncompressed bytes. It contains processed SQLite databases, raw captures, publisher documents and research samples.

The size would fit GitHub Releases' current per-file limit of under 2 GiB, but size is not the deciding factor. The archive combines material with different rights conditions. MoSPI's current copyright policy permits reuse and redistribution for MoSPI-owned and produced datasets classified Category A under GSDD 2026, while excluding third-party-copyrighted material; the archive does not include a file-by-file rights determination for every capture. Kerala DES's copyright policy describes reproduction and publication rights as belonging to the copyright owner or a duly licensed party, and its data-sharing policy describes access to non-sensitive data for legitimate and registered use without granting a blanket public redistribution license. PPAC's copyright policy says reproduction requires prior permission and excludes third-party material from that permission. We have no complete set of approvals covering every item in this snapshot.

A content scan found a third-party client-side telemetry key embedded in a captured publisher HTML page and public contact addresses in publisher materials. It found no local home-directory paths, private keys, GitHub tokens or AWS-style keys. The telemetry value is intentionally not repeated here. This is another reason to keep the archive private and to redact or remove the embedded key before any future redistribution review.

Sources: [MoSPI copyright policy](https://www.mospi.gov.in/CopyrightPolicy) · [Kerala DES copyright policy](https://www.ecostat.kerala.gov.in/page/Copyright-Policy) · [Kerala DES data-sharing policy](https://www.ecostat.kerala.gov.in/page/data-sharing-policy) · [PPAC website policies and copyright policy](https://ppac.gov.in/website-policies) · [GitHub release asset limits](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases#storage-and-bandwidth-quotas).

## Install the exact evaluator snapshot

Ask the authorized bundle owner to provide the ZIP through the private evaluator handoff. Save it outside the repository, verify the supplied SHA-256, then use the installer. The installer checks the archive digest, member list, file sizes and per-file hashes, rejects unexpected members, and installs atomically into a new directory.

```sh
shasum -a 256 /secure/path/axiom-research-data-v1.zip
python3 scripts/research_data.py install \
  /secure/path/axiom-research-data-v1.zip evaluator-data \
  --sha256 3adf7b02bf847a84063ef09351ce6ca993ee44dfd3fcb11a7c8c03ef8da3c416
python3 scripts/research_data.py validate evaluator-data
docker compose up --build --wait
```

The target must be fresh. Keep the ZIP and installed capture directory outside public Git, public file shares and release assets. Do not upload it to GitHub. This route reproduces the tested v1 snapshot; the private handoff remains required.

## Acquire new material from official sources

For a new local research snapshot, obtain data directly from the relevant publisher pages and follow their access and reuse conditions. The official sources used by this project include:

| Family | Official source |
|---|---|
| MoSPI CPI | [MoSPI CPI catalogue and releases](https://esankhyiki.mospi.gov.in/catalogue-main/catalogue?page=1&product=CPI) and [CPI information](https://www.mospi.gov.in/consumer-price-index) |
| OEA WPI | [MoSPI WPI API catalogue](https://api.mospi.gov.in/api/wpi/getWpiData?base_year=2022-23); the companion records endpoint is used by the acquisition script |
| PPAC metro petrol and diesel | [PPAC retail selling prices in metro cities](https://ppac.gov.in/retail-selling-price-rsp-of-petrol-diesel-and-domestic-lpg/rsp-of-petrol-and-diesel-in-metro-cities-since-16-6-2017) |
| Kerala DES #85 and #86 | [Market Intelligence #85](https://ecostat.kerala.gov.in/dataset/85) and [Statewide Essential Prices #86](https://ecostat.kerala.gov.in/dataset/86) |
| Kerala agricultural statistics | [DES agriculture publications](https://www.ecostat.kerala.gov.in/publication-list?category=3010&page=1&scheme=3038&sort=newest&tab=publications) |

The existing script can acquire a new WPI catalogue and paginated records plus the two Kerala DES CSV exports. It records each response URL, retrieval time, byte count and SHA-256 in a new capture manifest:

```sh
python3 scripts/phase9b/acquire.py /secure/path/new-captures \
  --dataset wpi --dataset kerala_market --dataset kerala_des
```

This is a partial, mutable-source acquisition. It does not rebuild the CPI snapshot, PPAC source captures, reviewed semantic store or the complete 554-file v1 archive. Other files must be downloaded from their official publisher pages under the applicable conditions and recorded with their URLs, retrieval times and hashes. A newly assembled dataset is a distinct research snapshot and must not be described as byte-for-byte reproduction of v1.

The application installer accepts only a complete `axiom-research-data-v1` archive matching its internal manifest. The public repository does not provide a turnkey builder for a complete fresh snapshot from the current official sources. Do not rename a partial acquisition or current-source rebuild as v1. For a complete new package, maintain the local source tree and database lineage, create and validate a new versioned manifest, and keep the package private until redistribution permission is documented for every included source.
