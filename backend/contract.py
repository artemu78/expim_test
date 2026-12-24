import argparse
import json
from pathlib import Path

from app.main import app

parser = argparse.ArgumentParser()
parser.add_argument("--check", action="store_true")
args = parser.parse_args()
contract = Path(__file__).resolve().parents[1] / "openapi.json"
generated = json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
if args.check:
    if contract.read_text() != generated:
        raise SystemExit("OpenAPI changed. Run backend/contract.py to regenerate.")
else:
    contract.write_text(generated)
