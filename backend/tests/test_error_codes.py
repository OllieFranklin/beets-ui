"""Every error the API reports by its code sets one, or the app does not start."""

import pytest

from beets_ui.library import (
    ImportAnswerRefusedError,
    ImportRefusedError,
    LibraryCreationRefusedError,
    LibraryError,
)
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
