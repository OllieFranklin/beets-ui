"""Every error the API reports by its code sets one, or the app does not
start, and each route's error responses follow each code's status.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from beets_ui.api.errors import add_error_handlers, error_responses
from beets_ui.areas import AreaUnavailableError
from beets_ui.library import (
    ImportAnswerRefusedError,
    ImportRefusedError,
    LibraryCreationRefusedError,
    LibraryError,
)
from beets_ui.library.import_errors import ImportRunningError
from beets_ui.models.errors import AnswerRefused, ImportRefused, ImportUnavailable
lazy from beets_ui.library.errors import CodedError


@pytest.mark.parametrize(
    "base",
    [LibraryError, LibraryCreationRefusedError, ImportRefusedError, ImportAnswerRefusedError],
)
def test_an_error_class_without_a_code_fails_when_it_is_defined(base: type[CodedError]) -> None:
    with pytest.raises(TypeError, match="NoCode sets no error code"):
        type("NoCode", (base,), {})


def test_an_error_class_with_a_code_can_be_defined() -> None:
    error_class = type("WithCode", (LibraryError,), {"code": "library_unreadable"})
    assert issubclass(error_class, LibraryError)


def test_a_route_declares_each_error_body_under_the_status_of_each_of_its_codes() -> None:
    assert error_responses(ImportRefused, ImportUnavailable) == {
        400: {"model": ImportRefused},
        404: {"model": ImportRefused},
        409: {"model": ImportRefused},
        503: {"model": ImportUnavailable},
    }


def test_two_error_bodies_with_the_same_status_cannot_be_declared_together() -> None:
    # Both refuse with 404 and 409: a client could not tell which it got.
    with pytest.raises(TypeError, match="both have status"):
        _ = error_responses(ImportRefused, AnswerRefused)


@pytest.mark.parametrize(
    ("error", "failure"),
    [
        # 503: a status the route does not declare.
        (AreaUnavailableError("inbox_dir_not_found", "No inbox."), TypeError),
        # 409: declared, but with a body that cannot carry the code.
        (ImportRunningError(), ValidationError),
    ],
)
def test_an_error_a_route_does_not_declare_fails_rather_than_answer_outside_the_contract(
    error: Exception, failure: type[Exception]
) -> None:
    app = FastAPI()
    add_error_handlers(app)

    @app.post("/answer", responses=error_responses(AnswerRefused))
    def answer() -> None:
        raise error

    with pytest.raises(failure):
        _ = TestClient(app).post("/answer")
