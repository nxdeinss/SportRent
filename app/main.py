from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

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

equipment = [
    {"id": 1, "name": "Горный велосипед", "price": 800},
    {"id": 2, "name": "Сноуборд", "price": 1200},
    {"id": 3, "name": "Коньки", "price": 400},
    {"id": 4, "name": "Теннисная ракетка", "price": 300},
    {"id": 5, "name": "Самокат", "price": 600},
    {"id": 6, "name": "Горные лыжи", "price": 1000},
]


@app.get("/")
def index(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html"
    )


@app.get("/catalog")
def catalog(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="catalog.html",
        context={"equipment": equipment}
    )