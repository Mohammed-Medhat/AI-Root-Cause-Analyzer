"""
Dataset Downloader for AI Root Cause Analyzer (RAG Pipeline)
=============================================================
Downloads and organizes four datasets:
  1. LEMMA-RCA      — Real system faults with ground-truth labels (HuggingFace)
  2. RCAEval        — 735 microservice failure cases (Figshare)
  3. Loghub         — Apache & HDFS log anomaly datasets (Zenodo)
  4. Kaggle RCA     — Incident Management Process Event Log (Kaggle)

Usage:
    python download_datasets.py            # Download all
    python download_datasets.py --only lemma_rca rcaeval loghub kaggle
"""

import os
import sys
import json
import zipfile
import tarfile
import shutil
import argparse
import hashlib
from pathlib import Path
from urllib.parse import urlparse

import requests
from tqdm import tqdm


# ──────────────────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent / "data"
RAW_DIR = BASE_DIR / "raw"

DATASET_DIRS = {
    "lemma_rca": RAW_DIR / "lemma_rca",
    "rcaeval":   RAW_DIR / "rcaeval",
    "loghub":    RAW_DIR / "loghub",
    "kaggle":    RAW_DIR / "kaggle_rca",
}


# ──────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────
def download_file(url: str, dest: Path, desc: str = None) -> Path:
    """Stream-download a file with a progress bar."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        print(f"  ✓ Already downloaded: {dest.name}")
        return dest

    print(f"  ↓ Downloading: {desc or dest.name}")
    resp = requests.get(url, stream=True, allow_redirects=True, timeout=120)
    resp.raise_for_status()
    total = int(resp.headers.get("content-length", 0))

    with open(dest, "wb") as f, tqdm(
        total=total, unit="B", unit_scale=True, desc=dest.name, ncols=80
    ) as bar:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)
            bar.update(len(chunk))
    return dest


def extract_archive(archive_path: Path, extract_to: Path):
    """Extract .zip, .tar.gz, or .tgz archives."""
    extract_to.mkdir(parents=True, exist_ok=True)
    name = archive_path.name.lower()

    if name.endswith(".zip"):
        with zipfile.ZipFile(archive_path, "r") as zf:
            zf.extractall(extract_to)
    elif name.endswith((".tar.gz", ".tgz")):
        with tarfile.open(archive_path, "r:gz") as tf:
            tf.extractall(extract_to)
    elif name.endswith(".tar"):
        with tarfile.open(archive_path, "r:") as tf:
            tf.extractall(extract_to)
    else:
        print(f"  ⚠ Unknown archive format: {archive_path.name}")
        return

    print(f"  ✓ Extracted to: {extract_to}")


# ──────────────────────────────────────────────────────────
# 1. LEMMA-RCA  (HuggingFace)
# ──────────────────────────────────────────────────────────
def download_lemma_rca():
    """
    Downloads LEMMA-RCA preprocessed datasets from HuggingFace.
    Contains real system faults with ground truth labels:
      - Product Review microservice system
      - Cloud Computing microservice system
    Each fault has: symptom pattern, affected service, confirmed root cause.
    """
    print("\n" + "=" * 60)
    print("1. LEMMA-RCA — Real system faults with ground-truth labels")
    print("=" * 60)

    dest = DATASET_DIRS["lemma_rca"]
    dest.mkdir(parents=True, exist_ok=True)

    try:
        from huggingface_hub import snapshot_download

        datasets_hf = {
            "Product_Review_Preprocessed": "Lemma-RCA-NEC/Product_Review_Preprocessed",
            "Cloud_Computing_Preprocessed": "Lemma-RCA-NEC/Cloud_Computing_Preprocessed",
        }

        for name, repo_id in datasets_hf.items():
            target = dest / name
            if target.exists() and any(target.iterdir()):
                print(f"  ✓ Already downloaded: {name}")
                continue
            print(f"  ↓ Downloading {name} from HuggingFace...")
            try:
                snapshot_download(
                    repo_id=repo_id,
                    repo_type="dataset",
                    local_dir=str(target),
                    local_dir_use_symlinks=False,
                )
                print(f"  ✓ Downloaded: {name}")
            except Exception as e:
                print(f"  ⚠ Error downloading {name}: {e}")
                print(f"    Manual download: https://huggingface.co/datasets/{repo_id}")

    except ImportError:
        print("  ⚠ huggingface_hub not installed. Installing...")
        os.system(f"{sys.executable} -m pip install huggingface-hub")
        print("  → Please re-run the script after installation.")
        return

    # Also clone the baselines repo for ground truth labels / code
    baselines_dir = dest / "rca_baselines"
    if not baselines_dir.exists():
        print("  ↓ Cloning LEMMA-RCA baselines repository...")
        os.system(f"git clone --depth 1 https://github.com/KnowledgeDiscovery/rca_baselines.git \"{baselines_dir}\"")
        print("  ✓ Cloned rca_baselines")
    else:
        print("  ✓ rca_baselines already cloned")

    _write_metadata(dest, {
        "dataset": "LEMMA-RCA",
        "source": "https://lemma-rca.github.io/",
        "huggingface_org": "Lemma-RCA-NEC",
        "github": "https://github.com/KnowledgeDiscovery/rca_baselines",
        "description": "Large Multi-modal Multi-domain Dataset for Root Cause Analysis. "
                       "Contains real system faults from IT (Product Review, Cloud Computing) "
                       "and OT (Water Treatment/Distribution) domains.",
        "fields_for_rag": {
            "symptom_pattern": "Extracted from metric/log anomaly signatures",
            "affected_service": "Pod/service where fault was injected",
            "root_cause": "Ground truth fault type and location",
        },
        "license": "CC BY-NC 4.0",
    })


# ──────────────────────────────────────────────────────────
# 2. RCAEval  (Figshare / Zenodo)
# ──────────────────────────────────────────────────────────
def download_rcaeval():
    """
    Downloads RCAEval benchmark datasets: 735 real failure cases
    across 9 datasets / 3 benchmark suites (RE1, RE2, RE3),
    covering 3 microservice systems with 11 fault types.
    """
    print("\n" + "=" * 60)
    print("2. RCAEval — 735 microservice failure cases")
    print("=" * 60)

    dest = DATASET_DIRS["rcaeval"]
    dest.mkdir(parents=True, exist_ok=True)

    # Zenodo direct download links (from the RCAEval README)
    # DOI: 10.5281/zenodo.14590730
    zenodo_files = {
        "RE1.zip": "https://zenodo.org/records/14590730/files/RE1.zip?download=1",
        "RE2.zip": "https://zenodo.org/records/14590730/files/RE2.zip?download=1",
        "RE3.zip": "https://zenodo.org/records/14590730/files/RE3.zip?download=1",
    }

    for filename, url in zenodo_files.items():
        archive_path = dest / filename
        extract_dir = dest / filename.replace(".zip", "")

        if extract_dir.exists() and any(extract_dir.iterdir()):
            print(f"  ✓ Already downloaded & extracted: {filename}")
            continue

        download_file(url, archive_path, desc=f"RCAEval {filename}")
        extract_archive(archive_path, dest)

    # Clone the RCAEval repo for code & metadata
    repo_dir = dest / "RCAEval_repo"
    if not repo_dir.exists():
        print("  ↓ Cloning RCAEval repository...")
        os.system(f"git clone --depth 1 https://github.com/phamquiluan/RCAEval.git \"{repo_dir}\"")
        print("  ✓ Cloned RCAEval")
    else:
        print("  ✓ RCAEval repo already cloned")

    _write_metadata(dest, {
        "dataset": "RCAEval",
        "source": "https://github.com/phamquiluan/RCAEval",
        "zenodo_doi": "10.5281/zenodo.14590730",
        "figshare": "https://figshare.com/articles/dataset/RCAEval_A_Benchmark_for_Root_Cause_Analysis_of_Microservice_Systems/31048672",
        "description": "735 real failure cases across 3 microservice systems "
                       "(Online Boutique, Sock Shop, Train Ticket) with 11 fault types. "
                       "Each case has: fault type, affected service, and resolution.",
        "suites": {
            "RE1": "375 cases, metric-only (CPU, MEM, DISK, DELAY, LOSS)",
            "RE2": "270 cases, multi-source metrics+logs+traces (adds SOCKET)",
            "RE3": "90 cases, code-level faults (F1-F5)",
        },
        "fields_for_rag": {
            "fault_type": "CPU, MEM, DISK, DELAY, LOSS, SOCKET, or F1-F5",
            "affected_service": "Service name from directory naming convention",
            "metrics": "metrics.json — time-series data",
            "logs": "logs.csv (RE2, RE3)",
            "traces": "traces.csv (RE2, RE3)",
        },
        "license": "MIT",
    })


# ──────────────────────────────────────────────────────────
# 3. Loghub — Apache & HDFS only
# ──────────────────────────────────────────────────────────
def download_loghub():
    """
    Downloads Apache and HDFS log datasets from Loghub (Zenodo).
    HDFS_v1 includes labeled anomalies (anomaly_label.csv).
    Apache includes access/error logs for anomaly categorization.
    """
    print("\n" + "=" * 60)
    print("3. Loghub 2.0 — Apache & HDFS log anomaly data")
    print("=" * 60)

    dest = DATASET_DIRS["loghub"]
    dest.mkdir(parents=True, exist_ok=True)

    # Direct Zenodo download links from the loghub README
    zenodo_files = {
        "HDFS_v1.zip": "https://zenodo.org/records/8196385/files/HDFS_v1.zip?download=1",
        "HDFS_v2.zip": "https://zenodo.org/records/8196385/files/HDFS_v2.zip?download=1",
        "Apache.tar.gz": "https://zenodo.org/records/8196385/files/Apache.tar.gz?download=1",
    }

    for filename, url in zenodo_files.items():
        archive_path = dest / filename
        # Determine extract directory name
        extract_name = filename.split(".")[0]
        extract_dir = dest / extract_name

        if extract_dir.exists() and any(extract_dir.iterdir()):
            print(f"  ✓ Already downloaded & extracted: {filename}")
            continue

        download_file(url, archive_path, desc=f"Loghub {filename}")
        extract_archive(archive_path, dest)

    _write_metadata(dest, {
        "dataset": "Loghub (Apache + HDFS subset)",
        "source": "https://github.com/logpai/loghub",
        "zenodo_doi": "10.5281/zenodo.8196385",
        "description": "System log datasets for AI-driven log analytics. "
                       "We use Apache (access/error logs) and HDFS (labeled anomalies).",
        "subsets": {
            "HDFS_v1": "11.2M log messages from 2000+ EC2 nodes, "
                       "with anomaly_label.csv (normal/abnormal per block ID)",
            "HDFS_v2": "Additional HDFS logs with different format",
            "Apache": "Access and error logs from Apache web server",
        },
        "fields_for_rag": {
            "log_message": "Raw log line",
            "anomaly_label": "normal / abnormal (HDFS_v1)",
            "block_id": "Sequence identifier for HDFS",
            "category": "Error category from labels",
        },
        "license": "Free for research/academic work",
    })


# ──────────────────────────────────────────────────────────
# 4. Kaggle — Incident Management Process Event Log
# ──────────────────────────────────────────────────────────
def download_kaggle_rca():
    """
    Downloads the Kaggle Incident Management dataset.
    Tries the Kaggle API first, falls back to manual instructions.
    """
    print("\n" + "=" * 60)
    print("4. Kaggle — Incident Root Cause Analysis dataset")
    print("=" * 60)

    dest = DATASET_DIRS["kaggle"]
    dest.mkdir(parents=True, exist_ok=True)

    # Try multiple known Kaggle datasets for RCA
    kaggle_datasets = [
        {
            "slug": "ruchi798/data-science-job-salaries",  # placeholder — see note below
            "note": "PLACEHOLDER - see instructions"
        }
    ]

    # First try to use the Kaggle API
    try:
        import kaggle
        from kaggle.api.kaggle_api_extended import KaggleApi

        api = KaggleApi()
        api.authenticate()

        # Search for RCA-related datasets
        print("  → Searching Kaggle for 'root cause analysis incident' datasets...")
        results = api.dataset_list(search="root cause analysis incident", sort_by="relevance")

        if results:
            print(f"  Found {len(results)} datasets. Top matches:")
            for i, ds in enumerate(results[:5]):
                print(f"    {i+1}. {ds.ref} — {ds.title}")

            # Download the first/best match
            best = results[0]
            print(f"\n  ↓ Downloading: {best.ref}")
            api.dataset_download_files(best.ref, path=str(dest), unzip=True)
            print(f"  ✓ Downloaded: {best.title}")
        else:
            print("  ⚠ No datasets found via API search. Trying direct download...")
            _kaggle_fallback(dest)

    except Exception as e:
        print(f"  ⚠ Kaggle API not available or error: {e}")
        _kaggle_fallback(dest)

    _write_metadata(dest, {
        "dataset": "Kaggle Incident RCA",
        "description": "Incident management dataset with incident descriptions and "
                       "root cause resolutions in Q&A format.",
        "fields_for_rag": {
            "incident_description": "Symptoms / incident details (→ symptoms field)",
            "root_cause": "Identified root cause / resolution (→ root_cause field)",
        },
    })


def _kaggle_fallback(dest: Path):
    """Provide manual download instructions if Kaggle API fails."""
    instructions = dest / "DOWNLOAD_INSTRUCTIONS.md"
    content = """# Kaggle RCA Dataset — Manual Download Instructions

