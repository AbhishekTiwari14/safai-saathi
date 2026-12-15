from fastapi import FastAPI, Response

from app.graph_smoke import run_smoke

app = FastAPI(title="Safai Saathi")


@app.get("/health")
def health(response: Response) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    return {"status": "ok"}


@app.get("/smoke/langgraph")
def langgraph_smoke(response: Response) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    return {"status": "ok", "branch": run_smoke("partial")}
