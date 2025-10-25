from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import github_webhooks, linear_webhooks

app = FastAPI(
    title="Linear Agent + GitHub App + Claude Code",
    description="Automatically resolve Linear issues with Claude Code",
    version="0.1.0",
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include webhook routers
app.include_router(linear_webhooks.router)
app.include_router(github_webhooks.router)


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "Linear Agent + GitHub App + Claude Code Integration",
        "docs_url": "/docs",
        "webhooks": {
            "linear": "/webhooks/linear",
            "github": "/webhooks/github",
        },
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
    )
