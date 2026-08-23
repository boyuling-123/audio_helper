from fastapi import FastAPI

from config import settings

app = FastAPI(title="语音约碰面后端")


@app.get("/")
def root() -> str:
    return "语音约碰面后端已启动"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    port = int(settings.get("BACKEND_PORT") or 8003)
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
