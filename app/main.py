from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.database import get_equipment

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="SportRent")

app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static"
)

templates = Jinja2Templates(
    directory=BASE_DIR / "templates"
)


@app.get("/")
def index(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html"
    )


@app.get("/catalog")
def catalog(request: Request):
    equipment = get_equipment()

    return templates.TemplateResponse(
        request=request,
        name="catalog.html",
        context={"equipment": equipment}
    )


@app.get("/api/equipment")
def equipment_api():
    return get_equipment()


@app.get("/health")
def health():
    return {"status": "ok"}