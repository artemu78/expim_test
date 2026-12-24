import os
from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles

from app.demo import load_demo
from app.main import app


if __name__ == "__main__":
    if os.environ["EXPIM_DEMO"] == "1":
        load_demo(app.state.db_path)
    app.mount("/", StaticFiles(directory=Path(__file__).with_name("dist"), html=True), name="frontend")
    uvicorn.run(app, host="0.0.0.0", port=8000)
