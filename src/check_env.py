"""Offline environment check (no network calls and no key output)."""
import importlib
import sys

from src.settings import OPTIONAL_KEYS, key_status

MODULES = (
    "requests", "dotenv", "pandas", "openpyxl", "numpy", "geopandas", "shapely",
    "pyproj", "scipy", "pulp", "matplotlib", "seaborn", "folium",
    "statsmodels", "jupyterlab", "pytest",
)


def main() -> int:
    print(f"Python {sys.version.split()[0]} (recommended: 3.11)")
    failures = []
    for name in MODULES:
        try:
            importlib.import_module(name)
        except Exception:
            failures.append(name)
            print(f"[FAIL] {name}")
        else:
            print(f"[OK] {name}")
    for name, present in key_status().items():
        status = "OPTIONAL" if name in OPTIONAL_KEYS else "MISSING"
        print(f"[{'SET' if present else status}] {name}")
    print("Offline check only; key presence does not validate API access.")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