The Kaggle API authentication is not configured. Please follow these steps:

## Option 1: Configure Kaggle API
1. Go to https://www.kaggle.com/settings → API → "Create New Token"
2. This downloads `kaggle.json`
3. Place it in:
   - Windows: `C:\\Users\\<username>\\.kaggle\\kaggle.json`
   - Linux/Mac: `~/.kaggle/kaggle.json`
4. Re-run `python download_datasets.py --only kaggle`

## Option 2: Manual Download
Search and download from these Kaggle links:

1. **Incident Management Process Event Log**
   - URL: https://www.kaggle.com/datasets
   - Search: "incident management root cause"
   - Download the CSV files to this directory

2. **Root Cause Analysis Dataset**  
   - Search Kaggle for "root cause analysis"
   - Look for datasets with incident descriptions + resolutions

## After Download
Place the CSV files in this directory:
  `{dest}`

Then re-run the pipeline's data processing step.
""".format(dest=dest)

    instructions.write_text(content, encoding="utf-8")
    print(f"  ℹ Manual download instructions saved to: {instructions}")
    print("  → Please configure Kaggle API or download manually.")
    print("  → See: DOWNLOAD_INSTRUCTIONS.md in the kaggle_rca folder")


# ──────────────────────────────────────────────────────────
# Utility
# ──────────────────────────────────────────────────────────
def _write_metadata(dest: Path, info: dict):
    """Write dataset metadata JSON for later reference."""
    meta_path = dest / "dataset_metadata.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2, ensure_ascii=False)
    print(f"  ✓ Metadata saved: {meta_path.name}")


def print_summary():
    """Print a summary of what's been downloaded."""
    print("\n" + "=" * 60)
    print("📊 Download Summary")
    print("=" * 60)

    for name, path in DATASET_DIRS.items():
        if path.exists():
            # Count files recursively
            file_count = sum(1 for _ in path.rglob("*") if _.is_file())
            # Approximate total size
            total_size = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
            size_mb = total_size / (1024 * 1024)
            status = f"✓ {file_count} files ({size_mb:.1f} MB)"
        else:
            status = "✗ Not downloaded"
        print(f"  {name:15s} → {status}")

    print(f"\n  All data stored in: {BASE_DIR}")
    print("=" * 60)


