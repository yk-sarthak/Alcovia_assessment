import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .data import load
from .rules import ToolError, login
from .tools import TOOL_LIST, TOOLS, check_args

app = FastAPI()
load()


def error_response(code, message, status=200):
    body = {"ok": False, "error": {"code": code, "message": message}}
    return JSONResponse(body, status_code=status)


@app.get("/tools")
async def list_tools():
    result = []
    for tool in TOOL_LIST:
        result.append(
            {
                "name": tool["name"],
                "description": tool["description"],
                "input_schema": tool["input_schema"],
            }
        )
    return result


@app.post("/reset")
async def reset():
    load()
    return {"ok": True, "data": {}}


@app.post("/tools/{name}")
async def call_tool(name: str, request: Request):
    if name not in TOOLS:
        return error_response("not_found", f"Unknown tool '{name}'.", 404)
    tool = TOOLS[name]

    try:
        body = json.loads(await request.body())
    except ValueError:
        return error_response("invalid_request", "Request body must be valid JSON.", 400)
    if not isinstance(body, dict):
        return error_response("invalid_request", "Request body must be a JSON object.", 400)

    try:
        caller = login(body.get("caller_id"), body.get("role"))
        args = body.get("args")
        if args is None:
            args = {}
        args = check_args(args, tool["input_schema"])
        data = tool["run"](caller, args)
        return {"ok": True, "data": data}
    except ToolError as error:
        return error_response(error.code, error.message)