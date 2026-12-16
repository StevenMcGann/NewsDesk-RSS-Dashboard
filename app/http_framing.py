"""Guard urllib clients against CVE-2026-147483 until the runtime rejects ambiguous lengths."""
import urllib.request


class InvalidContentLength(ValueError):
    pass


class CheckContentLength(urllib.request.BaseHandler):
    # Run before HTTPErrorProcessor can follow a redirect or dispatch an error.
    handler_order = 400

    def http_response(self, request, response):
        expected = None
        for field in response.headers.get_all("Content-Length", ()):
            value = field.strip(" \t") if isinstance(field, str) else ""
            # http.client cannot frame a comma-separated list. Reject it even
            # when the values agree. Match the runtime's integer conversion limit.
            try:
                length = int(value) if value.isascii() and value.isdecimal() else None
            except ValueError:
                length = None
            if length is None or (expected is not None and length != expected):
                response.close()
                raise InvalidContentLength("Invalid or conflicting Content-Length headers")
            expected = length
        return response

    https_response = http_response