# ──────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Download datasets for AI Root Cause Analyzer (RAG Pipeline)"
    )
    parser.add_argument(
        "--only",
        nargs="+",
        choices=["lemma_rca", "rcaeval", "loghub", "kaggle"],
        default=None,
        help="Download only specific datasets. Omit to download all.",
    )
    args = parser.parse_args()

    datasets_to_download = args.only or ["lemma_rca", "rcaeval", "loghub", "kaggle"]

    print("🚀 AI Root Cause Analyzer — Dataset Downloader")
    print(f"   Target directory: {BASE_DIR}")
    print(f"   Datasets: {', '.join(datasets_to_download)}")

    dispatch = {
        "lemma_rca": download_lemma_rca,
        "rcaeval":   download_rcaeval,
        "loghub":    download_loghub,
        "kaggle":    download_kaggle_rca,
    }

    for ds_name in datasets_to_download:
        try:
            dispatch[ds_name]()
        except Exception as e:
            print(f"\n  ❌ Error downloading {ds_name}: {e}")
            print(f"     Continuing with remaining datasets...")
            import traceback
            traceback.print_exc()

    print_summary()
    print("\n✅ Done! Next step: run the data processing pipeline to convert")
    print("   raw data into incident JSON format for ChromaDB ingestion.")


if __name__ == "__main__":
    main()
