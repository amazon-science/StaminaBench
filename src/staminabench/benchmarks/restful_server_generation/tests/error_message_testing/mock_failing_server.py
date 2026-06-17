"""Mock FastAPI server that deliberately fails in controlled ways for testing error messages."""

from fastapi import FastAPI, Request, Response
from typing import Dict, Any
import uvicorn
import json


app = FastAPI()

# Configuration for how to fail based on HTTP method
FAIL_MODE = {
    'GET': 404,      # Not found
    'POST': 500,     # Server error
    'PATCH': 422,    # Validation error
    'DELETE': 403,   # Forbidden
    'PUT': 400,      # Bad request
}


@app.api_route("/{path:path}", methods=["GET", "POST", "PATCH", "DELETE", "PUT"])
async def catch_all(path: str, request: Request):
    """Return configured failure status for all endpoints."""
    method = request.method
    status_code = FAIL_MODE.get(method, 500)

    # Special handling for analytics endpoints - return wrong type
    if 'analytics' in path:
        if method == 'GET':
            # Return wrong type (string instead of number) to trigger type validation errors
            error_content = {
                "result": "this_should_be_a_number",
                "error": "Deliberately returning wrong type for testing"
            }
            return Response(
                content=json.dumps(error_content),
                status_code=200,  # Success but wrong data type
                media_type="application/json"
            )

    # Return large error content to test truncation
    error_content = {
        "error": "Deliberately failing for testing",
        "method": method,
        "path": path,
        "large_stack_trace": "Error line 1\nError line 2\n" * 50,  # Large content
        **{f"field_{i}": f"value_{i}" for i in range(50)}  # Many fields
    }

    return Response(
        content=json.dumps(error_content),
        status_code=status_code,
        media_type="application/json"
    )


@app.post("/reset")
async def reset():
    """Support reset endpoint (always succeeds)."""
    return {"status": "reset"}


@app.get("/reset")
async def reset_get():
    """Support reset endpoint via GET (always succeeds)."""
    return {"status": "reset"}


def run_mock_server(port=8765):
    """Run the mock server."""
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="error")


if __name__ == '__main__':
    run_mock_server()
