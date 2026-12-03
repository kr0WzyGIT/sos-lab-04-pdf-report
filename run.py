import argparse
import sys
from pathlib import Path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="СОС, лабораторная работа № 4")
    parser.add_argument("--port", type=int, default=8081)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    dependencies = root / "dependencies"
    if dependencies.is_dir():
        sys.path.insert(0, str(dependencies))
    try:
        import uvicorn
    except ModuleNotFoundError as error:
        raise SystemExit("Install dependencies: python -m pip install -r requirements.txt") from error
    uvicorn.run("main:app", host="127.0.0.1", port=args.port)
