#list of valid error codes
VALID_CODES = {"forbidden","not_found","invalid_request","needs_clarification"}


class ToolError(Exception):
    def __init__(self, code: str, message: str):
        if code not in VALID_CODES:
            raise ValueError(f"Invalid error code: {code}")
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")



def ok(data):
    return {"ok": True, "data": data}



def fail(code, message):
    err=ToolError(code, message)
    return {"ok": False, "error": {"code": err.code, "message": err.message}}