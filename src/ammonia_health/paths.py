"""Separate immutable project inputs from run-local working copies."""
import os
import re
import shutil
from pathlib import Path

STAGES = ("00_study_area", "01_data_acquisition", "02_environmental_analysis",
          "03_health_analysis", "04_satellite_validation", "05_final_synthesis",
          "06_publication")


def repository(start=None):
    here = Path(start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / "notebooks/00_study_area_and_configuration.ipynb").is_file():
            return folder
    raise FileNotFoundError("Start inside the checkout or specify its root")


def workspace(root, name):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", name):
        raise ValueError("Invalid run name")
    runs = root / "outputs/runs"
    path = runs / name
    if path.resolve() != path or not root.is_absolute():
        raise ValueError("Use a resolved checkout without symlinks in the run path")
    return path


def prepare(root, name, *, seed_before=None):
    """Only seed processed inputs for an explicitly selected downstream run."""
    run = workspace(root, name)
    run.mkdir(parents=True, exist_ok=False)
    folders = ["data/raw", "data/reference", "data/reviewed"]
    if seed_before is not None:
        processed = ("geography", "essential_data", "environmental_integration", "health_analysis")
        folders += ["metadata"]
        folders.extend("data/processed/" + name for name in processed[:seed_before])
        folders.extend("outputs/" + stage for stage in STAGES[:seed_before])
    else:
        # Only cached source responses. Never inherit computed inventories or QA reports.
        cache = Path("metadata/01_essential_data")
        for pattern in ("*.html", "arpa_*_catalogue.json", "cams_collection.json",
                        "cams_form.json", "cams_constraints.json", "ats_document_sources.json",
                        "agrimonia_zenodo_record.json", "socrata/*.json"):
            for src in (root / cache).glob(pattern):
                if not src.name.startswith("."):
                    dest = run / src.relative_to(root)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dest)
    for key in folders:
        if (root / key).is_dir():
            shutil.copytree(root / key, run / key, ignore=shutil.ignore_patterns("._*", ".DS_Store"))
    for rel in ["data/processed", "data/interim", "data/reference", "data/raw", "metadata", "outputs"]:
        (run / rel).mkdir(exist_ok=True, parents=True)
    (run / ".prepared").write_text("seeded" if seed_before is not None else "raw")
    return run


def project_root(override=None):
    """Notebook-compatible root. All outputs and caches are confined to the run."""
    root = repository(override or os.getenv("AMMONIA_REPO"))
    name = os.getenv("AMMONIA_RUN", "interactive")
    run = workspace(root, name)
    if not run.exists():
        return prepare(root, name)
    if not (run / ".prepared").is_file():
        raise RuntimeError(f"Incomplete run {run}. Choose a new run name.")
    return run


def output(root, stage):
    return root / "outputs" / STAGES[stage]


def local_inventory_path(value, root):
    # Old inventories store full paths. Keep only the project-relative data suffix.
    parts = Path(value).parts
    if 'data' not in parts or '..' in parts:
        raise ValueError(f'Unexpected inventory path: {value}')
    start = len(parts) - 1 - parts[::-1].index('data')
    relative = Path(*parts[start + 1:])
    # Translate historical inventories without editing the original source records.
    prefixes = {
        'phase1/cams_reanalysis': 'raw/cams/reanalysis',
        'phase1/iasi_l3_merged_v4r': 'raw/iasi/merged_v4r',
        'phase1/era5': 'raw/era5/phase1',
        'phase3/era5': 'raw/era5/phase3',
        'derived': 'interim/cams',
    }
    if start and parts[start - 1] == 'val_padana_ats':
        prefixes.update({'raw/cams': 'raw/cams/regional', 'raw/era5_hourly': 'raw/era5/hourly'})
    for old, new in prefixes.items():
        if relative.is_relative_to(old):
            relative = Path(new) / relative.relative_to(old)
            break
    local = (root / 'data' / relative).resolve()
    local.relative_to((root / 'data').resolve())
    return local
