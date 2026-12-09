"""The public error categories of the binding.

Each class is the category of one error situation (ERR-001). The classes of
reference error, integrity error, and resolution error are independent: each
has ``Exception`` as its only base, so none is a subclass of another category.
"""

from __future__ import annotations


class OscalReferenceError(Exception):
    """A reference-resolution failure, such as a relative `href` with no base URI.

    Not a subclass of `OscalParseError`: it is a category of its own (ERR-014).
    """


class OscalIntegrityError(Exception):
    """A resolved resource whose content does not match its expected digest.

    Not a subclass of `OscalParseError` or `OscalReferenceError`: it is a
    category of its own (ERR-015).
    """


class OscalResolutionError(Exception):
    """A profile-resolution failure, such as an import cycle.

    Not a subclass of `OscalParseError` or `OscalReferenceError`: it is a
    category of its own (ERR-016).
    """
