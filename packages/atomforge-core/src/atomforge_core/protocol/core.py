from pydantic import BaseModel
from typing import IO

from .request import RequestMessage, _REQUEST_ADAPTER
from .response import ResponseMessage, _RESPONSE_ADAPTER


def _write_message(stream: IO[str], message: BaseModel) -> None:
    stream.write(message.model_dump_json())
    stream.write("\n")
    stream.flush()


def write_request(stream: IO[str], request: RequestMessage) -> None:
    _write_message(stream, request)


def write_response(stream: IO[str], response: ResponseMessage) -> None:
    _write_message(stream, response)


def read_request(stream: IO[str]) -> RequestMessage | None:
    line = stream.readline()
    if line == "":
        return None

    return _REQUEST_ADAPTER.validate_json(line)


def parse_response(line: str) -> ResponseMessage:
    """Parse one serialized response line. Raises pydantic.ValidationError."""
    return _RESPONSE_ADAPTER.validate_json(line)


def read_response(stream: IO[str]) -> ResponseMessage | None:
    line = stream.readline()
    if line == "":
        return None

    return _RESPONSE_ADAPTER.validate_json(line)
