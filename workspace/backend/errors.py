"""Typed API errors shared by the service layer and both transports."""


class ApiError(Exception):
    def __init__(self, status, code, detail):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail

    def payload(self):
        return {"detail": self.detail, "code": self.code}


def not_found(code, detail):
    return ApiError(404, code, detail)


def invalid(code, detail):
    return ApiError(422, code, detail)


def conflict(code, detail):
    return ApiError(409, code, detail)


def not_implemented(feature):
    return ApiError(
        501, "feature_not_implemented", feature + " is not implemented yet"
    )
