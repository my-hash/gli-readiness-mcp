import pathlib
import warnings

CAT = pathlib.Path(__file__).resolve().parents[2] / "catalogue" / "index.json"

# The tests need the catalogue, which you build from your own GLI PDFs (docs/BUILDING_THE_CATALOGUE.md).
if not CAT.exists():
    warnings.warn("Catalogue not built: skipping tests. Run scripts/build_catalogue.sh first.")
    collect_ignore = ["test_rules.py", "test_local_mode.py"]
