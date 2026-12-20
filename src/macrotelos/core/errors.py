"""Errors that MacroTelos raises on purpose. Each message says what to do next."""


class MacroTelosError(Exception):
    """Base class, so a caller can catch everything we raise deliberately."""


class ConfigError(MacroTelosError):
    """A setting, policy or catalogue file is missing or wrong."""


class LicenceError(MacroTelosError):
    """The source's policy does not allow this use, or nobody has signed it."""


class SourceError(MacroTelosError):
    """A source could not be reached or answered with an error."""


class SourceBlockedError(SourceError):
    """The source refused automated access. This is not a change in its data."""


class IntegrityError(MacroTelosError):
    """A stored file no longer matches its fingerprint."""


class StoreUnavailableError(MacroTelosError):
    """The database file could not be opened."""


class NoVintageError(MacroTelosError):
    """Nothing had been published for this target by the requested date."""
