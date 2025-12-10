from fastapi import FastAPI, Request, HTTPException
import asyncio
import random

app = FastAPI(title="Mock Downstream Service")


@app.post("/notify")
async def notify(request: Request):
    data = await request.json()
    # Simulate variable latency and occasional failures
    latency = data.get("latency_ms", 10)
    fail = data.get("fail", False)
    await asyncio.sleep(latency / 1000)
    if fail and random.random() < 0.5:
        raise HTTPException(status_code=500, detail={"status": "error"})
    return {"status": "ok", "received": data}
